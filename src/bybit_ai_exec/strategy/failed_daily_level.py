"""Failed New High/Low of the Day — daily-level liquidity fade.

Rule source: "I Never Shared This Scalping Trading Strategy Course, Time to
Reveal All!" (The Secret Mindset), Setup 1. Recorded in docs/PLAYBOOK.md §11.

Why this one and not the other four in that video: Setups 2 and 5 are a
structure-break pullback and a Fibonacci-zone pullback, which are the same
mechanism as the EMA pullback already measured at -0.119R. Setup 4 is the fair
value gap, which Barot (2026) tested over ~40,000 gaps and found collapses to
break-even once the look-ahead in hourly-bar exit resolution is removed. Setup
1 is the only one in the video that tests a *daily* level, which is a different
anchor from the hourly box and the opening range.

The thesis: the previous day's high and low are where stop-losses and breakout
orders cluster. A spike through the level that closes back inside trapped the
breakout traders, and the fade is the trade.

Pure functions only. Bars are passed in; no clock, no network, no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from ..scan import Decision, ReasonCode
from .opening_range_fade import Bar, ScanResult, Setup, StrategyError, atr

MIN_PENETRATION_ATR = Decimal("0.10")   # a poke, not a real break
MIN_RECLAIM_ATR = Decimal("0.05")       # must close meaningfully back inside
MIN_RR = Decimal("1.5")                 # target the opposite day boundary
MAX_STOP_ATR = Decimal("2.0")


@dataclass(frozen=True)
class DayRange:
    """The previous completed day's high and low."""

    high: Decimal
    low: Decimal
    start_utc: datetime
    end_utc: datetime

    def __post_init__(self):
        if self.high < self.low:
            raise StrategyError("day high must not be below day low")


def previous_day_range(bars):
    """High/low of the last completed UTC day before the final bar.

    UTC midnight is the anchor because crypto has no exchange session and the
    daily candle on every venue resets there. A partial day would move as bars
    arrive, so the level a decision was made against would not be the level
    recorded.
    """
    bars = list(bars)
    if not bars:
        return None
    last = bars[-1].open_utc
    day_start = last.replace(hour=0, minute=0, second=0, microsecond=0)
    prev_start = day_start - timedelta(days=1)
    window = [b for b in bars if prev_start <= b.open_utc < day_start]
    if not window:
        return None
    return DayRange(
        high=max(b.high for b in window),
        low=min(b.low for b in window),
        start_utc=prev_start,
        end_utc=day_start,
    )


def find_failed_break(bars, day, atr_value,
                      min_penetration=MIN_PENETRATION_ATR,
                      min_reclaim=MIN_RECLAIM_ATR):
    """Step 3: the last bar spikes through a day boundary and closes back in.

    Returns (side, failed_extreme) or None. Both a minimum penetration and a
    minimum reclaim are required, which is the mechanical form of the plan's
    "quick spike past the level followed by a candle closing back inside".
    """
    if atr_value is None or atr_value <= 0:
        return None
    bar = bars[-1]
    penetration_floor = atr_value * min_penetration
    reclaim_floor = atr_value * min_reclaim

    if bar.low < day.low and bar.close > day.low:
        if (day.low - bar.low) >= penetration_floor and \
                (bar.close - day.low) >= reclaim_floor:
            return "Buy", bar.low
    if bar.high > day.high and bar.close < day.high:
        if (bar.high - day.high) >= penetration_floor and \
                (day.high - bar.close) >= reclaim_floor:
            return "Sell", bar.high
    return None


def is_rejection_bar(bar, side, atr_value, min_wick_frac=Decimal("0.5")):
    """Step 4: a pin bar whose wick dominates its range.

    The plan asks for "a reversal candlestick (such as a pin bar with a long
    wick)". A wick at least half the bar's range is the mechanical reading.
    """
    if atr_value is None or atr_value <= 0:
        return False
    span = bar.high - bar.low
    if span <= 0:
        return False
    if side == "Buy":
        lower_wick = min(bar.open, bar.close) - bar.low
        return lower_wick >= span * min_wick_frac
    upper_wick = bar.high - max(bar.open, bar.close)
    return upper_wick >= span * min_wick_frac


def build_setup(bars, day, failed, atr_value, min_rr=MIN_RR,
                max_stop_atr=MAX_STOP_ATR):
    """Step 5: stop beyond the failed extreme, target the opposite boundary."""
    side, extreme = failed
    entry = bars[-1].close
    if side == "Buy":
        stop = extreme
        risk = entry - stop
        if risk <= 0:
            return None, "stop_not_below_entry"
        target = day.high
    else:
        stop = extreme
        risk = stop - entry
        if risk <= 0:
            return None, "stop_not_above_entry"
        target = day.low
    if atr_value is not None and atr_value > 0 and risk > atr_value * max_stop_atr:
        return None, f"stop_too_wide ({risk / atr_value:.2f} ATR)"
    setup = Setup(side=side, entry=entry, stop=stop, target=target,
                  sweep_extreme=extreme, range_high=day.high,
                  range_low=day.low, bars_to_reversal=1)
    if setup.rr < min_rr:
        return None, f"rr_below_min ({setup.rr:.2f} < {min_rr})"
    return setup, "ok"


def scan(bars, *, bid=None, ask=None, win_prob=None, atr_period=14,
         min_rr=MIN_RR, min_penetration=MIN_PENETRATION_ATR,
         min_reclaim=MIN_RECLAIM_ATR, require_rejection=True, atr_value=None):
    """Run the full rule set over the bars closed so far."""
    bars = list(bars)
    if len(bars) < 2:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "not enough closed bars")

    day = previous_day_range(bars)
    if day is None:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "no completed previous day")

    if atr_value is None:
        atr_value = atr(bars, atr_period)
    if atr_value is None:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "insufficient_data")

    failed = find_failed_break(bars, day, atr_value, min_penetration, min_reclaim)
    if failed is None:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          "no failed break of the previous day boundary")

    if require_rejection and not is_rejection_bar(bars[-1], failed[0], atr_value):
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          "no rejection wick on the reversal bar")

    setup, why = build_setup(bars, day, failed, atr_value, min_rr)
    if setup is None:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP, why)

    return ScanResult(Decision.TICKET, ReasonCode.SETUP_FOUND,
                      f"{setup.side} failed break, day {day.low}-{day.high}, "
                      f"RR {setup.rr:.2f}", setup)
