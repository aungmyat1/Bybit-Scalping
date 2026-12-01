"""Preflight: the checks that must pass before a session may start.

Source: the Stage 1 readiness task, T6. The rule: `bybit-ai-exec preflight`
exits non-zero unless every condition holds. It is the required first step of
every session, and it is deliberately a single command rather than a checklist
in a document, because a checklist in a document is a checklist that gets
skipped.

The eight conditions, and why each one is here rather than in the session:

1. **Environment is demo.** The one check that bounds the account rather than a
   loss. A session that starts on mainnet has already failed.
2. **UID matches the pin.** A mismatch means every risk number is computed
   against the wrong equity.
3. **Clock offset is within tolerance.** A drifting clock fails every signed
   request with `retCode=10002`, and the failure looks like an auth problem.
4. **The key has no withdraw or transfer permission.** A trading key that can
   move funds is a key that can lose more than the risk model allows.
5. **HALT is absent.** A session that starts with the kill switch engaged will
   refuse every order, which is correct but should be known before it starts.
6. **The journal is writable.** A session that cannot record its decisions is
   not auditable, and an unauditable session is not a session.
7. **The limits hash is printed.** So the session record can be tied to the
   exact limits in force.
8. **No orphan or phantom positions.** Unmanaged exposure must be resolved
   before a new session adds to it.
9. **BTCUSDT instrument filters load.** A session that cannot read the tick and
   step cannot size an order.

Every check returns a `Check` rather than raising, so one failure does not hide
the others. The command exits non-zero if any check failed.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .limits import Limits


class PreflightError(RuntimeError):
    """A preflight that could not run at all."""


# The clock tolerance. Bybit's default recvWindow is 5000ms; a quarter of it is
# the point at which a request is at real risk of being rejected, so that is the
# line rather than the recvWindow itself.
CLOCK_TOLERANCE_MS = 1250

# Permissions that must be absent. A trading key needs Order and Position; it
# never needs to move funds.
FORBIDDEN_PERMISSIONS = ("Withdraw", "Transfer", "SubMemberTransfer",
                         "UniversalTransfer", "AccountTransfer")


@dataclass(frozen=True)
class Check:
    """One preflight condition."""

    name: str
    passed: bool
    detail: str

    def line(self):
        return f"[{'PASS' if self.passed else 'FAIL'}] {self.name}: {self.detail}"


@dataclass(frozen=True)
class PreflightResult:
    checks: tuple

    @property
    def passed(self):
        return all(c.passed for c in self.checks)

    @property
    def failures(self):
        return tuple(c for c in self.checks if not c.passed)

    def render(self):
        lines = [c.line() for c in self.checks]
        lines.append("")
        if self.passed:
            lines.append(f"PREFLIGHT PASS: {len(self.checks)} checks")
        else:
            lines.append(
                f"PREFLIGHT FAIL: {len(self.failures)} of "
                f"{len(self.checks)} checks failed")
            for check in self.failures:
                lines.append(f"  - {check.name}: {check.detail}")
        return "\n".join(lines)


def check_environment(environment):
    """Condition 1: the resolved environment must be demo."""
    name = str(getattr(environment, "name", environment)).strip().lower()
    if name == "demo":
        return Check("environment", True, "demo")
    return Check("environment", False,
                 f"resolved {name!r}; orders require demo")


def check_uid(environment, actual_uid):
    """Condition 2: the exchange UID must match the pin."""
    expected = str(getattr(environment, "expected_uid", "")).strip()
    actual = str(actual_uid or "").strip()
    if not actual:
        return Check("account_pin", False, "the exchange reported no UID")
    if not expected:
        return Check("account_pin", False, "no UID pin is configured")
    if actual != expected:
        return Check("account_pin", False,
                     f"expected ...{expected[-4:]}, exchange reports "
                     f"...{actual[-4:]}")
    return Check("account_pin", True, f"uid=...{actual[-4:]}")


def check_clock(offset_ms, tolerance_ms=CLOCK_TOLERANCE_MS):
    """Condition 3: the measured clock offset must be small."""
    try:
        offset = Decimal(str(offset_ms))
    except (InvalidOperation, TypeError, ValueError):
        return Check("clock", False, f"offset {offset_ms!r} is not a number")
    if abs(offset) > Decimal(str(tolerance_ms)):
        return Check("clock", False,
                     f"offset {offset}ms exceeds the {tolerance_ms}ms "
                     f"tolerance")
    return Check("clock", True, f"offset {offset}ms within {tolerance_ms}ms")


def check_permissions(api_info):
    """Condition 4: the key must not be able to move funds.

    Bybit reports permissions as a mapping of category to a list of scopes.
    A trading key has `ContractTrade: [Order, Position]` and an empty `Wallet`
    list. Anything that grants a transfer or withdraw scope is refused.
    """
    result = (api_info or {}).get("result", {}) or {}
    permissions = result.get("permissions") or {}
    granted = []
    for category, scopes in permissions.items():
        for scope in scopes or ():
            granted.append(f"{category}.{scope}")
    forbidden = [g for g in granted
                 if any(f.lower() in g.lower() for f in FORBIDDEN_PERMISSIONS)]
    if forbidden:
        return Check("permissions", False,
                     f"the key can move funds: {', '.join(forbidden)}")
    if result.get("readOnly") in (1, True):
        return Check("permissions", False,
                     "the key is read-only, so it cannot place an order")
    return Check("permissions", True,
                 f"{len(granted)} scope(s), none of them a transfer or "
                 f"withdraw")


def check_halt(path):
    """Condition 5: the kill switch must be absent."""
    target = Path(path)
    if target.exists():
        return Check("halt", False,
                     f"{target} exists; remove it to trade")
    return Check("halt", True, f"{target} absent")


def check_journal_writable(path):
    """Condition 6: the journal must be writable.

    Tested by opening it, not by checking a permission bit: a read-only
    directory and a read-only file look the same to `os.access` on some
    platforms and different to SQLite.
    """
    import sqlite3

    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(target) as db:
            db.execute("CREATE TABLE IF NOT EXISTS preflight_probe "
                       "(id INTEGER PRIMARY KEY)")
            db.execute("INSERT INTO preflight_probe DEFAULT VALUES")
            db.execute("DELETE FROM preflight_probe")
        return Check("journal", True, f"{target} writable")
    except (sqlite3.Error, OSError) as exc:
        return Check("journal", False, f"{target} is not writable: {exc}")


def check_limits_hash(limits):
    """Condition 7: the limits must resolve and hash."""
    if not isinstance(limits, Limits):
        return Check("limits", False, "limits did not resolve to a Limits")
    try:
        digest = limits.sha256()
    except Exception as exc:
        return Check("limits", False, f"cannot hash the limits: {exc}")
    return Check("limits", True, f"sha256={digest[:16]}...")


def check_positions(journal_positions, exchange_positions):
    """Condition 8: no orphan or phantom positions.

    An orphan is unmanaged exposure on the exchange with no local record. A
    phantom is a local record with no exchange position. Both must be resolved
    before a new session adds to them.
    """
    from .reconcile import reconcile

    result = reconcile(journal_positions, exchange_positions)
    if result.clean:
        return Check("positions", True,
                     f"{len(exchange_positions)} position(s), no drift")
    orphans = [d for d in result.drift if d.kind == "orphan"]
    phantoms = [d for d in result.drift if d.kind == "phantom"]
    mismatched = [d for d in result.drift if d.kind == "mismatch"]
    parts = []
    if orphans:
        parts.append(f"{len(orphans)} orphan(s)")
    if phantoms:
        parts.append(f"{len(phantoms)} phantom(s)")
    if mismatched:
        parts.append(f"{len(mismatched)} mismatch(es)")
    return Check("positions", False,
                 f"{', '.join(parts)}; run reconcile and resolve before "
                 f"starting a session")


def check_instrument(instrument_info, symbol="BTCUSDT"):
    """Condition 9: the instrument filters must load."""
    result = (instrument_info or {}).get("result", {}) or {}
    rows = result.get("list") or []
    if not rows:
        return Check("instrument", False, f"no instrument info for {symbol}")
    row = rows[0]
    lot = row.get("lotSizeFilter") or {}
    price = row.get("priceFilter") or {}
    missing = [name for name, value in (
        ("minOrderQty", lot.get("minOrderQty")),
        ("qtyStep", lot.get("qtyStep")),
        ("tickSize", price.get("tickSize"))) if not value]
    if missing:
        return Check("instrument", False,
                     f"{symbol} is missing {', '.join(missing)}")
    return Check("instrument", True,
                 f"{symbol} minQty={lot['minOrderQty']} "
                 f"qtyStep={lot['qtyStep']} tick={price['tickSize']}")


def run_preflight(*, environment, actual_uid, clock_offset_ms, api_info,
                  halt_path, journal_path, limits, journal_positions,
                  exchange_positions, instrument_info, symbol="BTCUSDT"):
    """Run every condition and return the result. Never raises for a failure."""
    checks = (
        check_environment(environment),
        check_uid(environment, actual_uid),
        check_clock(clock_offset_ms),
        check_permissions(api_info),
        check_halt(halt_path),
        check_journal_writable(journal_path),
        check_limits_hash(limits),
        check_positions(journal_positions, exchange_positions),
        check_instrument(instrument_info, symbol),
    )
    return PreflightResult(checks)
