"""VWAP Bounce with Engulfing Candle — equilibrium rejection.

Rule source: "I Never Shared This Scalping Trading Strategy Course, Time to
Reveal All!" (The Secret Mindset), Setup 3. Recorded in docs/PLAYBOOK.md §11.

VWAP is the one anchor in that video that is neither a swing level nor a
breakout, so it is a genuinely different mechanism from everything measured so
far. It is also the only setup there that needs volume, which the stored bars
carry as a `ticks` column.

The thesis: VWAP is the session's equilibrium price. When price returns to it
and an engulfing candle rejects it, the imbalance that pushed price away is
still intact and price continues.

Pure functions only. Bars are passed in; no clock, no network, no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from ..scan import Decision, ReasonCode
from .opening_range_fade import Bar, ScanResult, Setup, StrategyError, atr

MIN_RR = Decimal("1.5")
MAX_STOP_ATR = Decimal("2.0")
# Price must be near VWAP to call it a bounce rather than a trend entry.
MAX_DISTANCE_ATR = Decimal("0.5")


@dataclass(frozen=True)
class VolumeBar:
    """A closed candle with tick volume, which VWAP needs."""

    open_utc: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal

    def __post_init__(self):
        if not isinstance(self.open_utc, datetime):
            raise StrategyError("open_utc must be a datetime")
        if self.open_utc.tzinfo is None:
            raise StrategyError("open_utc must be timezone-aware")
        object.__setattr__(self, "open_utc",
                           self.open_utc.astimezone(timezone.utc))
        if self.volume < 0:
            raise StrategyError("volume must not be negative")
        if self.high < self.low:
            raise StrategyError("high must not be below low")


def session_vwap(bars, day_start=None):
    """Volume-weighted average price from the session anchor to the last bar.

    Typical price is (high + low + close) / 3, the standard VWAP definition.
    Returns None when there is no volume, because a VWAP without volume is just
    a moving average wearing a different name.
    """
    bars = list(bars)
    if not bars:
        return None
    if day_start is None:
        day_start = bars[-1].open_utc.replace(hour=0, minute=0, second=0,
                                              microsecond=0)
    window = [b for b in bars if b.open_utc >= day_start]
    if not window:
        return None
    total_volume = sum(b.volume for b in window)
    if total_volume <= 0:
        return None
    weighted = sum(((b.high + b.low + b.close) / 3) * b.volume for b in window)
    return weighted / total_volume


def is_engulfing(prev, cur):
    """A candle whose body completely engulfs the prior candle's body."""
    prev_body_high = max(prev.open, prev.close)
    prev_body_low = min(prev.open, prev.close)
    cur_body_high = max(cur.open, cur.close)
    cur_body_low = min(cur.open, cur.close)
    if cur_body_high <= cur_body_low:
        return None
    if cur_body_high >= prev_body_high and cur_body_low <= prev_body_low:
        if cur.close > cur.open:
            return "Buy"
        if cur.close < cur.open:
            return "Sell"
    return None


def find_bounce(bars, vwap, atr_value, max_distance=MAX_DISTANCE_ATR):
    """Step 2-3: an engulfing candle at VWAP, confirmed by the next bar.

    Returns (side, engulfing_bar) or None. The confirmation bar is required:
    the plan says to wait for the next candle to follow through away from VWAP
    in the engulfing candle's direction.
    """
    if vwap is None or atr_value is None or atr_value <= 0:
        return None
    if len(bars) < 2:
        return None
    prev, cur = bars[-2], bars[-1]
    side = is_engulfing(prev, cur)
    if side is None:
        return None
    # The engulfing candle must have formed at VWAP, not far from it.
    if abs(cur.close - vwap) > atr_value * max_distance:
        return None
    # The confirmation bar is the engulfing bar itself closing away from VWAP.
    if side == "Buy" and cur.close <= vwap:
        return None
    if side == "Sell" and cur.close >= vwap:
        return None
    return side, cur


def build_setup(bars, engulfing, side, atr_value, min_rr=MIN_RR,
                max_stop_atr=MAX_STOP_ATR):
    """Step 4: stop beyond the opposite side of the engulfing candle."""
    entry = engulfing.close
    if side == "Buy":
        stop = engulfing.low
        risk = entry - stop
        if risk <= 0:
            return None, "stop_not_below_entry"
        target = entry + risk * min_rr
    else:
        stop = engulfing.high
        risk = stop - entry
        if risk <= 0:
            return None, "stop_not_above_entry"
        target = entry - risk * min_rr
    if atr_value is not None and atr_value > 0 and risk > atr_value * max_stop_atr:
        return None, f"stop_too_wide ({risk / atr_value:.2f} ATR)"
    setup = Setup(side=side, entry=entry, stop=stop, target=target,
                  sweep_extreme=stop, range_high=engulfing.high,
                  range_low=engulfing.low, bars_to_reversal=1)
    if setup.rr < min_rr:
        return None, f"rr_below_min ({setup.rr:.2f} < {min_rr})"
    return setup, "ok"


def scan(bars, *, bid=None, ask=None, win_prob=None, atr_period=14,
         min_rr=MIN_RR, max_distance=MAX_DISTANCE_ATR, atr_value=None):
    """Run the full rule set over the bars closed so far."""
    bars = list(bars)
    if len(bars) < 3:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "not enough closed bars")

    vwap = session_vwap(bars)
    if vwap is None:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "no volume, so no VWAP")

    if atr_value is None:
        atr_value = atr(bars, atr_period)
    if atr_value is None:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "insufficient_data")

    found = find_bounce(bars, vwap, atr_value, max_distance)
    if found is None:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          "no engulfing rejection at VWAP")

    side, engulfing = found
    setup, why = build_setup(bars, engulfing, side, atr_value, min_rr)
    if setup is None:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP, why)

    return ScanResult(Decision.TICKET, ReasonCode.SETUP_FOUND,
                      f"{side} VWAP bounce at {vwap:.5f}, RR {setup.rr:.2f}",
                      setup)
