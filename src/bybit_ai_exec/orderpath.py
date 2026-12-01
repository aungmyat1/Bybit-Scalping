"""The checks every order path must run, in one place.

Source: the Stage 1 readiness task, T1. The defect this closes: the session
path enforced the account pin, the symbol allowlist, the leverage cap and the
daily-loss cap, and the `confirm --submit` path enforced none of them. Two
order paths with different checks is the same class of defect as two risk
modules with different numbers - the one that is easier to reach is the one
that decides what happens.

So: one function, `order_path_checks`, that every path calls before it can
reach `submit.submit`. It is deliberately a single call rather than a list of
optional callbacks, because an optional check is a check that gets omitted.

What it enforces, and why each one belongs here rather than at a call site:

- **Demo only.** An order must never reach mainnet. `environment` resolves the
  endpoint; this refuses anything that is not demo, so a misconfigured
  `BYBIT_ENV` cannot spend real money.
- **Account pin.** A UID mismatch means every risk number is computed against
  the wrong equity.
- **Symbol allowlist.** A symbol outside the list has no declared caps.
- **Leverage cap.** Isolated only, at or below the declared maximum.
- **Daily loss cap.** The lower of the USDT cap and the percentage cap, which
  only `limits.Limits` carries.

Pure functions plus one environment read. No network.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from .account import (
    AccountError,
    AccountLimits,
    check_open_positions,
    check_order_size,
    check_symbol,
    verify_account,
)
from .limits import Limits, LimitsError


class OrderPathError(RuntimeError):
    """An order path that must not proceed."""


def _d(value, field_name):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise OrderPathError(f"{field_name}: invalid numeric value") from None
    if not parsed.is_finite():
        raise OrderPathError(f"{field_name}: must be finite")
    return parsed


@dataclass(frozen=True)
class OrderPathVerdict:
    """What the shared checks concluded, in terms the operator can act on."""

    allowed: bool
    environment: str
    checks: tuple
    detail: str = ""

    def describe(self):
        return [f"{name}: {'pass' if ok else 'FAIL'}" for name, ok in self.checks]


def assert_demo_environment(environment):
    """Refuse anything that is not the demo endpoint.

    This is the one check that must never be optional. Every other limit
    bounds a loss; this one bounds the account.
    """
    name = str(getattr(environment, "name", environment)).strip().lower()
    if name != "demo":
        raise OrderPathError(
            f"order submission requires the demo environment, resolved "
            f"{name!r}; mainnet orders are not authorized")
    return True


def order_path_checks(*, environment, limits, actual_uid, symbol, price, qty,
                      leverage, open_count, equity, trades=()):
    """Run every check an order path must pass, or raise.

    Raises rather than returning a verdict for the checks that are not
    recoverable (wrong environment, wrong account, disallowed symbol), because
    there is no safe way to continue past them. Returns a verdict for the
    checks that are a property of the order itself, so the caller can report
    which cap bound.

    `trades` is the closed-trade sequence the daily-loss cap is computed from.
    An empty sequence means no realised loss today, which is the correct
    reading at the start of a session and is not the same as "not checked".
    """
    if not isinstance(limits, Limits):
        raise OrderPathError("limits must be a limits.Limits")
    account_limits = AccountLimits.from_limits(limits)

    assert_demo_environment(environment)

    try:
        verify_account(account_limits, actual_uid=actual_uid)
    except AccountError as exc:
        raise OrderPathError(str(exc)) from None

    try:
        check_symbol(account_limits, symbol)
    except AccountError as exc:
        raise OrderPathError(str(exc)) from None

    lev = _d(leverage, "leverage")
    if lev <= 0:
        raise OrderPathError("leverage must be positive")
    if lev > limits.max_leverage:
        raise OrderPathError(
            f"leverage {lev} exceeds MAX_LEVERAGE {limits.max_leverage}")

    eq = _d(equity, "equity")
    if eq <= 0:
        raise OrderPathError("equity must be positive")

    # The daily cap is the lower of the USDT cap and the percentage cap. Using
    # the USDT cap alone silently drops the half that binds on a small account.
    cap_usdt = limits.effective_daily_loss_usdt(eq)
    realised = sum((t.r_multiple for t in trades), Decimal("0"))
    if realised <= -cap_usdt:
        raise OrderPathError(
            f"daily loss cap reached: realised {realised:.2f} USDT against a "
            f"cap of {cap_usdt:.2f} USDT")

    checks = [("environment", True), ("account_pin", True),
              ("symbol_allowlist", True), ("leverage", True),
              ("daily_loss", True)]

    try:
        positions = check_open_positions(account_limits, open_count=open_count)
    except AccountError as exc:
        raise OrderPathError(str(exc)) from None
    checks.append(("open_positions", positions.allowed))
    if not positions.allowed:
        return OrderPathVerdict(False, environment.name, tuple(checks),
                                positions.reason)

    try:
        size = check_order_size(account_limits, price=price, qty=qty)
    except AccountError as exc:
        raise OrderPathError(str(exc)) from None
    checks.append(("order_size", size.allowed))
    if not size.allowed:
        return OrderPathVerdict(False, environment.name, tuple(checks),
                                size.reason)

    return OrderPathVerdict(True, environment.name, tuple(checks), "within caps")
