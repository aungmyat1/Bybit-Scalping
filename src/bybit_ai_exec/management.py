"""Trade management: partial at 1:1, breakeven on the remainder.

Source: the BTCUSDT scalp walkthrough (steps 6-7), recorded in
docs/archive/PLAYBOOK.md §17.

The rule is simple and it is the one thing that turns a scalp from a
binary bet into a managed position:

1. At 1:1 R:R, close 50% and bank the gain.
2. Immediately move the stop on the remainder to breakeven, plus a buffer that
   covers the round-trip cost.
3. Let the remainder run to the target or a trail.

The buffer matters more than it looks. "Breakeven" at the entry price is not
breakeven: the round-trip fee is already spent, so a stop at entry still loses
the fee. The buffer must cover it, which is why `breakeven_price` takes the
round-trip cost rather than assuming zero.

Pure functions only. No clock, no network, no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import Enum

# The walkthrough's split. A parameter, not a constant, because a different
# split changes the arithmetic of the remainder.
DEFAULT_PARTIAL_FRACTION = Decimal("0.5")
DEFAULT_TRIGGER_R = Decimal("1")


class ManagementError(ValueError):
    pass


class Action(str, Enum):
    """What to do at this price. Closed vocabulary, so it can be journaled."""

    HOLD = "hold"
    TAKE_PARTIAL = "take_partial"
    MOVE_STOP = "move_stop"
    CLOSE_REMAINDER = "close_remainder"
    STOPPED = "stopped"


def _d(value, field):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ManagementError(f"{field}: invalid numeric value") from None
    if not parsed.is_finite():
        raise ManagementError(f"{field}: must be finite")
    return parsed


@dataclass(frozen=True)
class Position:
    """An open position, as the management layer needs to see it."""

    side: str
    entry: Decimal
    stop: Decimal
    target: Decimal
    qty: Decimal
    partial_fraction: Decimal = DEFAULT_PARTIAL_FRACTION
    trigger_r: Decimal = DEFAULT_TRIGGER_R
    partial_taken: bool = False
    stop_moved: bool = False
    initial_risk: Decimal | None = None

    def __post_init__(self):
        if self.side not in ("Buy", "Sell"):
            raise ManagementError("side must be Buy or Sell")
        for field in ("entry", "stop", "target", "qty"):
            value = _d(getattr(self, field), field)
            if value <= 0:
                raise ManagementError(f"{field} must be positive")
            object.__setattr__(self, field, value)
        frac = _d(self.partial_fraction, "partial_fraction")
        if not (0 < frac < 1):
            raise ManagementError("partial_fraction must be within (0, 1)")
        object.__setattr__(self, "partial_fraction", frac)
        trigger = _d(self.trigger_r, "trigger_r")
        if trigger <= 0:
            raise ManagementError("trigger_r must be positive")
        object.__setattr__(self, "trigger_r", trigger)
        # Capture the original risk before the stop can be moved to breakeven.
        if self.initial_risk is None:
            object.__setattr__(self, "initial_risk",
                               abs(self.entry - self.stop))
        else:
            object.__setattr__(self, "initial_risk",
                               _d(self.initial_risk, "initial_risk"))
        if self.initial_risk <= 0:
            raise ManagementError("stop must differ from entry")

    @property
    def risk(self):
        """Stop distance in price, always positive.

        A stop moved to breakeven sits at the entry price, so the *original*
        risk must be carried separately. `initial_risk` is that value; `risk`
        falls back to it when the stop has been moved.
        """
        distance = abs(self.entry - self.stop)
        if distance > 0:
            return distance
        return self.initial_risk

    @property
    def reward(self):
        return abs(self.target - self.entry)

    @property
    def rr(self):
        return self.reward / self.risk

    @property
    def remaining_qty(self):
        if not self.partial_taken:
            return self.qty
        return self.qty * (1 - self.partial_fraction)

    def r_at(self, price):
        """Signed R multiple at a price. Positive means in profit."""
        p = _d(price, "price")
        move = (p - self.entry) if self.side == "Buy" else (self.entry - p)
        return move / self.risk


def breakeven_price(position, round_trip_cost):
    """The stop price that truly breaks even, including the round-trip cost.

    A stop at the entry price still loses the fee. The buffer is the cost
    expressed in price, so the remainder exits flat rather than slightly down.

    This is the *approximate* form: it adds the cost as a fraction of entry.
    `breakeven_price_exact` is the algebraically correct one and should be
    preferred whenever the two fee rates are known separately.
    """
    cost = _d(round_trip_cost, "round_trip_cost")
    if cost < 0:
        raise ManagementError("round_trip_cost must be non-negative")
    buffer = position.entry * cost
    if position.side == "Buy":
        return position.entry + buffer
    return position.entry - buffer


def breakeven_price_exact(position, entry_fee, exit_fee):
    """The exact fee-buffered breakeven, solving for the exit price.

    The fee is charged on notional at each leg, so the entry fee is fixed once
    the position is open but the exit fee depends on the exit price. Setting
    net PnL to zero and solving for that price gives, for a long:

        q * (P_exit - P_entry) = q * P_entry * f_open + q * P_exit * f_exit
        P_exit * (1 - f_exit)  = P_entry * (1 + f_open)
        P_exit                 = P_entry * (1 + f_open) / (1 - f_exit)

    and for a short:

        P_exit = P_entry * (1 - f_open) / (1 + f_exit)

    The difference from `breakeven_price` is small but always in the unsafe
    direction: adding the two rates understates the required move, because the
    exit fee is charged on a larger notional than the entry fee.
    """
    f_open = _d(entry_fee, "entry_fee")
    f_exit = _d(exit_fee, "exit_fee")
    if f_open < 0 or f_exit < 0:
        raise ManagementError("fee rates must be non-negative")
    if f_exit >= 1:
        raise ManagementError("exit_fee must be below 1")
    if position.side == "Buy":
        return position.entry * (1 + f_open) / (1 - f_exit)
    return position.entry * (1 - f_open) / (1 + f_exit)


def partial_trigger_price(position):
    """The price at which the 1:1 partial fires."""
    distance = position.risk * position.trigger_r
    if position.side == "Buy":
        return position.entry + distance
    return position.entry - distance


def evaluate(position, price, round_trip_cost=Decimal("0"), *,
             entry_fee=None, exit_fee=None):
    """Decide what to do at `price`. Returns (Action, detail, new_position).

    Order of checks is by consequence: a stop is checked before a target,
    because a bar that touches both must be resolved to the stop. That is the
    same conservative rule the calibration uses.

    Pass `entry_fee` and `exit_fee` separately to get the exact fee-buffered
    breakeven. Falling back to `round_trip_cost` alone understates the buffer,
    because the exit fee is charged on a larger notional than the entry fee.
    """
    p = _d(price, "price")
    cost = _d(round_trip_cost, "round_trip_cost")
    if cost < 0:
        raise ManagementError("round_trip_cost must be non-negative")

    # Stop first: a bar that hits both is resolved against the position.
    if position.side == "Buy" and p <= position.stop:
        return Action.STOPPED, f"price {p} at or below stop {position.stop}", position
    if position.side == "Sell" and p >= position.stop:
        return Action.STOPPED, f"price {p} at or above stop {position.stop}", position

    # Target next, but only once the partial has been taken. Taking the target
    # before the partial would skip the management step entirely.
    if position.partial_taken:
        if position.side == "Buy" and p >= position.target:
            return (Action.CLOSE_REMAINDER,
                    f"price {p} reached target {position.target}", position)
        if position.side == "Sell" and p <= position.target:
            return (Action.CLOSE_REMAINDER,
                    f"price {p} reached target {position.target}", position)

    if not position.partial_taken and position.r_at(p) >= position.trigger_r:
        if entry_fee is not None and exit_fee is not None:
            new_stop = breakeven_price_exact(position, entry_fee, exit_fee)
        else:
            new_stop = breakeven_price(position, cost)
        updated = Position(
            side=position.side, entry=position.entry, stop=new_stop,
            target=position.target, qty=position.qty,
            partial_fraction=position.partial_fraction,
            trigger_r=position.trigger_r, partial_taken=True, stop_moved=True,
            initial_risk=position.initial_risk)
        return (Action.TAKE_PARTIAL,
                f"price {p} reached {position.trigger_r}R; close "
                f"{position.partial_fraction * 100:.0f}% and move stop to "
                f"{new_stop}", updated)

    return Action.HOLD, f"price {p} at {position.r_at(p):.2f}R", position


def evaluate_bar(position, high, low, close, round_trip_cost=Decimal("0"), *,
                 entry_fee=None, exit_fee=None):
    """Manage one completed OHLC bar, resolving a contested bar stop first.

    A bar that touches both the active stop and target is treated as a stop.
    If price gaps through the target before a partial has been taken, the
    1:1 partial still fires first and the remainder remains open for the next
    management cycle.
    """
    hi, lo, cls = (_d(high, "high"), _d(low, "low"), _d(close, "close"))
    if lo > hi:
        raise ManagementError("low must not exceed high")

    if position.side == "Buy":
        stop_hit = lo <= position.stop
        target_hit = hi >= position.target
        partial_hit = hi >= partial_trigger_price(position)
    else:
        stop_hit = hi >= position.stop
        target_hit = lo <= position.target
        partial_hit = lo <= partial_trigger_price(position)

    if stop_hit:
        return Action.STOPPED, "bar touched stop; stop takes precedence", position
    if target_hit and position.partial_taken:
        return (Action.CLOSE_REMAINDER,
                f"bar reached target {position.target}", position)
    if not position.partial_taken and partial_hit:
        return evaluate(position, partial_trigger_price(position),
                        round_trip_cost, entry_fee=entry_fee,
                        exit_fee=exit_fee)
    return evaluate(position, cls, round_trip_cost, entry_fee=entry_fee,
                    exit_fee=exit_fee)


def realised_r(position, partial_price, final_price, round_trip_cost):
    """Total R for a managed trade: the partial plus the remainder.

    Both legs pay the round-trip cost, so the cost is charged twice — once on
    the partial and once on the remainder. Charging it once would overstate the
    result of exactly the strategy this module exists to measure.
    """
    partial = _d(partial_price, "partial_price")
    final = _d(final_price, "final_price")
    cost = _d(round_trip_cost, "round_trip_cost")
    if cost < 0:
        raise ManagementError("round_trip_cost must be non-negative")

    frac = position.partial_fraction
    partial_r = position.r_at(partial) - cost / (position.risk / position.entry)
    final_r = position.r_at(final) - cost / (position.risk / position.entry)
    return frac * partial_r + (1 - frac) * final_r
