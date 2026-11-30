"""Session guard: the hard stops that end a trading day.

Source: the optimised Bybit BTCUSDT scalping action plan, section 4 step 6 and
section 5. Recorded in docs/PLAYBOOK.md §15.

The plan's rule is blunt: stop trading immediately on a daily loss cap or on two
consecutive rule violations. This module makes that mechanical, because a
discretionary "I should stop" is the rule that fails first under pressure.

Two distinct limits, deliberately not merged:

- **Loss cap** is about money. It is measured in R, so it is independent of
  account size and position sizing.
- **Violation cap** is about process. A rule violation can cost nothing and
  still mean the session must end, because the record is the product.

Pure functions only. No clock, no network, no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import Enum

# Defaults from the plan. Both are parameters, neither is magic.
DEFAULT_MAX_DAILY_LOSS_R = Decimal("3")
DEFAULT_MAX_CONSECUTIVE_VIOLATIONS = 2
DEFAULT_MAX_TRADES = 10


class GuardError(ValueError):
    pass


class HaltReason(str, Enum):
    """Why the session stopped. Closed vocabulary, so it can be counted."""

    NONE = "none"
    DAILY_LOSS_CAP = "daily_loss_cap"
    CONSECUTIVE_VIOLATIONS = "consecutive_violations"
    MAX_TRADES = "max_trades"
    MAX_POSITIONS = "max_positions"
    MANUAL = "manual"


@dataclass(frozen=True)
class TradeOutcome:
    """One closed trade, as the guard needs to see it."""

    r_multiple: Decimal
    rule_violation: bool = False
    note: str = ""

    def __post_init__(self):
        try:
            value = Decimal(str(self.r_multiple))
        except (InvalidOperation, TypeError, ValueError):
            raise GuardError("r_multiple: invalid numeric value") from None
        if not value.is_finite():
            raise GuardError("r_multiple: must be finite")
        object.__setattr__(self, "r_multiple", value)


@dataclass(frozen=True)
class GuardState:
    """The running state of one trading day."""

    trades: tuple = field(default_factory=tuple)
    halted: bool = False
    halt_reason: HaltReason = HaltReason.NONE
    halt_detail: str = ""

    @property
    def total_r(self):
        return sum((t.r_multiple for t in self.trades), Decimal("0"))

    @property
    def trade_count(self):
        return len(self.trades)

    @property
    def violation_count(self):
        return sum(1 for t in self.trades if t.rule_violation)

    @property
    def consecutive_violations(self):
        """Violations at the end of the sequence, not the total.

        The plan says *consecutive*, so a clean trade resets the count. Counting
        the total instead would end a session that had already corrected itself.
        """
        count = 0
        for trade in reversed(self.trades):
            if not trade.rule_violation:
                break
            count += 1
        return count

    @property
    def can_trade(self):
        return not self.halted


def evaluate(trades, *, max_daily_loss_r=DEFAULT_MAX_DAILY_LOSS_R,
             max_consecutive_violations=DEFAULT_MAX_CONSECUTIVE_VIOLATIONS,
             max_trades=DEFAULT_MAX_TRADES, manual_halt=False,
             manual_reason=""):
    """Decide whether the session may continue, and why not if it may not.

    Checks run in order of severity: a manual halt outranks everything, then the
    loss cap, then violations, then the trade count. The first reason found is
    the one reported, so the record names the binding constraint.
    """
    trades = tuple(trades)
    for trade in trades:
        if not isinstance(trade, TradeOutcome):
            raise GuardError("trades must be TradeOutcome instances")
    loss_cap = _d(max_daily_loss_r, "max_daily_loss_r")
    violation_cap = _d(max_consecutive_violations, "max_consecutive_violations")
    trade_cap = _d(max_trades, "max_trades")
    if loss_cap <= 0:
        raise GuardError("max_daily_loss_r must be positive")
    if violation_cap < 1:
        raise GuardError("max_consecutive_violations must be at least 1")
    if trade_cap < 1:
        raise GuardError("max_trades must be at least 1")

    state = GuardState(trades=trades)

    if manual_halt:
        return GuardState(trades, True, HaltReason.MANUAL,
                          manual_reason or "manual halt")

    total = state.total_r
    if total <= -loss_cap:
        return GuardState(trades, True, HaltReason.DAILY_LOSS_CAP,
                          f"total {total:.2f}R has reached the -{loss_cap}R cap")

    consecutive = state.consecutive_violations
    if consecutive >= violation_cap:
        return GuardState(trades, True, HaltReason.CONSECUTIVE_VIOLATIONS,
                          f"{consecutive} consecutive rule violations "
                          f"(cap {violation_cap})")

    if state.trade_count >= trade_cap:
        return GuardState(trades, True, HaltReason.MAX_TRADES,
                          f"{state.trade_count} trades reached the cap "
                          f"of {trade_cap}")

    return state


def _d(value, field_name):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise GuardError(f"{field_name}: invalid numeric value") from None
    if not parsed.is_finite():
        raise GuardError(f"{field_name}: must be finite")
    return parsed


@dataclass(frozen=True)
class ChecklistItem:
    """One line of the pre-trade checklist."""

    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class ChecklistResult:
    """The pre-trade checklist verdict. Any failure blocks the trade."""

    items: tuple
    allowed: bool

    @property
    def failures(self):
        return tuple(i for i in self.items if not i.passed)


def pre_trade_checklist(*, in_session_window, structure_aligned,
                        cost_within_budget, post_only_entry, reduce_only_exit,
                        within_daily_cap, cost_pct_of_risk=None,
                        max_cost_pct=Decimal("0.15")):
    """The plan's 10-second checklist, as a fail-closed gate.

    Every item must pass. The cost item is checked twice on purpose: the caller
    may assert it, and the measured percentage is checked independently, because
    an asserted cost check is exactly the kind of item that gets ticked without
    being done.
    """
    items = [
        ChecklistItem("session", bool(in_session_window),
                      "inside a high-liquidity window with no imminent macro "
                      "release" if in_session_window
                      else "outside the session window or near a macro release"),
        ChecklistItem("alignment", bool(structure_aligned),
                      "setup agrees with the higher-timeframe structure"
                      if structure_aligned
                      else "setup disagrees with the higher-timeframe structure"),
        ChecklistItem("cost", bool(cost_within_budget),
                      "stop wide enough for fees and spread"
                      if cost_within_budget
                      else "fees and spread exceed the risk budget"),
        ChecklistItem("post_only", bool(post_only_entry),
                      "PostOnly on entry" if post_only_entry
                      else "entry is not PostOnly, so it pays the taker fee"),
        ChecklistItem("reduce_only", bool(reduce_only_exit),
                      "ReduceOnly on take-profit" if reduce_only_exit
                      else "take-profit is not ReduceOnly"),
        ChecklistItem("cap", bool(within_daily_cap),
                      "within the daily loss cap and trade count"
                      if within_daily_cap
                      else "daily loss cap or trade count reached"),
    ]
    if cost_pct_of_risk is not None:
        pct = _d(cost_pct_of_risk, "cost_pct_of_risk")
        cap = _d(max_cost_pct, "max_cost_pct")
        if pct < 0:
            raise GuardError("cost_pct_of_risk must be non-negative")
        if cap <= 0:
            raise GuardError("max_cost_pct must be positive")
        items.append(ChecklistItem(
            "cost_measured", pct <= cap,
            f"measured cost {pct * 100:.1f}% of risk"
            + ("" if pct <= cap else f" exceeds the {cap * 100:.0f}% cap")))
    return ChecklistResult(tuple(items), all(i.passed for i in items))
