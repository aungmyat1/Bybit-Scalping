"""Cost model: fee floor and net-EV gate for scalping setups.

Ported from aungmyat1/simple-smc-ag-trading-bot smc_bot/fee_gate.py.
Slippage and the maker/taker split adapted from Bill9417/crypto-trading-bot
app/trade_costs.py. Adapted to Decimal and fail-closed style.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

# Bybit V5 linear perpetual, VIP0. Re-verify against the live account tier
# before any cost claim; these are defaults, not authority.
MAKER_FEE = Decimal("0.0002")
TAKER_FEE = Decimal("0.00055")

# Per-side slippage assumption. Not a measurement: roughly what a market order
# gives up on a liquid perp. Applied uniformly and reported, so a cost figure is
# honest about what it assumed instead of quietly assuming zero.
SLIPPAGE = Decimal("0.0010")
LIMIT_SLIPPAGE = Decimal("0.0002")

# Below this stop fraction the cost model stops being believable; the stop is
# clamped to it rather than the cost being waived. A 0.003% stop is the case
# where cost is largest, and returning zero for it would call the worst trade
# the book can hold "free".
MIN_STOP_FRAC = Decimal("0.001")

MAX_FEE_R = Decimal("0.15")
MIN_NET_EV_R = Decimal("0")
MIN_GROSS_MULTIPLE = Decimal("3")

# Never scalp when the bid-ask spread exceeds this share of the stop distance.
# A 100-point stop with a 20-point spread has already lost 20% of its R before
# price moves.
MAX_SPREAD_RATIO = Decimal("0.15")


class CostError(ValueError):
    pass


def _d(value, field):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise CostError(f"{field}: invalid numeric value") from None
    if not parsed.is_finite():
        raise CostError(f"{field}: must be finite")
    return parsed


def round_trip_fee(entry_is_maker=True, exit_is_maker=True,
                   maker_fee=MAKER_FEE, taker_fee=TAKER_FEE):
    """Round-trip fee as a fraction of notional."""
    entry = _d(maker_fee, "maker_fee") if entry_is_maker else _d(taker_fee, "taker_fee")
    exit_ = _d(maker_fee, "maker_fee") if exit_is_maker else _d(taker_fee, "taker_fee")
    if entry < 0 or exit_ < 0:
        raise CostError("fees must be non-negative")
    return entry + exit_


def round_trip_cost(entry_is_maker=True, exit_is_maker=True,
                    maker_fee=MAKER_FEE, taker_fee=TAKER_FEE,
                    slippage=SLIPPAGE, limit_slippage=LIMIT_SLIPPAGE):
    """Round-trip cost as a fraction of notional: fee plus slippage, both sides.

    A resting limit entry pays the maker fee and gives up almost no slippage;
    the exit is still a taker fill because a stop and a target are
    market-triggered.
    """
    entry_fee = _d(maker_fee, "maker_fee") if entry_is_maker else _d(taker_fee, "taker_fee")
    exit_fee = _d(maker_fee, "maker_fee") if exit_is_maker else _d(taker_fee, "taker_fee")
    entry_slip = _d(limit_slippage, "limit_slippage") if entry_is_maker else _d(slippage, "slippage")
    exit_slip = _d(limit_slippage, "limit_slippage") if exit_is_maker else _d(slippage, "slippage")
    total = entry_fee + exit_fee + entry_slip + exit_slip
    if total < 0:
        raise CostError("cost components must be non-negative")
    return total


def fee_in_r(entry, stop, round_trip):
    """Cost expressed as a fraction of R (the stop distance).

    A tight stop makes the cost a larger share of risk. This is the unit that
    matters for a stop-sized scalp, not the cost as a share of notional.
    """
    entry_d = _d(entry, "entry")
    stop_d = _d(stop, "stop")
    rt = _d(round_trip, "round_trip")
    if entry_d <= 0 or stop_d <= 0:
        raise CostError("entry and stop must be positive")
    if rt < 0:
        raise CostError("round_trip must be non-negative")
    stop_dist = abs(entry_d - stop_d)
    if stop_dist == 0:
        raise CostError("entry and stop must differ")
    return entry_d * rt / stop_dist


def cost_in_r(entry, stop, round_trip):
    """Cost in R with the stop clamped to MIN_STOP_FRAC of entry.

    Clamped, never waived: a stop tighter than the floor is the case where cost
    is largest, so it must not report a smaller number than a normal stop.
    """
    entry_d = _d(entry, "entry")
    stop_d = _d(stop, "stop")
    if entry_d <= 0 or stop_d <= 0:
        raise CostError("entry and stop must be positive")
    stop_dist = abs(entry_d - stop_d)
    if stop_dist == 0:
        raise CostError("entry and stop must differ")
    floor = entry_d * MIN_STOP_FRAC
    return fee_in_r(entry_d, stop_d, round_trip) if stop_dist >= floor else (
        _d(round_trip, "round_trip") / MIN_STOP_FRAC
    )


def net_ev_r(win_prob, reward_r, fee_r, funding_r=Decimal("0")):
    """Expected value in R, net of costs and funding."""
    p = _d(win_prob, "win_prob")
    reward = _d(reward_r, "reward_r")
    fee = _d(fee_r, "fee_r")
    funding = _d(funding_r, "funding_r")
    if not (0 <= p <= 1):
        raise CostError("win_prob must be within [0, 1]")
    if reward <= 0:
        raise CostError("reward_r must be positive")
    return p * reward - (1 - p) - fee - funding


def min_gross_move(round_trip, multiple=MIN_GROSS_MULTIPLE):
    """Minimum gross price move, as a fraction of notional, to clear costs.

    Objective rule: a setup whose expected gross move is below 3x round-trip
    cost is noise, not a scalp.
    """
    rt = _d(round_trip, "round_trip")
    mult = _d(multiple, "multiple")
    if rt < 0:
        raise CostError("round_trip must be non-negative")
    if mult <= 0:
        raise CostError("multiple must be positive")
    return rt * mult


def min_viable_stop(round_trip, max_cost_r=MAX_FEE_R):
    """Smallest stop distance, as a fraction of price, that can clear costs.

    Derived, not chosen. If the round-trip cost is `c` of notional and the stop
    is `s` of notional, the cost in R is `c / s`. Requiring that to stay at or
    below `max_cost_r` gives `s >= c / max_cost_r`.

    This is the number that decides whether a rule family is tradeable at all.
    A rule whose stops are tighter than this cannot be rescued by a better
    entry, a better target, or a higher win rate: the cost is charged per trade
    and is larger than the risk.
    """
    rt = _d(round_trip, "round_trip")
    cap = _d(max_cost_r, "max_cost_r")
    if rt < 0:
        raise CostError("round_trip must be non-negative")
    if cap <= 0:
        raise CostError("max_cost_r must be positive")
    return rt / cap


@dataclass(frozen=True)
class StopVerdict:
    """Whether a stop is wide enough for the cost to be a minority of risk."""

    allowed: bool
    stop_frac: Decimal
    required_frac: Decimal
    cost_r: Decimal
    reason: str


def check_stop_viability(entry, stop, round_trip, max_cost_r=MAX_FEE_R):
    """Reject a setup whose stop is too tight for the round-trip cost.

    Fail-closed: a stop at or below the required width is rejected, because the
    cost in R is then at or above the cap.
    """
    entry_d = _d(entry, "entry")
    stop_d = _d(stop, "stop")
    if entry_d <= 0 or stop_d <= 0:
        raise CostError("entry and stop must be positive")
    stop_dist = abs(entry_d - stop_d)
    if stop_dist == 0:
        raise CostError("entry and stop must differ")
    stop_frac = stop_dist / entry_d
    required = min_viable_stop(round_trip, max_cost_r)
    cost_r = cost_in_r(entry_d, stop_d, round_trip)
    # Compare the cost directly rather than the derived width: the width is a
    # rounded quotient, so a boundary case can land a digit either side.
    if cost_r >= _d(max_cost_r, "max_cost_r"):
        return StopVerdict(
            False, stop_frac, required, cost_r,
            f"STOP_TOO_TIGHT: stop {stop_frac * 100:.3f}% of price, "
            f"needs {required * 100:.3f}% for cost to stay under "
            f"{max_cost_r}R (cost is {cost_r:.2f}R)")
    return StopVerdict(True, stop_frac, required, cost_r,
                       f"stop {stop_frac * 100:.3f}% of price, cost {cost_r:.3f}R")


@dataclass(frozen=True)
class SpreadVerdict:
    allowed: bool
    spread: Decimal
    max_spread: Decimal
    spread_pct_of_sl: Decimal
    reason: str


def check_spread_gate(bid, ask, sl_distance, max_spread_ratio=MAX_SPREAD_RATIO):
    """Block a scalp when the live spread is too large a share of the stop.

    Uses top-of-book, not last price: last trade price does not show how wide
    the quote gap is when liquidity thins. Check immediately before submission,
    because spreads widen in a fraction of a second during news or liquidation
    cascades.
    """
    try:
        bid_d = _d(bid, "bid")
        ask_d = _d(ask, "ask")
        sl_d = _d(sl_distance, "sl_distance")
        ratio = _d(max_spread_ratio, "max_spread_ratio")
    except CostError as exc:
        return SpreadVerdict(False, Decimal("0"), Decimal("0"), Decimal("0"), str(exc))
    if bid_d <= 0 or ask_d <= 0 or ask_d < bid_d:
        return SpreadVerdict(False, Decimal("0"), Decimal("0"), Decimal("0"), "invalid_book")
    if sl_d <= 0:
        return SpreadVerdict(False, Decimal("0"), Decimal("0"), Decimal("0"), "invalid_sl_distance")
    if ratio <= 0:
        return SpreadVerdict(False, Decimal("0"), Decimal("0"), Decimal("0"), "invalid_ratio")
    spread = ask_d - bid_d
    max_spread = sl_d * ratio
    pct = spread / sl_d * 100
    allowed = spread <= max_spread
    return SpreadVerdict(
        allowed, spread, max_spread, pct,
        "ok" if allowed else "spread_too_wide",
    )


@dataclass(frozen=True)
class FeeVerdict:
    fee_r: Decimal
    net_ev_r: Decimal
    passed: bool
    reason: str
    maker_upper_bound: bool = False


def evaluate(entry, stop, reward_r, win_prob, *,
             entry_is_maker=True, exit_is_maker=True,
             maker_fee=MAKER_FEE, taker_fee=TAKER_FEE,
             slippage=SLIPPAGE, limit_slippage=LIMIT_SLIPPAGE,
             max_fee_r=MAX_FEE_R, min_net_ev_r=MIN_NET_EV_R,
             funding_r=Decimal("0")):
    """Cost-floor and net-EV gate. Returns a verdict; never raises on a reject.

    When the entry is a maker fill the cost is an UPPER BOUND: an order that
    does not fill is disproportionately a winner, and that population is
    invisible here. The verdict says so rather than implying a measured cost.
    """
    rt = round_trip_cost(entry_is_maker, exit_is_maker, maker_fee, taker_fee,
                         slippage, limit_slippage)
    fr = cost_in_r(entry, stop, rt)
    ev = net_ev_r(win_prob, reward_r, fr, funding_r)
    limit = _d(max_fee_r, "max_fee_r")
    floor = _d(min_net_ev_r, "min_net_ev_r")
    upper = bool(entry_is_maker)
    if fr > limit:
        return FeeVerdict(
            fr, ev, False,
            f"FEE_FLOOR: cost={fr:.4f}R > max {limit:.4f}R (stop too tight)",
            upper,
        )
    if ev < floor:
        return FeeVerdict(fr, ev, False, f"NET_EV: {ev:.4f}R < min {floor:.4f}R", upper)
    return FeeVerdict(fr, ev, True, "ok", upper)
