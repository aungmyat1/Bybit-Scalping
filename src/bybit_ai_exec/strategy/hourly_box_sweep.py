"""Hourly Box Sweep & Reclaim — previous-hour high/low liquidity fade.

Rule source: "My Incredibly Easy Scalping Strategy To Grow Small Accounts FAST",
System 1. Recorded in docs/archive/PLAYBOOK.md §10.

Why this family is worth testing when the opening-range fade was not: the box
is a *rolling* previous-hour high/low, so it needs no session anchor. Crypto
trades 24/7 and has no opening range, which is the structural reason the
opening-range rule could never be applied to Bybit without inventing a session.

The thesis is the same as the opening-range fade — a sweep of an obvious level
that closes back inside trapped the breakout traders — but the level is
recomputed every hour instead of once a day.

Pure functions only. Bars are passed in; no clock, no network, no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from ..scan import Decision, ReasonCode
from .opening_range_fade import Bar, ScanResult, Setup, StrategyError, atr
from .opening_range_fade import finalise

# Defaults from the source plan. Every one is a parameter, none is magic.
BAR_MINUTES = 15              # the data this project holds is M15
MIN_PENETRATION_ATR = Decimal("0.10")   # a poke, not a real sweep
MIN_RECLAIM_ATR = Decimal("0.05")       # must close meaningfully back inside
MIN_RR = Decimal("1")         # the plan takes 50% at 1R
MAX_STOP_ATR = Decimal("2.0")  # a stop wider than this is not a scalp


@dataclass(frozen=True)
class Box:
    """The previous completed hour's high and low."""

    high: Decimal
    low: Decimal
    start_utc: datetime
    end_utc: datetime

    def __post_init__(self):
        if self.high < self.low:
            raise StrategyError("box high must not be below box low")

    @property
    def width(self):
        return self.high - self.low


def previous_hour_box(bars, bar_minutes=BAR_MINUTES):
    """High/low of the last completed hour before the final bar.

    The box must be complete: a partial hour would move as bars arrive, so the
    level a decision was made against would not be the level recorded.
    """
    bars = list(bars)
    if not bars:
        return None
    last = bars[-1].open_utc
    hour_start = last.replace(minute=0, second=0, microsecond=0)
    prev_start = hour_start - timedelta(hours=1)
    window = [b for b in bars if prev_start <= b.open_utc < hour_start]
    if not window:
        return None
    return Box(
        high=max(b.high for b in window),
        low=min(b.low for b in window),
        start_utc=prev_start,
        end_utc=hour_start,
    )


def previous_box(bars, box_bars):
    """High/low of the last `box_bars` completed bars before the final bar.

    The hour-anchored box above only works on intraday bars. A bar-count box
    works on any interval, which is what a walk-forward over H4 data needs.
    """
    bars = list(bars)
    if box_bars < 1 or len(bars) < box_bars + 1:
        return None
    window = bars[-(box_bars + 1):-1]
    return Box(
        high=max(b.high for b in window),
        low=min(b.low for b in window),
        start_utc=window[0].open_utc,
        end_utc=window[-1].open_utc,
    )


def find_reclaim(bars, box, atr_value,
                 min_penetration=MIN_PENETRATION_ATR,
                 min_reclaim=MIN_RECLAIM_ATR):
    """Step 2-3: the last bar sweeps a box edge and closes back inside.

    Returns (side, sweep_extreme) or None. Both a minimum penetration and a
    minimum reclaim are required: the plan explicitly rejects "messy,
    overlapping chop or weak sweeps where price barely pokes out and creeps
    back in".
    """
    if atr_value is None or atr_value <= 0:
        return None
    bar = bars[-1]
    penetration_floor = atr_value * min_penetration
    reclaim_floor = atr_value * min_reclaim

    if bar.low < box.low and bar.close > box.low:
        if (box.low - bar.low) >= penetration_floor and \
                (bar.close - box.low) >= reclaim_floor:
            return "Buy", bar.low
    if bar.high > box.high and bar.close < box.high:
        if (bar.high - box.high) >= penetration_floor and \
                (box.high - bar.close) >= reclaim_floor:
            return "Sell", bar.high
    return None


def build_setup(bars, box, reclaim, atr_value, min_rr=MIN_RR,
                max_stop_atr=MAX_STOP_ATR):
    """Step 4-5: stop beyond the sweep wick, target 1R, reject a wide stop."""
    side, extreme = reclaim
    entry = bars[-1].close
    if side == "Buy":
        stop = extreme
        risk = entry - stop
        if risk <= 0:
            return None, "stop_not_below_entry"
        target = entry + risk * min_rr
    else:
        stop = extreme
        risk = stop - entry
        if risk <= 0:
            return None, "stop_not_above_entry"
        target = entry - risk * min_rr
    if atr_value is not None and atr_value > 0 and risk > atr_value * max_stop_atr:
        return None, f"stop_too_wide ({risk / atr_value:.2f} ATR)"
    setup = Setup(side=side, entry=entry, stop=stop, target=target,
                  sweep_extreme=extreme, range_high=box.high,
                  range_low=box.low, bars_to_reversal=1)
    if setup.rr < min_rr:
        return None, f"rr_below_min ({setup.rr:.2f} < {min_rr})"
    return setup, "ok"


def has_space(setup, box):
    """Step 5: there must be room to reach 1R before the opposite box edge.

    The plan says to verify space to 1R before entering. The opposite edge is
    the first place price is likely to stall, so it is the honest measure of
    available room.
    """
    if setup.side == "Buy":
        return (box.high - setup.entry) >= setup.stop_distance
    return (setup.entry - box.low) >= setup.stop_distance


def scan(bars, *, bid=None, ask=None, win_prob=None, atr_period=14,
         bar_minutes=BAR_MINUTES, min_rr=MIN_RR,
         min_penetration=MIN_PENETRATION_ATR,
         min_reclaim=MIN_RECLAIM_ATR, atr_value=None):
    """Run the full rule set over the bars closed so far.

    Returns a ScanResult carrying the same Decision/ReasonCode vocabulary the
    scan layer records, so a strategy verdict is journaled without translation.
    """
    bars = list(bars)
    if len(bars) < 2:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "not enough closed bars")

    box = previous_hour_box(bars, bar_minutes)
    if box is None:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "no completed previous hour")

    if atr_value is None:
        atr_value = atr(bars, atr_period)
    if atr_value is None:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "insufficient_data")

    reclaim = find_reclaim(bars, box, atr_value, min_penetration, min_reclaim)
    if reclaim is None:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          "no sweep and reclaim of the hourly box")

    setup, why = build_setup(bars, box, reclaim, atr_value, min_rr)
    if setup is None:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP, why)

    if not has_space(setup, box):
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          "no room to 1R before the opposite box edge")

    return finalise(setup, bid=bid, ask=ask, win_prob=win_prob)
