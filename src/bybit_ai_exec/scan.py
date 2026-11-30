"""Scan decisions: the record of what was watched and what was decided.

This is the module that makes R1 possible. A system that only records trades can
never prove it was watching; a system that records `NO_SETUP` can.

Design sources:

- EU RTS 24 Art. 2 requires recording the person *or algorithm* responsible for
  the investment decision separately from the one responsible for execution.
  Hence `decided_by` and `executed_by` are distinct fields.
- FIX `OrdRejReason <103>` supplies a controlled rejection vocabulary rather
  than free text.
- freqtrade's `ProtectionReturn(lock, until, reason, lock_side)` treats a
  suppression as a first-class, expiring, reasoned object. `Block` follows it.
- freqtrade's `ExitCheckTuple` pairs a machine enum with a free-text reason;
  `DecisionRecord` does the same.
- Bailey & Lopez de Prado's Deflated Sharpe Ratio needs the number of trials
  attempted, so rejected candidates are counted, not discarded.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

DECISION_SCHEMA = """CREATE TABLE IF NOT EXISTS decisions (
id INTEGER PRIMARY KEY,
session_id TEXT NOT NULL,
symbol TEXT NOT NULL,
category TEXT NOT NULL,
card TEXT NOT NULL,
decided_utc TEXT NOT NULL,
decision TEXT NOT NULL,
reason_code TEXT NOT NULL,
detail TEXT,
decided_by TEXT NOT NULL,
executed_by TEXT,
spec_sha256 TEXT,
tz_offset_minutes INTEGER NOT NULL,
UNIQUE(session_id, symbol, card, decided_utc))"""

BLOCK_SCHEMA = """CREATE TABLE IF NOT EXISTS blocks (
id INTEGER PRIMARY KEY,
session_id TEXT NOT NULL,
scope TEXT NOT NULL,
symbol TEXT,
reason_code TEXT NOT NULL,
reason TEXT NOT NULL,
locked_utc TEXT NOT NULL,
until_utc TEXT,
lock_side TEXT)"""


class ScanError(ValueError):
    pass


class Decision(str, Enum):
    """What the scan concluded for one watched symbol on one cycle."""

    NO_SETUP = "NO_SETUP"
    BLOCKED = "BLOCKED"
    TICKET = "TICKET"


class ReasonCode(str, Enum):
    """Closed vocabulary. An unknown code raises rather than being stored.

    Rejection codes follow FIX OrdRejReason <103> where a match exists; the
    rest are this project's own and are marked.
    """

    # FIX OrdRejReason <103> equivalents
    EXCHANGE_CLOSED = "EXCHANGE_CLOSED"          # FIX 2
    TOO_LATE_TO_ENTER = "TOO_LATE_TO_ENTER"      # FIX 4
    STALE_ORDER = "STALE_ORDER"                  # FIX 8
    INCORRECT_QUANTITY = "INCORRECT_QUANTITY"    # FIX 13
    INVALID_PRICE_INCREMENT = "INVALID_PRICE_INCREMENT"  # FIX 18

    # Project-specific
    NO_SETUP = "NO_SETUP"                        # watched, nothing qualified
    OUTSIDE_WINDOW = "OUTSIDE_WINDOW"            # dead zone or window closed
    SPREAD_TOO_WIDE = "SPREAD_TOO_WIDE"          # costs.check_spread_gate
    COST_TOO_HIGH = "COST_TOO_HIGH"              # costs.evaluate FEE_FLOOR
    NET_EV_NEGATIVE = "NET_EV_NEGATIVE"          # costs.evaluate NET_EV
    BIAS_NEUTRAL = "BIAS_NEUTRAL"                # stage 1 sit-out
    CHOP = "CHOP"                                # stage 3 veto
    EXTENDED = "EXTENDED"                        # stage 3 veto
    NEWS_WINDOW = "NEWS_WINDOW"                  # stage 3 veto
    RISK_LIMIT = "RISK_LIMIT"                    # daily loss / consecutive
    KILL_SWITCH = "KILL_SWITCH"
    DATA_STALE = "DATA_STALE"
    SETUP_FOUND = "SETUP_FOUND"                  # the only path to TICKET


def _utc(value, field_name):
    if not isinstance(value, datetime):
        raise ScanError(f"{field_name}: must be a datetime")
    if value.tzinfo is None:
        raise ScanError(f"{field_name}: must be timezone-aware")
    return value.astimezone(timezone.utc)


def _iso(value):
    return value.astimezone(timezone.utc).isoformat()


@dataclass(frozen=True)
class DecisionRecord:
    """One watched symbol, one scan cycle, one conclusion.

    `decided_by` names the algorithm that produced the decision; `executed_by`
    names the human who confirmed it, and stays empty until they do. RTS 24
    Art. 2 requires these to be recorded separately.
    """

    session_id: str
    symbol: str
    category: str
    card: str
    decided_utc: datetime
    decision: Decision
    reason_code: ReasonCode
    decided_by: str
    detail: str = ""
    executed_by: str | None = None
    tz_offset_minutes: int | None = None
    spec_sha256: str | None = None

    def __post_init__(self):
        if not self.session_id or not self.symbol or not self.card:
            raise ScanError("session_id, symbol and card are required")
        if self.category not in ("linear", "inverse", "spot"):
            raise ScanError(f"unsupported category: {self.category}")
        if not isinstance(self.decision, Decision):
            raise ScanError("decision must be a Decision")
        if not isinstance(self.reason_code, ReasonCode):
            raise ScanError("reason_code must be a ReasonCode")
        if not self.decided_by:
            raise ScanError("decided_by is required")
        if self.decision is Decision.TICKET and (
                not isinstance(self.spec_sha256, str)
                or len(self.spec_sha256) != 64
                or any(c not in "0123456789abcdef" for c in self.spec_sha256)):
            raise ScanError("a TICKET requires the pinned spec SHA-256")
        # Capture the offset before normalising to UTC: RTS 25 Art. 1 requires
        # the offset to be recorded, not silently discarded.
        if self.tz_offset_minutes is None:
            offset = self.decided_utc.utcoffset() if isinstance(
                self.decided_utc, datetime) else None
            object.__setattr__(
                self, "tz_offset_minutes",
                int(offset.total_seconds() // 60) if offset else 0,
            )
        object.__setattr__(self, "decided_utc", _utc(self.decided_utc, "decided_utc"))
        if self.decision is Decision.TICKET and self.reason_code is not ReasonCode.SETUP_FOUND:
            raise ScanError("a TICKET must carry reason_code SETUP_FOUND")
        if self.decision is not Decision.TICKET and self.reason_code is ReasonCode.SETUP_FOUND:
            raise ScanError("SETUP_FOUND requires decision TICKET")


@dataclass(frozen=True)
class Block:
    """A suppression with an expiry and a reason, following freqtrade's
    ProtectionReturn shape. `scope` is "global" or "symbol"."""

    session_id: str
    scope: str
    reason_code: ReasonCode
    reason: str
    locked_utc: datetime
    symbol: str | None = None
    until_utc: datetime | None = None
    lock_side: str | None = None

    def __post_init__(self):
        if self.scope not in ("global", "symbol"):
            raise ScanError("scope must be 'global' or 'symbol'")
        if self.scope == "symbol" and not self.symbol:
            raise ScanError("a symbol-scoped block requires a symbol")
        if not isinstance(self.reason_code, ReasonCode):
            raise ScanError("reason_code must be a ReasonCode")
        if not self.reason:
            raise ScanError("reason is required")
        object.__setattr__(self, "locked_utc", _utc(self.locked_utc, "locked_utc"))
        if self.until_utc is not None:
            until = _utc(self.until_utc, "until_utc")
            if until <= self.locked_utc:
                raise ScanError("until_utc must be after locked_utc")
            object.__setattr__(self, "until_utc", until)
        if self.lock_side not in (None, "Buy", "Sell"):
            raise ScanError("lock_side must be None, 'Buy' or 'Sell'")

    def is_active(self, now):
        moment = _utc(now, "now")
        if moment < self.locked_utc:
            return False
        return self.until_utc is None or moment < self.until_utc


class ScanStore:
    """SQLite persistence for decisions and blocks."""

    def __init__(self, path="trades.db"):
        self.path = str(path)
        with self._db() as db:
            db.execute(DECISION_SCHEMA)
            db.execute(BLOCK_SCHEMA)
            columns = {row[1] for row in db.execute("PRAGMA table_info(decisions)")}
            if "spec_sha256" not in columns:
                db.execute("ALTER TABLE decisions ADD COLUMN spec_sha256 TEXT")

    def _db(self):
        return sqlite3.connect(self.path)

    def record(self, record):
        with self._db() as db:
            db.execute(
                "INSERT INTO decisions(session_id,symbol,category,card,decided_utc,"
                "decision,reason_code,detail,decided_by,executed_by,spec_sha256,"
                "tz_offset_minutes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (record.session_id, record.symbol, record.category, record.card,
                 _iso(record.decided_utc), record.decision.value,
                 record.reason_code.value, record.detail, record.decided_by,
                 record.executed_by, record.spec_sha256, record.tz_offset_minutes),
            )
        return record

    def record_cycle(self, records):
        """Write one decision per watched symbol. Returns the count written.

        A cycle that writes fewer rows than it was given is a bug, not a
        partial success: the caller passes exactly one record per watch item.
        """
        records = list(records)
        if not records:
            raise ScanError("a scan cycle must produce at least one decision")
        session_ids = {r.session_id for r in records}
        if len(session_ids) != 1:
            raise ScanError("a scan cycle must belong to exactly one session")
        with self._db() as db:
            for record in records:
                db.execute(
                    "INSERT INTO decisions(session_id,symbol,category,card,"
                    "decided_utc,decision,reason_code,detail,decided_by,"
                    "executed_by,spec_sha256,tz_offset_minutes) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (record.session_id, record.symbol, record.category,
                     record.card, _iso(record.decided_utc), record.decision.value,
                     record.reason_code.value, record.detail, record.decided_by,
                     record.executed_by, record.spec_sha256,
                     record.tz_offset_minutes),
                )
        return len(records)

    def add_block(self, block):
        with self._db() as db:
            db.execute(
                "INSERT INTO blocks(session_id,scope,symbol,reason_code,reason,"
                "locked_utc,until_utc,lock_side) VALUES(?,?,?,?,?,?,?,?)",
                (block.session_id, block.scope, block.symbol,
                 block.reason_code.value, block.reason, _iso(block.locked_utc),
                 _iso(block.until_utc) if block.until_utc else None,
                 block.lock_side),
            )
        return block

    def decisions(self, session_id):
        with self._db() as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT * FROM decisions WHERE session_id=? ORDER BY symbol,card",
                (session_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def counts(self, session_id):
        """Decision counts by decision and reason code.

        Rejected candidates are counted, not discarded: the Deflated Sharpe
        Ratio needs the number of trials attempted.
        """
        with self._db() as db:
            rows = db.execute(
                "SELECT decision,reason_code,COUNT(*) FROM decisions "
                "WHERE session_id=? GROUP BY decision,reason_code",
                (session_id,),
            ).fetchall()
        out = {"by_decision": {}, "by_reason": {}, "total": 0}
        for decision, reason, count in rows:
            out["by_decision"][decision] = out["by_decision"].get(decision, 0) + count
            out["by_reason"][reason] = out["by_reason"].get(reason, 0) + count
            out["total"] += count
        return out

    def active_blocks(self, now, symbol=None):
        with self._db() as db:
            db.row_factory = sqlite3.Row
            rows = db.execute("SELECT * FROM blocks ORDER BY id").fetchall()
        active = []
        for row in rows:
            block = Block(
                session_id=row["session_id"], scope=row["scope"],
                reason_code=ReasonCode(row["reason_code"]), reason=row["reason"],
                locked_utc=datetime.fromisoformat(row["locked_utc"]),
                symbol=row["symbol"],
                until_utc=(datetime.fromisoformat(row["until_utc"])
                           if row["until_utc"] else None),
                lock_side=row["lock_side"],
            )
            if not block.is_active(now):
                continue
            if block.scope == "global":
                active.append(block)
            elif symbol is None or block.symbol == symbol:
                active.append(block)
        return active
