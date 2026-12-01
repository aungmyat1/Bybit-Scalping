"""Trading session and watch list.

A session is the unit R1 counts: ten consecutive fault-free sessions. Without a
session object there is nothing to count, and without a watch list there is no
record of what was supposed to be watched.

Session windows come from docs/archive/PLAYBOOK.md section 4. They are UTC and assume
winter time; the DST shift is applied by the caller, not guessed here.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation

SESSION_SCHEMA = """CREATE TABLE IF NOT EXISTS sessions (
id INTEGER PRIMARY KEY,
session_id TEXT NOT NULL UNIQUE,
started_utc TEXT NOT NULL,
ended_utc TEXT,
venue TEXT NOT NULL,
account_alias TEXT NOT NULL,
fault_count INTEGER NOT NULL DEFAULT 0,
notes TEXT)"""

WATCH_SCHEMA = """CREATE TABLE IF NOT EXISTS watch_items (
id INTEGER PRIMARY KEY,
session_id TEXT NOT NULL,
symbol TEXT NOT NULL,
category TEXT NOT NULL,
card TEXT NOT NULL,
window_start_utc TEXT NOT NULL,
window_end_utc TEXT NOT NULL,
timeframe TEXT NOT NULL,
UNIQUE(session_id, symbol, card))"""


class SessionError(ValueError):
    pass


def _utc(value, field_name):
    if not isinstance(value, datetime):
        raise SessionError(f"{field_name}: must be a datetime")
    if value.tzinfo is None:
        raise SessionError(f"{field_name}: must be timezone-aware")
    return value.astimezone(timezone.utc)


def _iso(value):
    return value.astimezone(timezone.utc).isoformat()


@dataclass(frozen=True)
class WatchItem:
    """One instrument, one card, one window. The unit a scan iterates over."""

    symbol: str
    category: str
    card: str
    window_start_utc: datetime
    window_end_utc: datetime
    timeframe: str

    def __post_init__(self):
        if not self.symbol or not self.card:
            raise SessionError("symbol and card are required")
        if self.category not in ("linear", "inverse", "spot"):
            raise SessionError(f"unsupported category: {self.category}")
        start = _utc(self.window_start_utc, "window_start_utc")
        end = _utc(self.window_end_utc, "window_end_utc")
        if end <= start:
            raise SessionError("window_end_utc must be after window_start_utc")
        object.__setattr__(self, "window_start_utc", start)
        object.__setattr__(self, "window_end_utc", end)

    def is_open(self, now):
        """True when now falls inside the window. Half-open: [start, end)."""
        moment = _utc(now, "now")
        return self.window_start_utc <= moment < self.window_end_utc


@dataclass(frozen=True)
class Session:
    """A bounded period of watching. Faults are counted, never inferred."""

    session_id: str
    started_utc: datetime
    venue: str
    account_alias: str
    ended_utc: datetime | None = None
    fault_count: int = 0
    notes: str = ""
    watch_items: tuple = field(default_factory=tuple)

    def __post_init__(self):
        if not self.session_id:
            raise SessionError("session_id is required")
        if not self.venue or not self.account_alias:
            raise SessionError("venue and account_alias are required")
        object.__setattr__(self, "started_utc", _utc(self.started_utc, "started_utc"))
        if self.ended_utc is not None:
            ended = _utc(self.ended_utc, "ended_utc")
            if ended < self.started_utc:
                raise SessionError("ended_utc must not precede started_utc")
            object.__setattr__(self, "ended_utc", ended)
        if self.fault_count < 0:
            raise SessionError("fault_count must be non-negative")

    @property
    def is_closed(self):
        return self.ended_utc is not None

    @property
    def is_fault_free(self):
        return self.is_closed and self.fault_count == 0


def make_session_id(started_utc, venue, account_alias):
    """Deterministic, sortable, and unique per venue/account/start."""
    start = _utc(started_utc, "started_utc")
    stamp = start.strftime("%Y%m%dT%H%M%SZ")
    safe_venue = "".join(c for c in venue if c.isalnum() or c in "-_")[:12]
    safe_account = "".join(c for c in account_alias if c.isalnum() or c in "-_")[:12]
    if not safe_venue or not safe_account:
        raise SessionError("venue and account_alias must contain alphanumerics")
    return f"sess-{stamp}-{safe_venue}-{safe_account}"


def window_utc(day, start_hour, end_hour):
    """Build a UTC window on a given date. end_hour may be 24 for midnight."""
    if not isinstance(day, datetime):
        raise SessionError("day must be a datetime")
    base = _utc(day, "day").replace(hour=0, minute=0, second=0, microsecond=0)
    if not (0 <= start_hour <= 24 and 0 <= end_hour <= 24):
        raise SessionError("hours must be within 0..24")
    if end_hour <= start_hour:
        raise SessionError("end_hour must be after start_hour")
    return base + timedelta(hours=start_hour), base + timedelta(hours=end_hour)


class SessionStore:
    """SQLite persistence for sessions and their watch items."""

    def __init__(self, path="trades.db"):
        self.path = str(path)
        with self._db() as db:
            db.execute(SESSION_SCHEMA)
            db.execute(WATCH_SCHEMA)

    def _db(self):
        return sqlite3.connect(self.path)

    def open_session(self, session):
        if session.is_closed:
            raise SessionError("cannot open an already closed session")
        with self._db() as db:
            db.execute(
                "INSERT INTO sessions(session_id,started_utc,venue,account_alias,"
                "fault_count,notes) VALUES(?,?,?,?,?,?)",
                (session.session_id, _iso(session.started_utc), session.venue,
                 session.account_alias, session.fault_count, session.notes),
            )
            for item in session.watch_items:
                db.execute(
                    "INSERT INTO watch_items(session_id,symbol,category,card,"
                    "window_start_utc,window_end_utc,timeframe) VALUES(?,?,?,?,?,?,?)",
                    (session.session_id, item.symbol, item.category, item.card,
                     _iso(item.window_start_utc), _iso(item.window_end_utc),
                     item.timeframe),
                )
        return session.session_id

    def close_session(self, session_id, ended_utc, fault_count=0, notes=None):
        ended = _utc(ended_utc, "ended_utc")
        if fault_count < 0:
            raise SessionError("fault_count must be non-negative")
        with self._db() as db:
            row = db.execute(
                "SELECT ended_utc FROM sessions WHERE session_id=?", (session_id,)
            ).fetchone()
            if row is None:
                raise SessionError(f"unknown session: {session_id}")
            if row[0] is not None:
                raise SessionError(f"session already closed: {session_id}")
            if notes is None:
                db.execute(
                    "UPDATE sessions SET ended_utc=?,fault_count=? WHERE session_id=?",
                    (_iso(ended), int(fault_count), session_id),
                )
            else:
                db.execute(
                    "UPDATE sessions SET ended_utc=?,fault_count=?,notes=? "
                    "WHERE session_id=?",
                    (_iso(ended), int(fault_count), notes, session_id),
                )

    def get_session(self, session_id):
        with self._db() as db:
            db.row_factory = sqlite3.Row
            row = db.execute(
                "SELECT * FROM sessions WHERE session_id=?", (session_id,)
            ).fetchone()
        return dict(row) if row else None

    def watch_items(self, session_id):
        with self._db() as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT * FROM watch_items WHERE session_id=? ORDER BY symbol,card",
                (session_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def fault_free_streak(self, decisions=None):
        """Consecutive closed, fault-free, *covered* sessions, newest first.

        A fault resets the count to zero. An open session does not count and
        does not break the streak — it simply has not finished yet.

        A session with no recorded decision is not a qualifying session. Without
        this, ten open/close calls with the default `fault_count=0` would
        produce a ten-session streak without anything ever being scanned, which
        would make R1 satisfiable by doing nothing. `decisions` is a callable
        taking a session_id and returning the number of decisions recorded for
        it; when omitted, coverage is not checked and the caller is trusting
        itself.
        """
        with self._db() as db:
            rows = db.execute(
                "SELECT session_id,ended_utc,fault_count FROM sessions "
                "ORDER BY started_utc DESC"
            ).fetchall()
        streak = 0
        for session_id, ended, faults in rows:
            if ended is None:
                continue
            if faults != 0:
                break
            if decisions is None:
                try:
                    with self._db() as db:
                        row = db.execute(
                            "SELECT COUNT(*) FROM decisions WHERE session_id=?",
                            (session_id,),
                        ).fetchone()
                    covered = bool(row and row[0] > 0)
                except sqlite3.Error:
                    covered = False
            else:
                covered = decisions(session_id) > 0
            if not covered:
                break
            streak += 1
        return streak

    def coverage(self, session_id, decisions=None):
        """What a session actually did, for the R1 record.

        Returns the watch-item count and the decision count, so a session that
        watched nothing is visibly empty rather than silently passing.
        """
        items = self.watch_items(session_id)
        if decisions is not None:
            count = decisions(session_id)
        else:
            try:
                with self._db() as db:
                    row = db.execute(
                        "SELECT COUNT(*) FROM decisions WHERE session_id=?",
                        (session_id,),
                    ).fetchone()
                count = row[0] if row else 0
            except sqlite3.Error:
                count = 0
        return {"session_id": session_id, "watch_items": len(items),
                "decisions": count,
                "covered": bool(items) and count > 0}
