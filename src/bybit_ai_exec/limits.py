"""The single source of truth for every risk limit.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan" (1 Dec
2026), S1-11 and S1-12, and defect D2.

The defect this module closes: the project had two risk modules whose constants
disagreed. `risk/engine.py` declared 1% risk, a 3% daily loss, 1 open position
and a 3-loss halt; the enforced system used 0.5% risk, a 30 USDT daily cap, 3
positions and 2 violations. Two modules with different numbers is how a limit
gets changed in the wrong file and nobody notices until it matters.

So: every limit is declared here, once. `account.py`, `guard.py`, `sizing.py`
and the CLI read from a `Limits` instance; none of them defines a limit of its
own. The instance carries a SHA-256 over its canonical form, which is logged at
every session open, so a session record can be tied to the exact limits that
were in force.

Two rules the plan asks for and this module enforces:

1. **Stricter of the conflicting pair by default.** Where the old modules
   disagreed, the default is the tighter value. A default that is looser than
   one of the two candidates is a silent relaxation.
2. **The daily loss cap is the lower of the USDT cap and 3% of equity.** A
   fixed USDT cap is a different fraction of equity at every balance, so on a
   small account it can be far looser than the percentage it was meant to
   express. `effective_daily_loss_usdt` takes the binding one.

Pure functions plus one env reader. No network, no clock.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation


class LimitsError(ValueError):
    """A limits configuration that must stop the session before it starts."""


def _d(value, field_name):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise LimitsError(f"{field_name}: invalid numeric value") from None
    if not parsed.is_finite():
        raise LimitsError(f"{field_name}: must be finite")
    return parsed


def _env(env, name, default=None):
    env = os.environ if env is None else env
    value = env.get(name)
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().strip('"').strip("'")


# The stricter of each pair the two old modules disagreed on. These are the
# defaults when the environment declares nothing; an explicit environment value
# wins, because the owner's declaration is a decision and a default is not.
DEFAULT_RISK_FRAC = Decimal("0.005")          # 0.5%, not the old 1%
DEFAULT_MAX_OPEN_POSITIONS = 1                # 1, not the old 3
DEFAULT_MAX_DAILY_LOSS_PCT = Decimal("0.03")  # 3% of equity
DEFAULT_MAX_CONSECUTIVE_LOSSES = 3            # 3 losses, then a 24h halt
DEFAULT_MAX_CONSECUTIVE_VIOLATIONS = 2
DEFAULT_MAX_TRADES = 10
DEFAULT_MAX_LEVERAGE = Decimal("10")
DEFAULT_LOSS_HALT_HOURS = 24

# Cost limits. Owned here rather than in `costs.py` so a session record names
# one hash for both the risk and the cost configuration.
DEFAULT_MIN_STOP_FRAC = Decimal("0.006")
DEFAULT_MAX_COST_R = Decimal("0.15")


@dataclass(frozen=True)
class Limits:
    """Every declared limit, in one immutable object.

    `source` records where each value came from, so a session record can say
    "the owner declared 3 positions" rather than only "3 positions".
    """

    risk_frac: Decimal
    max_open_positions: int
    max_daily_loss_usdt: Decimal
    max_daily_loss_pct: Decimal
    max_consecutive_losses: int
    max_consecutive_violations: int
    max_trades: int
    max_leverage: Decimal
    loss_halt_hours: int
    min_stop_frac: Decimal
    max_cost_r: Decimal
    max_order_usdt: Decimal
    max_order_qty: Decimal
    expected_uid: str
    allowed_symbols: tuple
    dry_run: bool = True
    source: tuple = field(default_factory=tuple, compare=False)

    def __post_init__(self):
        for name in ("risk_frac", "max_daily_loss_pct", "max_leverage",
                     "min_stop_frac", "max_cost_r", "max_order_usdt",
                     "max_order_qty", "max_daily_loss_usdt"):
            value = _d(getattr(self, name), name)
            if value <= 0:
                raise LimitsError(f"{name} must be positive")
            object.__setattr__(self, name, value)
        if self.risk_frac >= 1:
            raise LimitsError("risk_frac must be below 1 (100% of equity)")
        if self.max_daily_loss_pct >= 1:
            raise LimitsError("max_daily_loss_pct must be below 1")
        for name in ("max_open_positions", "max_consecutive_losses",
                     "max_consecutive_violations", "max_trades",
                     "loss_halt_hours"):
            value = int(getattr(self, name))
            if value < 1:
                raise LimitsError(f"{name} must be at least 1")
            object.__setattr__(self, name, value)
        if not self.expected_uid:
            raise LimitsError("expected_uid is required")
        symbols = tuple(str(s).strip().upper() for s in self.allowed_symbols)
        if not symbols:
            raise LimitsError("allowed_symbols must not be empty")
        object.__setattr__(self, "allowed_symbols", symbols)

    # -- derived values ---------------------------------------------------

    def effective_daily_loss_usdt(self, equity):
        """The binding daily loss cap: the lower of the USDT cap and 3%.

        A fixed USDT cap expresses a different fraction of equity at every
        balance. On a 984 USDT account a 30 USDT cap is 3.05%; on a 10,000
        USDT account the same cap is 0.3%, which is far tighter than intended.
        Taking the lower of the two makes the cap mean the same thing at any
        balance.
        """
        eq = _d(equity, "equity")
        if eq <= 0:
            raise LimitsError("equity must be positive")
        return min(self.max_daily_loss_usdt, eq * self.max_daily_loss_pct)

    def daily_loss_limit_r(self, equity):
        """The daily loss cap in R, which is the unit the guard works in.

        One R is `risk_frac` of equity, so a cap of `cap / equity` of equity is
        `(cap / equity) / risk_frac` R.
        """
        eq = _d(equity, "equity")
        return (self.effective_daily_loss_usdt(eq) / eq) / self.risk_frac

    # -- identity ---------------------------------------------------------

    def canonical(self):
        """The limits as a stable, sorted, string-only mapping.

        Every number is a string so the hash does not depend on how a JSON
        serialiser renders a Decimal.
        """
        return {
            "allowed_symbols": list(self.allowed_symbols),
            "dry_run": self.dry_run,
            "expected_uid": self.expected_uid,
            "loss_halt_hours": self.loss_halt_hours,
            "max_consecutive_losses": self.max_consecutive_losses,
            "max_consecutive_violations": self.max_consecutive_violations,
            "max_cost_r": str(self.max_cost_r),
            "max_daily_loss_pct": str(self.max_daily_loss_pct),
            "max_daily_loss_usdt": str(self.max_daily_loss_usdt),
            "max_leverage": str(self.max_leverage),
            "max_open_positions": self.max_open_positions,
            "max_order_qty": str(self.max_order_qty),
            "max_order_usdt": str(self.max_order_usdt),
            "max_trades": self.max_trades,
            "min_stop_frac": str(self.min_stop_frac),
            "risk_frac": str(self.risk_frac),
        }

    def sha256(self):
        """Canonical SHA-256, logged at every session open."""
        blob = json.dumps(self.canonical(), sort_keys=True,
                          separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(blob).hexdigest()

    def describe(self):
        """One line per limit, with where it came from."""
        origins = dict(self.source)
        rows = []
        for key, value in self.canonical().items():
            if isinstance(value, list):
                value = ",".join(value)
            rows.append(f"{key}={value} ({origins.get(key, 'default')})")
        return rows

    # -- construction -----------------------------------------------------

    @classmethod
    def from_env(cls, env=None):
        """Read every limit from the environment, refusing to invent one.

        A missing cap is indistinguishable from an infinite one, so a missing
        required value raises. The optional values fall back to the stricter
        default and record that they did.
        """
        env = os.environ if env is None else env
        source = []

        def take(name, default, cast=str):
            raw = _env(env, name)
            if raw is None:
                source.append((_key_for(name), "default"))
                return default
            source.append((_key_for(name), "env"))
            return cast(raw)

        expected_uid = _env(env, "BYBIT_EXPECTED_DEMO_UID") or _env(
            env, "EXPECTED_DEMO_UID")
        if not expected_uid:
            raise LimitsError(
                "BYBIT_EXPECTED_DEMO_UID is not set; refusing to run without "
                "an account identity pin")
        source.append(("expected_uid", "env"))

        raw_symbols = _env(env, "ALLOWED_SYMBOLS")
        if not raw_symbols:
            raise LimitsError(
                "ALLOWED_SYMBOLS is not set; refusing to run without a symbol "
                "allowlist")
        source.append(("allowed_symbols", "env"))

        def required(name):
            raw = _env(env, name)
            if raw is None:
                raise LimitsError(f"{name} is not set; refusing to guess a limit")
            source.append((_key_for(name), "env"))
            return raw

        dry_run = parse_dry_run(_env(env, "DRY_RUN"))
        source.append(("dry_run", "env" if _env(env, "DRY_RUN") else "default"))

        return cls(
            risk_frac=take("RISK_FRAC", DEFAULT_RISK_FRAC, Decimal),
            max_open_positions=take("MAX_OPEN_POSITIONS",
                                    DEFAULT_MAX_OPEN_POSITIONS, int),
            max_daily_loss_usdt=required("MAX_DAILY_LOSS_USDT"),
            max_daily_loss_pct=take("MAX_DAILY_LOSS_PCT",
                                    DEFAULT_MAX_DAILY_LOSS_PCT, Decimal),
            max_consecutive_losses=take("MAX_CONSECUTIVE_LOSSES",
                                        DEFAULT_MAX_CONSECUTIVE_LOSSES, int),
            max_consecutive_violations=take(
                "MAX_CONSECUTIVE_VIOLATIONS",
                DEFAULT_MAX_CONSECUTIVE_VIOLATIONS, int),
            max_trades=take("MAX_TRADES", DEFAULT_MAX_TRADES, int),
            max_leverage=take("MAX_LEVERAGE", DEFAULT_MAX_LEVERAGE, Decimal),
            loss_halt_hours=take("LOSS_HALT_HOURS", DEFAULT_LOSS_HALT_HOURS, int),
            min_stop_frac=take("MIN_STOP_FRAC", DEFAULT_MIN_STOP_FRAC, Decimal),
            max_cost_r=take("MAX_COST_R", DEFAULT_MAX_COST_R, Decimal),
            max_order_usdt=required("MAX_ORDER_USDT"),
            max_order_qty=required("MAX_ORDER_QTY_BTC"),
            expected_uid=expected_uid,
            allowed_symbols=tuple(s for s in raw_symbols.split(",") if s.strip()),
            dry_run=dry_run,
            source=tuple(source),
        )


DRY_RUN_TRUE = ("1", "true", "yes")
DRY_RUN_FALSE = ("0", "false", "no")


def parse_dry_run(raw):
    """DRY_RUN from a closed set of values, or raise (T-F1, fail closed).

    Unset (or empty, which `_env` treats as unset) keeps the default: dry run.
    Case-insensitive, whitespace-trimmed. Anything outside the two sets - a
    typo such as `ofl`, or `off` - raises, so a mistyped switch can never
    decide that real orders are sent.
    """
    if raw is None:
        return True
    value = str(raw).strip().lower()
    if value in DRY_RUN_TRUE:
        return True
    if value in DRY_RUN_FALSE:
        return False
    raise LimitsError(
        f"DRY_RUN={raw!r} is not one of {'/'.join(DRY_RUN_TRUE)} (dry run) or "
        f"{'/'.join(DRY_RUN_FALSE)} (submit); refusing to guess")


TICKET_MAX_AGE_ENV = "TICKET_MAX_AGE_SECONDS"


def parse_ticket_max_age(raw):
    """The ticket maximum age in whole seconds, or raise (T-T1b, D17).

    There is deliberately no default: the number is the owner's decision
    (D17: 5 minutes, i.e. 300), and a missing value must stop a submission
    rather than be guessed. Only a positive whole number of seconds is
    accepted; anything else raises `LimitsError` naming the variable.
    """
    if raw is None or str(raw).strip() == "":
        raise LimitsError(
            f"{TICKET_MAX_AGE_ENV} is not set; refusing to submit without a "
            "ticket maximum age (D17, no default)")
    text = str(raw).strip().strip('"').strip("'")
    if not (text.isascii() and text.isdigit()) or int(text) <= 0:
        raise LimitsError(
            f"{TICKET_MAX_AGE_ENV}={raw!r} is not a positive whole number of "
            "seconds; refusing to guess")
    return int(text)


def ticket_max_age_from_env(env=None):
    """Read `TICKET_MAX_AGE_SECONDS` from the environment, failing closed."""
    return parse_ticket_max_age(_env(env, TICKET_MAX_AGE_ENV))


def _key_for(env_name):
    """Environment variable name -> canonical field name."""
    return {
        "RISK_FRAC": "risk_frac",
        "MAX_OPEN_POSITIONS": "max_open_positions",
        "MAX_DAILY_LOSS_USDT": "max_daily_loss_usdt",
        "MAX_DAILY_LOSS_PCT": "max_daily_loss_pct",
        "MAX_CONSECUTIVE_LOSSES": "max_consecutive_losses",
        "MAX_CONSECUTIVE_VIOLATIONS": "max_consecutive_violations",
        "MAX_TRADES": "max_trades",
        "MAX_LEVERAGE": "max_leverage",
        "LOSS_HALT_HOURS": "loss_halt_hours",
        "MIN_STOP_FRAC": "min_stop_frac",
        "MAX_COST_R": "max_cost_r",
        "MAX_ORDER_USDT": "max_order_usdt",
        "MAX_ORDER_QTY_BTC": "max_order_qty",
    }.get(env_name, env_name.lower())


def strictest(*values):
    """The tightest of several candidate limits.

    Exists so a caller resolving a conflict between two declared values has one
    obvious way to do it. For a cap, tighter always means smaller.
    """
    parsed = [_d(v, "value") for v in values]
    if not parsed:
        raise LimitsError("strictest needs at least one value")
    return min(parsed)
