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


def check_positions(journal_positions, exchange_positions, *,
                    journal_orders=(), exchange_orders=()):
    """Condition 8: no orphan or phantom positions.

    An orphan is unmanaged exposure on the exchange with no local record. A
    phantom is a local record with no exchange position. Both must be resolved
    before a new session adds to them.

    **A resting order is not a position.** Found live: a plumbing order that
    had been accepted but not filled was recorded in the journal as an open
    trade, and the exchange reported no position, so preflight called it a
    phantom and refused. That is wrong - the order is resting, which is a
    normal state. The journal's open trades are therefore matched against the
    exchange's *orders* as well as its positions, and a trade whose
    `orderLinkId` is still resting is not drift.
    """
    from .reconcile import reconcile

    resting = {str(o) for o in exchange_orders}
    # A journal trade whose order is still resting on the exchange is not a
    # phantom: it is an order that has not filled yet.
    still_resting = [p for p in journal_positions
                     if getattr(p, "order_link_id", None) in resting]
    journal_positions = [p for p in journal_positions
                         if getattr(p, "order_link_id", None) not in resting]

    result = reconcile(journal_positions, exchange_positions)
    if result.clean:
        detail = f"{len(exchange_positions)} position(s), no drift"
        if still_resting:
            detail += f"; {len(still_resting)} order(s) still resting"
        return Check("positions", True, detail)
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
                  exchange_positions, instrument_info, symbol="BTCUSDT",
                  journal_orders=(), exchange_orders=()):
    """Run every condition and return the result. Never raises for a failure."""
    checks = (
        check_environment(environment),
        check_uid(environment, actual_uid),
        check_clock(clock_offset_ms),
        check_permissions(api_info),
        check_halt(halt_path),
        check_journal_writable(journal_path),
        check_limits_hash(limits),
        check_positions(journal_positions, exchange_positions,
                        journal_orders=journal_orders,
                        exchange_orders=exchange_orders),
        check_instrument(instrument_info, symbol),
    )
    return PreflightResult(checks)


# -- the pass file --------------------------------------------------------
#
# "Required first step" is documentation until something checks it. The pass
# file is what makes it a requirement: preflight writes it on success, and the
# order paths refuse without a current one. It is short-lived, so a pass from
# this morning does not authorise an order this evening, and it carries the
# limits hash, so a pass taken under different limits does not authorise an
# order under these.

PASS_TTL_SECONDS = 900  # 15 minutes


def risk_limits_sha256(limits):
    """The hash of the risk limits, excluding the execution mode.

    `Limits.sha256()` covers every field including `dry_run`, which is correct
    for a session record: the record should say whether the session could
    submit. It is wrong for the pass file, because a pass taken with
    `DRY_RUN=true` would then never authorise a `DRY_RUN=false` submit, and the
    operator would have to re-run preflight after flipping the flag - which
    teaches them to flip the flag first and run preflight second.

    The pass is about the risk configuration, so it hashes the risk
    configuration. `dry_run` is enforced separately, twice, in `ticket.confirm`
    and `submit.submit`.
    """
    import hashlib
    import json

    canonical = dict(limits.canonical())
    canonical.pop("dry_run", None)
    blob = json.dumps(canonical, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def pass_path(env=None):
    """Where the pass file lives."""
    import os

    env = os.environ if env is None else env
    raw = str(env.get("BYBIT_PREFLIGHT_PASS_PATH", ".preflight-pass")).strip()
    return Path(raw or ".preflight-pass")


def write_pass(result, *, limits, uid, path=None, now=None, ttl_seconds=None):
    """Write the pass file after a successful preflight.

    Refuses to write a pass for a failed preflight: a pass file that can be
    written on failure is not a pass.
    """
    import json
    from datetime import datetime, timedelta, timezone

    if not isinstance(result, PreflightResult):
        raise PreflightError("write_pass needs a PreflightResult")
    if not result.passed:
        raise PreflightError(
            "refusing to write a pass for a failed preflight")
    now = now or datetime.now(timezone.utc)
    ttl = PASS_TTL_SECONDS if ttl_seconds is None else int(ttl_seconds)
    target = Path(path) if path is not None else pass_path()
    payload = {
        "written_utc": now.isoformat(),
        "expires_utc": (now + timedelta(seconds=ttl)).isoformat(),
        "limits_sha256": risk_limits_sha256(limits),
        "uid_tail": str(uid).strip()[-4:],
        "checks": len(result.checks),
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, sort_keys=True,
                                 separators=(",", ":")), encoding="utf-8")
    return payload


def read_pass(*, limits, uid, path=None, now=None):
    """Verify a pass file authorises an order now, or raise.

    Raises rather than returning a verdict: an order path that could ignore a
    `False` would be the hole this exists to close.
    """
    import json
    from datetime import datetime, timezone

    target = Path(path) if path is not None else pass_path()
    if not target.is_file():
        raise PreflightError(
            f"no preflight pass at {target}; run `bybit-ai-exec preflight` "
            f"first")
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PreflightError(f"the preflight pass is unreadable: {exc}") from None
    now = now or datetime.now(timezone.utc)
    try:
        expires = datetime.fromisoformat(str(payload["expires_utc"]))
    except (KeyError, ValueError):
        raise PreflightError("the preflight pass has no valid expiry") from None
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if now >= expires:
        raise PreflightError(
            f"the preflight pass expired at {expires.isoformat()}; re-run "
            f"`bybit-ai-exec preflight`")
    expected = risk_limits_sha256(limits)
    if payload.get("limits_sha256") != expected:
        raise PreflightError(
            "the preflight pass was taken under different limits; re-run "
            "`bybit-ai-exec preflight`")
    # The exchange reports the UID as an integer, so `str(uid)[-4:]` is the
    # only comparison that works for both an int and a string. Comparing the
    # raw values would fail for every real account.
    if payload.get("uid_tail") != str(uid).strip()[-4:]:
        raise PreflightError(
            "the preflight pass was taken against a different account; "
            "re-run `bybit-ai-exec preflight`")
    return payload
