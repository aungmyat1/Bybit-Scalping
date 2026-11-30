"""Alert surface: deliver a setup to the owner. An alert is not a ticket.

An alert carries what the owner needs to decide — time, pair, direction, entry,
stop, target, expiry — and nothing that could place an order. It has no order
authority and no reference to the transport.

Delivery is a pluggable sink. The console sink is the default; a Telegram sink
follows the fire-and-forget pattern from aungmyat1/simple-smc-ag-trading-bot
smc_bot/alerts.py, rewritten on urllib so no dependency is added.
"""
from __future__ import annotations

import json
import os
import sqlite3
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Protocol

DEFAULT_TTL_MINUTES = 30


class AlertError(ValueError):
    pass


def _utc(value, field_name):
    if not isinstance(value, datetime):
        raise AlertError(f"{field_name}: must be a datetime")
    if value.tzinfo is None:
        raise AlertError(f"{field_name}: must be timezone-aware")
    return value.astimezone(timezone.utc)


def _d(value, field):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise AlertError(f"{field}: invalid numeric value") from None
    if not parsed.is_finite():
        raise AlertError(f"{field}: must be finite")
    return parsed


@dataclass(frozen=True)
class Alert:
    """One setup offered to the owner. Expires; never becomes an order."""

    session_id: str
    symbol: str
    category: str
    card: str
    side: str
    entry: Decimal
    stop: Decimal
    target: Decimal
    alerted_utc: datetime
    expires_utc: datetime
    reason: str = ""

    def __post_init__(self):
        if not self.session_id or not self.symbol or not self.card:
            raise AlertError("session_id, symbol and card are required")
        if self.category not in ("linear", "inverse", "spot"):
            raise AlertError(f"unsupported category: {self.category}")
        if self.side not in ("Buy", "Sell"):
            raise AlertError("side must be Buy or Sell")
        for name in ("entry", "stop", "target"):
            object.__setattr__(self, name, _d(getattr(self, name), name))
        if self.entry <= 0 or self.stop <= 0 or self.target <= 0:
            raise AlertError("entry, stop and target must be positive")
        if self.side == "Buy":
            if not (self.stop < self.entry < self.target):
                raise AlertError("a Buy needs stop < entry < target")
        else:
            if not (self.target < self.entry < self.stop):
                raise AlertError("a Sell needs target < entry < stop")
        object.__setattr__(self, "alerted_utc", _utc(self.alerted_utc, "alerted_utc"))
        expires = _utc(self.expires_utc, "expires_utc")
        if expires <= self.alerted_utc:
            raise AlertError("expires_utc must be after alerted_utc")
        object.__setattr__(self, "expires_utc", expires)

    @property
    def stop_distance(self):
        return abs(self.entry - self.stop)

    @property
    def rr(self):
        dist = self.stop_distance
        return abs(self.target - self.entry) / dist if dist else Decimal("0")

    def is_live(self, now):
        return _utc(now, "now") < self.expires_utc

    def render(self):
        """Plain-text body. Deliberately contains no order instructions."""
        return (
            f"[ALERT] {self.symbol} {self.category} {self.side} ({self.card})\n"
            f"Entry: {self.entry}\n"
            f"Stop:  {self.stop}  (distance {self.stop_distance})\n"
            f"Target:{self.target}  (RR {self.rr:.2f})\n"
            f"Alerted: {self.alerted_utc.isoformat()}\n"
            f"Expires: {self.expires_utc.isoformat()}\n"
            f"Session: {self.session_id}\n"
            f"Reason: {self.reason or 'n/a'}\n"
            "This is an alert, not an order. Owner confirmation is required."
        )


def make_alert(session_id, symbol, category, card, side, entry, stop, target,
               alerted_utc, ttl_minutes=DEFAULT_TTL_MINUTES, reason=""):
    if ttl_minutes <= 0:
        raise AlertError("ttl_minutes must be positive")
    return Alert(
        session_id=session_id, symbol=symbol, category=category, card=card,
        side=side, entry=entry, stop=stop, target=target,
        alerted_utc=alerted_utc,
        expires_utc=_utc(alerted_utc, "alerted_utc") + timedelta(minutes=ttl_minutes),
        reason=reason,
    )


