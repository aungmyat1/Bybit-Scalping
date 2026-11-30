"""Account identity and order-size guards.

Source: the `bybit_connector` configuration in the MT5 research tree, which
pins `BYBIT_EXPECTED_DEMO_UID`, `ALLOWED_SYMBOLS`, `MAX_ORDER_USDT`,
`MAX_ORDER_QTY_BTC`, `MAX_OPEN_POSITIONS` and `MAX_DAILY_LOSS_USDT`. This
project had none of them, which meant a session could run against the wrong
account, on an unlisted symbol, at an unbounded size.

The three guards here are ordered by consequence:

1. **Account identity.** A session against the wrong UID is not a degraded
   session, it is a session on someone else's money. A mismatch raises.
2. **Symbol allowlist.** A symbol outside the declared list is not a setup
   problem; the account was never meant to trade it.
3. **Order size.** A notional above the cap is a sizing bug, and it is the one
   that turns a small mistake into a large one.

All three fail closed. A missing configuration is not "no limit" — it is a
refusal to start, because an unconfigured cap is indistinguishable from an
infinite one.

Pure functions plus one env reader. No network, no clock.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation


class AccountError(ValueError):
    """A configuration or identity problem that must stop the session."""


def _d(value, field_name):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise AccountError(f"{field_name}: invalid numeric value") from None
    if not parsed.is_finite():
        raise AccountError(f"{field_name}: must be finite")
    return parsed


def _env(env, name, default=None):
    env = os.environ if env is None else env
    value = env.get(name)
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().strip('"').strip("'")


@dataclass(frozen=True)
class AccountLimits:
    """The declared limits a session must respect.

    Every field is required. A default would be a guess about how much money is
    at risk, and a guess is exactly what this module exists to prevent.
    """

    expected_uid: str
    allowed_symbols: tuple
    max_order_usdt: Decimal
    max_order_qty: Decimal
    max_open_positions: int
    max_daily_loss_usdt: Decimal
    dry_run: bool = True

    def __post_init__(self):
        if not self.expected_uid:
            raise AccountError("expected_uid is required")
        symbols = tuple(str(s).strip().upper() for s in self.allowed_symbols)
        if not symbols:
            raise AccountError("allowed_symbols must not be empty")
        object.__setattr__(self, "allowed_symbols", symbols)
        for name in ("max_order_usdt", "max_order_qty", "max_daily_loss_usdt"):
            value = _d(getattr(self, name), name)
            if value <= 0:
                raise AccountError(f"{name} must be positive")
            object.__setattr__(self, name, value)
        if int(self.max_open_positions) < 1:
            raise AccountError("max_open_positions must be at least 1")
        object.__setattr__(self, "max_open_positions",
                           int(self.max_open_positions))

    @classmethod
    def from_env(cls, env=None):
        """Read the limits from the environment, refusing to invent any.

        The variable names match the `bybit_connector` configuration so the
        same `.env` can drive both projects without translation.
        """
        expected_uid = _env(env, "BYBIT_EXPECTED_DEMO_UID") or _env(
            env, "EXPECTED_DEMO_UID")
        if not expected_uid:
            raise AccountError(
                "BYBIT_EXPECTED_DEMO_UID is not set; refusing to run without "
                "an account identity pin")
        raw_symbols = _env(env, "ALLOWED_SYMBOLS")
        if not raw_symbols:
            raise AccountError(
                "ALLOWED_SYMBOLS is not set; refusing to run without a symbol "
                "allowlist")
        symbols = tuple(s for s in raw_symbols.split(",") if s.strip())

        def required(name):
            value = _env(env, name)
            if value is None:
                raise AccountError(f"{name} is not set; refusing to guess a limit")
            return value

        dry_run = str(_env(env, "DRY_RUN", "true")).lower() in ("1", "true", "yes")
        return cls(
            expected_uid=expected_uid,
            allowed_symbols=symbols,
            max_order_usdt=required("MAX_ORDER_USDT"),
            max_order_qty=required("MAX_ORDER_QTY_BTC"),
            max_open_positions=int(required("MAX_OPEN_POSITIONS")),
            max_daily_loss_usdt=required("MAX_DAILY_LOSS_USDT"),
            dry_run=dry_run,
        )


def verify_account(limits, *, actual_uid):
    """Confirm the session is running against the pinned account.

    A mismatch is not recoverable: every subsequent risk decision would be
    computed against the wrong equity. Raises rather than returning a verdict,
    because there is no safe way to continue.
    """
    if not isinstance(limits, AccountLimits):
        raise AccountError("limits must be an AccountLimits")
    actual = str(actual_uid).strip()
    if not actual:
        raise AccountError("the exchange did not report a UID")
    if actual != limits.expected_uid:
        raise AccountError(
            f"account mismatch: expected UID {limits.expected_uid}, "
            f"exchange reports {actual}; refusing to trade the wrong account")
    return True


def check_symbol(limits, symbol):
    """Confirm the symbol is on the declared allowlist."""
    if not isinstance(limits, AccountLimits):
        raise AccountError("limits must be an AccountLimits")
    normalised = str(symbol).strip().upper()
    if normalised not in limits.allowed_symbols:
        raise AccountError(
            f"{normalised} is not in ALLOWED_SYMBOLS "
            f"({', '.join(limits.allowed_symbols)})")
    return True


@dataclass(frozen=True)
class SizeVerdict:
    """Whether a proposed order fits inside the declared caps."""

    allowed: bool
    notional: Decimal
    qty: Decimal
    reason: str


def check_order_size(limits, *, price, qty):
    """Confirm an order is inside both the notional and the quantity cap.

    Both caps are checked because they fail differently: the notional cap
    catches a large position in a cheap asset, the quantity cap catches a large
    position in an expensive one. Checking only one leaves the other open.
    """
    if not isinstance(limits, AccountLimits):
        raise AccountError("limits must be an AccountLimits")
    p = _d(price, "price")
    q = _d(qty, "qty")
    if p <= 0:
        raise AccountError("price must be positive")
    if q <= 0:
        raise AccountError("qty must be positive")
    notional = p * q
    if notional > limits.max_order_usdt:
        return SizeVerdict(
            False, notional, q,
            f"ORDER_TOO_LARGE: notional {notional:.2f} USDT exceeds "
            f"MAX_ORDER_USDT {limits.max_order_usdt}")
    if q > limits.max_order_qty:
        return SizeVerdict(
            False, notional, q,
            f"QTY_TOO_LARGE: {q} exceeds MAX_ORDER_QTY_BTC "
            f"{limits.max_order_qty}")
    return SizeVerdict(True, notional, q, "within caps")


def check_open_positions(limits, *, open_count):
    """Confirm another position would not exceed the declared maximum."""
    if not isinstance(limits, AccountLimits):
        raise AccountError("limits must be an AccountLimits")
    count = int(open_count)
    if count < 0:
        raise AccountError("open_count must be non-negative")
    if count >= limits.max_open_positions:
        return SizeVerdict(
            False, Decimal("0"), Decimal("0"),
            f"MAX_POSITIONS: {count} open, cap is "
            f"{limits.max_open_positions}")
    return SizeVerdict(True, Decimal("0"), Decimal("0"), "within cap")


def effective_max_notional(limits, *, price):
    """Which cap actually binds, and the notional it implies.

    The two caps are declared in different units and can disagree by a large
    factor. At BTC 93,000 a 0.001 BTC quantity cap implies a 93 USDT notional
    cap, while a 500 USDT notional cap implies 0.0054 BTC - the quantity cap is
    5.4x tighter. Reporting which one binds makes the disagreement visible
    instead of leaving the operator to discover it when every ticket is
    blocked.
    """
    if not isinstance(limits, AccountLimits):
        raise AccountError("limits must be an AccountLimits")
    p = _d(price, "price")
    if p <= 0:
        raise AccountError("price must be positive")
    by_notional = limits.max_order_usdt
    by_qty = limits.max_order_qty * p
    binding = "MAX_ORDER_QTY_BTC" if by_qty < by_notional else "MAX_ORDER_USDT"
    return {
        "binding": binding,
        "max_notional": min(by_notional, by_qty),
        "by_notional": by_notional,
        "by_qty": by_qty,
        "ratio": (max(by_notional, by_qty) / min(by_notional, by_qty)),
    }


def daily_loss_limit_r(limits, *, equity, risk_frac):
    """Convert the USDT daily loss cap into R, which is what the guard uses.

    The guard works in R because R is the unit the risk model is expressed in.
    The cap is declared in USDT because that is the unit the owner thinks in.

    The conversion needs `risk_frac`, not just equity. One R is `risk_frac` of
    equity, so a cap of `max_daily_loss_usdt / equity` of equity is
    `(max_daily_loss_usdt / equity) / risk_frac` R. Omitting the division
    understates the cap by the risk fraction - a 100 USDT cap on 1,000 equity
    at 1% risk is 10R, not 0.1R.
    """
    if not isinstance(limits, AccountLimits):
        raise AccountError("limits must be an AccountLimits")
    eq = _d(equity, "equity")
    if eq <= 0:
        raise AccountError("equity must be positive")
    risk = _d(risk_frac, "risk_frac")
    if risk <= 0:
        raise AccountError("risk_frac must be positive")
    return (limits.max_daily_loss_usdt / eq) / risk
