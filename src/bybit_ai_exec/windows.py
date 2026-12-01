"""Session and volatility windows for BTC scalping.

Source: the optimised Bybit BTCUSDT scalping action plan, section 3. Recorded
in docs/archive/PLAYBOOK.md §15.

BTC trades 24/7, so a session window is an *overlay*, not an open and close.
The plan's claim is narrower and testable: liquidity is not equal across the
clock, and PostOnly orders get skipped or run over in thin windows.

Two kinds of window, and the difference matters:

- **Priority** windows are where the plan says to trade. They are advisory.
- **Stand-down** windows are where it says not to. They are a hard block,
  because the failure mode there is not a worse price, it is an order that
  never fills or fills badly.

Pure functions only. No clock, no network, no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from enum import Enum

# All times UTC. The plan states London open and the US-Europe overlap as the
# priority windows; the exact hours are the standard UTC equivalents.
LONDON_OPEN = (time(7, 0), time(10, 0))
US_EQUITY_OPEN = (time(13, 30), time(16, 30))
# The plan's stand-down: thin weekend, low-volume Asian mid-day, and the
# 15 minutes either side of a major US macro release.
ASIAN_MIDDAY = (time(3, 0), time(6, 0))
MACRO_BLACKOUT_MINUTES = 15


class WindowError(ValueError):
    pass


class WindowKind(str, Enum):
    """What a given moment is, for trading purposes."""

    PRIORITY = "priority"
    NORMAL = "normal"
    STAND_DOWN = "stand_down"
    MACRO_BLACKOUT = "macro_blackout"


@dataclass(frozen=True)
class WindowVerdict:
    """Whether trading is allowed now, and why."""

    kind: WindowKind
    allowed: bool
    reason: str


def _utc(value, field_name):
    if not isinstance(value, datetime):
        raise WindowError(f"{field_name} must be a datetime")
    if value.tzinfo is None:
        raise WindowError(f"{field_name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _in_window(moment, start, end):
    """Half-open [start, end) comparison on the time of day."""
    return start <= moment < end


def is_weekend(moment):
    """Saturday or Sunday in UTC.

    The plan says to avoid thin weekend sessions. Crypto does not close, so
    this is a liquidity judgement, not a market-closed check.
    """
    return _utc(moment, "moment").weekday() >= 5


def in_macro_blackout(moment, releases=(), minutes=MACRO_BLACKOUT_MINUTES):
    """True when `moment` is within `minutes` of any scheduled release.

    `releases` must be timezone-aware datetimes. A release with no timezone is
    rejected rather than assumed, because assuming UTC would silently shift the
    blackout by the local offset.
    """
    if minutes < 0:
        raise WindowError("minutes must be non-negative")
    now = _utc(moment, "moment")
    span = timedelta(minutes=minutes)
    for release in releases:
        when = _utc(release, "release")
        if abs(now - when) <= span:
            return True
    return False


def classify(moment, *, releases=(), weekend_stand_down=True,
             macro_minutes=MACRO_BLACKOUT_MINUTES):
    """Classify a moment into a window kind and decide whether to trade.

    Order of checks is by severity: a macro blackout outranks a weekend, which
    outranks the priority windows. The first match is reported, so the record
    names the binding constraint.
    """
    now = _utc(moment, "moment")

    if in_macro_blackout(now, releases, macro_minutes):
        return WindowVerdict(
            WindowKind.MACRO_BLACKOUT, False,
            f"within {macro_minutes} minutes of a scheduled macro release: "
            f"spreads widen and PostOnly orders get skipped")

    if weekend_stand_down and is_weekend(now):
        return WindowVerdict(
            WindowKind.STAND_DOWN, False,
            "weekend session: thin book, so a PostOnly order may not fill and "
            "a stop may slip")

    clock = now.time()
    if _in_window(clock, *ASIAN_MIDDAY):
        return WindowVerdict(
            WindowKind.STAND_DOWN, False,
            "Asian mid-day: low-volume chop")

    if _in_window(clock, *LONDON_OPEN):
        return WindowVerdict(WindowKind.PRIORITY, True,
                             "London open: deepest book of the European day")
    if _in_window(clock, *US_EQUITY_OPEN):
        return WindowVerdict(WindowKind.PRIORITY, True,
                             "US equity open: US-Europe overlap")

    return WindowVerdict(WindowKind.NORMAL, True,
                         "outside the priority windows but not stood down")


def next_priority_window(moment, *, releases=(), max_days=7):
    """The next moment a priority window opens, or None within `max_days`.

    Used to answer "when should I come back" rather than only "can I trade now".
    """
    now = _utc(moment, "moment")
    if max_days < 0:
        raise WindowError("max_days must be non-negative")
    step = timedelta(minutes=15)
    cursor = now
    limit = now + timedelta(days=max_days)
    while cursor <= limit:
        verdict = classify(cursor, releases=releases)
        if verdict.kind is WindowKind.PRIORITY:
            return cursor
        cursor += step
    return None