class Sink(Protocol):
    def send(self, alert: Alert) -> bool: ...


class ConsoleSink:
    """Writes the rendered alert to a stream. Always succeeds."""

    def __init__(self, stream=None):
        self.stream = stream

    def send(self, alert):
        text = alert.render()
        if self.stream is None:
            print(text)
        else:
            self.stream.write(text + "\n")
        return True


class TelegramSink:
    """Fire-and-forget Telegram delivery.

    Failures are logged and never raised: an alert must not crash the scan.
    Silently drops when the environment is not configured.
    """

    def __init__(self, token=None, chat_id=None, timeout=5, opener=None):
        self.token = token or os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID", "")
        self.timeout = timeout
        self.opener = opener or urllib.request.urlopen

    @property
    def configured(self):
        return bool(self.token and self.chat_id)

    def send(self, alert):
        if not self.configured:
            return False
        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        body = json.dumps({"chat_id": self.chat_id, "text": alert.render()}).encode()
        request = urllib.request.Request(
            url, data=body, headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with self.opener(request, timeout=self.timeout) as response:
                return 200 <= getattr(response, "status", 200) < 300
        except (urllib.error.URLError, OSError, ValueError):
            return False


class AlertLog:
    """SQLite record of every alert, delivered or not.

    An alert that was generated but not delivered is still evidence that the
    system was watching, so the row is written before delivery is attempted.
    """

    SCHEMA = """CREATE TABLE IF NOT EXISTS alerts (
id INTEGER PRIMARY KEY,
session_id TEXT NOT NULL,
symbol TEXT NOT NULL,
category TEXT NOT NULL,
card TEXT NOT NULL,
side TEXT NOT NULL,
entry TEXT NOT NULL,
stop TEXT NOT NULL,
target TEXT NOT NULL,
alerted_utc TEXT NOT NULL,
expires_utc TEXT NOT NULL,
reason TEXT,
delivered INTEGER NOT NULL DEFAULT 0)"""

    def __init__(self, path="trades.db"):
        self.path = str(path)
        with sqlite3.connect(self.path) as db:
            db.execute(self.SCHEMA)

    def _db(self):
        return sqlite3.connect(self.path)

    def record(self, alert, delivered=False):
        with self._db() as db:
            cur = db.execute(
                "INSERT INTO alerts(session_id,symbol,category,card,side,entry,"
                "stop,target,alerted_utc,expires_utc,reason,delivered)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (alert.session_id, alert.symbol, alert.category, alert.card,
                 alert.side, str(alert.entry), str(alert.stop), str(alert.target),
                 alert.alerted_utc.isoformat(), alert.expires_utc.isoformat(),
                 alert.reason, int(bool(delivered))),
            )
            return cur.lastrowid

    def mark_delivered(self, alert_id):
        with self._db() as db:
            db.execute("UPDATE alerts SET delivered=1 WHERE id=?", (alert_id,))

    def alerts(self, session_id):
        with self._db() as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT * FROM alerts WHERE session_id=? ORDER BY id", (session_id,)
            ).fetchall()
        return [dict(r) for r in rows]


def deliver(alert, sinks, log=None):
    """Record, then attempt every sink. Returns True if any sink accepted.

    The row is written first: an undelivered alert is still proof the system
    was watching, and losing that evidence would be worse than a missed push.
    """
    alert_id = log.record(alert) if log is not None else None
    delivered = False
    for sink in sinks:
        try:
            if sink.send(alert):
                delivered = True
        except Exception:  # noqa: BLE001 — a sink must never break the scan
            continue
    if delivered and log is not None and alert_id is not None:
        log.mark_delivered(alert_id)
    return delivered
