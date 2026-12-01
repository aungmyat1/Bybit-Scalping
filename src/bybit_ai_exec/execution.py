"""Execution plan: which Bybit order type to use, and why.

Source: "Bybit BTC Scalping Guide", recorded in docs/archive/PLAYBOOK.md §14.

The guide's central claim is that a scalper's profit is decided before the
entry by two choices: whether each leg pays maker or taker, and whether the
stop is triggered on Mark Price or Last Price. This module makes both choices
explicit and testable rather than leaving them to whoever writes the payload.

The fee arithmetic that motivates it is in docs/evidence/COST_REALITY.md: at VIP 0 a
maker round-trip is 0.080% of notional and a taker round-trip is 0.310%, so the
maker/taker choice is worth 0.230% per trade — several times the entire edge
any measured rule family has.

Pure functions only. No clock, no network, no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import Enum

# Bybit V5 timeInForce values that matter for scalping.
POST_ONLY = "PostOnly"
GTC = "GTC"
IOC = "IOC"
FOK = "FOK"

# Trigger references. MarkPrice filters single-exchange wicks; LastPrice reacts
# to micro-spikes.
MARK_PRICE = "MarkPrice"
LAST_PRICE = "LastPrice"

# A Chase Limit order is cancelled by Bybit after this many PostOnly rejections.
CHASE_REJECTION_LIMIT = 5


class ExecutionError(ValueError):
    pass


class EntryStyle(str, Enum):
    """How the entry is placed."""

    STATIC_POST_ONLY = "static_post_only"
    CHASE_LIMIT = "chase_limit"
    CONDITIONAL = "conditional"
    MARKET_IOC = "market_ioc"


class ExitStyle(str, Enum):
    """How the exit is placed."""

    REDUCE_ONLY_LIMIT = "reduce_only_limit"
    CHASE_LIMIT = "chase_limit"
    IOC_LIMIT = "ioc_limit"
    MARKET = "market"


@dataclass(frozen=True)
class EntryPlan:
    """The entry leg: order type, TIF, and the maker/taker consequence."""

    style: EntryStyle
    time_in_force: str
    is_maker: bool
    max_chase_ticks: int | None
    reason: str


@dataclass(frozen=True)
class ExitPlan:
    """The exit leg. A stop is always a market order; a target may rest."""

    style: ExitStyle
    is_maker: bool
    trigger_by: str
    reason: str


def _d(value, field):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ExecutionError(f"{field}: invalid numeric value") from None
    if not parsed.is_finite():
        raise ExecutionError(f"{field}: must be finite")
    return parsed


def plan_entry(urgency, *, price_precision_matters=True, max_chase_ticks=3):
    """Choose the entry style from how fast price is moving.

    `urgency` is the expected adverse drift between deciding and resting the
    order, as a fraction of price. Above the maker fee saving, chasing is worth
    more than the fee; below it, a static PostOnly order is strictly better
    because it either fills at the exact price or does not fill at all.
    """
    drift = _d(urgency, "urgency")
    if drift < 0:
        raise ExecutionError("urgency must be non-negative")
    if max_chase_ticks is not None and max_chase_ticks < 0:
        raise ExecutionError("max_chase_ticks must be non-negative")

    # 0.035% is the entry-side maker-vs-taker saving at VIP 0 (0.055% - 0.020%).
    maker_saving = Decimal("0.00035")
    if drift == 0:
        return EntryPlan(EntryStyle.STATIC_POST_ONLY, POST_ONLY, True, None,
                         "no drift: a static PostOnly order either fills at "
                         "the exact price or does not fill")
    if drift <= maker_saving:
        return EntryPlan(EntryStyle.STATIC_POST_ONLY, POST_ONLY, True, None,
                         f"drift {drift * 100:.3f}% is below the "
                         f"{maker_saving * 100:.3f}% maker saving, so chasing "
                         f"costs more than it saves")
    if price_precision_matters:
        return EntryPlan(
            EntryStyle.CONDITIONAL, GTC, False, None,
            f"drift {drift * 100:.3f}% exceeds the maker saving but entry "
            f"precision defines the stop, so a conditional order is used "
            f"rather than surrendering price")
    return EntryPlan(
        EntryStyle.CHASE_LIMIT, POST_ONLY, True, max_chase_ticks,
        f"drift {drift * 100:.3f}% exceeds the maker saving and precision is "
        f"secondary, so chase up to {max_chase_ticks} ticks as a maker")


def plan_stop(*, violent=False):
    """A hard stop is always a market order triggered on Mark Price.

    A Stop-Limit can be skipped entirely if price gaps past the limit, which is
    the one failure a stop must not have. Mark Price filters single-exchange
    wicks that would otherwise stop out a position that was never really wrong.
    """
    return ExitPlan(ExitStyle.MARKET, False, MARK_PRICE,
                    "stop is a market order on MarkPrice: a limit stop can be "
                    "skipped by a gap, and LastPrice stops out on wicks")


def plan_target(*, resting=True):
    """A take-profit may rest as a maker order, triggered on Last Price.

    LastPrice is the right reference for a target because a micro-spike should
    fill it. A resting reduce-only limit earns the maker fee.
    """
    if resting:
        return ExitPlan(ExitStyle.REDUCE_ONLY_LIMIT, True, LAST_PRICE,
                        "target rests as a reduce-only maker order on "
                        "LastPrice so a micro-spike fills it")
    return ExitPlan(ExitStyle.MARKET, False, LAST_PRICE,
                    "target is a market order on LastPrice")


def plan_stalled_exit(*, violent=False):
    """Exit a stalled trade as a maker, a violent one as a taker.

    The guide's distinction: a stalled trade can afford to scratch at the maker
    rate, but a crash cannot, because a PostOnly exit auto-cancels after five
    rejections and leaves the position open while price keeps moving.
    """
    if violent:
        return ExitPlan(ExitStyle.MARKET, False, LAST_PRICE,
                        "violent move: a PostOnly exit can be cancelled after "
                        f"{CHASE_REJECTION_LIMIT} rejections and leave the "
                        "position open, so pay the taker fee")
    return ExitPlan(ExitStyle.CHASE_LIMIT, True, LAST_PRICE,
                    "stalled trade: scratch at the maker rate rather than "
                    "turning a flat trade into a loss")


@dataclass(frozen=True)
class TrailingPlan:
    """A trailing stop, which Bybit cannot accept on the entry order."""

    distance: Decimal
    active_price: Decimal | None
    trigger_by: str
    reason: str


def plan_trailing(entry, distance, *, active_price=None,
                  trigger_by=MARK_PRICE):
    """Build a trailing stop, converting a percentage to a USDT distance.

    Bybit V5 takes `trailingStop` as a price distance in quote currency, never
    as a percentage, so a percentage must be converted and tick-rounded before
    sending. MarkPrice is the default here because LastPrice ratchets the stop
    into every local wick and exits on the next micro-pullback.
    """
    e = _d(entry, "entry")
    d = _d(distance, "distance")
    if e <= 0:
        raise ExecutionError("entry must be positive")
    if d <= 0:
        raise ExecutionError("distance must be positive")
    if trigger_by not in (MARK_PRICE, LAST_PRICE):
        raise ExecutionError("trigger_by must be MarkPrice or LastPrice")
    active = _d(active_price, "active_price") if active_price is not None else None
    if active is not None and active <= 0:
        raise ExecutionError("active_price must be positive")
    return TrailingPlan(d, active, trigger_by,
                        f"trailing {d} USDT on {trigger_by}"
                        + (f", activates at {active}" if active else
                           ", active immediately"))


def trailing_from_percent(entry, percent):
    """Convert a percentage callback to the USDT distance Bybit requires."""
    e = _d(entry, "entry")
    p = _d(percent, "percent")
    if e <= 0:
        raise ExecutionError("entry must be positive")
    if p <= 0:
        raise ExecutionError("percent must be positive")
    return e * p


def round_to_tick(value, tick):
    """Round a price to the instrument's tick size."""
    v = _d(value, "value")
    t = _d(tick, "tick")
    if t <= 0:
        raise ExecutionError("tick must be positive")
    return (v / t).to_integral_value(rounding="ROUND_HALF_UP") * t


def chase_is_safe(max_chase_ticks, tick, entry, stop_distance):
    """Reject a chase distance that would eat the trade's risk budget.

    A chase that surrenders more than 10% of the stop distance has changed the
    risk-to-reward of the trade, not just the entry price.
    """
    ticks = _d(max_chase_ticks, "max_chase_ticks")
    t = _d(tick, "tick")
    d = _d(stop_distance, "stop_distance")
    if ticks < 0 or t <= 0 or d <= 0:
        raise ExecutionError("ticks must be non-negative and tick and "
                             "stop_distance positive")
    surrender = ticks * t
    return surrender <= d * Decimal("0.10")
