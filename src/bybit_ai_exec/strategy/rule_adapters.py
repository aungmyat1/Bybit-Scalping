"""Rule adapters for the generic harness.

Each function has the signature `rule(bars) -> Setup | None`, where `bars` is
the closed-bar history up to and including the trigger bar. The harness owns
walk-forward, collision handling and scoring, so a new rule family costs one
function here rather than one script.

These adapters wrap the strategy modules; they do not reimplement them.
"""
from __future__ import annotations

from decimal import Decimal

from .ema_pullback import scan as ema_scan
from .failed_daily_level import scan as daily_scan
from .hourly_box_sweep import scan as box_scan
from .opening_range_fade import atr as orf_atr
from .opening_range_fade import scan as orf_scan
from .rule_harness_types import Setup
from .vwap_bounce import scan as vwap_scan


def opening_range_fade(bars, session_start=0, range_bars=None):
    """Opening Range Fade, one-bar range, 2R target.

    Only the session's own bars are passed to the strategy: the opening range
    must anchor on the session's first bar, never on a warmup bar. The ATR is
    computed over the full context, because a live runner has the warmup and
    would not compute a session-only ATR.

    A setup is returned only when the sweep bar is the most recent bar. The
    strategy scans a window, so it can keep reporting a sweep that closed
    several bars ago; acting on that would enter at a stale price.
    """
    session = bars[session_start:]
    kwargs = {"atr_value": orf_atr(bars)}
    if range_bars is not None:
        kwargs["range_bars"] = range_bars
    result = orf_scan(session, **kwargs)
    if result.setup is None:
        return None
    s = result.setup
    trigger = (range_bars if range_bars is not None else 1) + s.bars_to_reversal
    if len(session) != trigger:
        return None
    return Setup(s.side, s.entry, s.stop, s.target)


def ema_pullback(bars, session_start=0, range_bars=None):
    """EMA Trend Pullback, 1.5R target.

    Indicators need the warmup, so the full context is passed; the strategy
    reads only the last bar as the trigger.
    """
    result = ema_scan(bars)
    if result.setup is None:
        return None
    s = result.setup
    return Setup(s.side, s.entry, s.stop, s.target)


def hourly_box_sweep(bars, session_start=0, range_bars=None):
    """Hourly Box Sweep & Reclaim, 1R target.

    The box is a rolling previous-hour high/low, so it needs no session anchor
    and the warmup is simply part of the history. `range_bars` is unused.
    """
    result = box_scan(bars, atr_value=orf_atr(bars))
    if result.setup is None:
        return None
    s = result.setup
    return Setup(s.side, s.entry, s.stop, s.target)


# The box is a rolling hour, so the opening-range length does not apply. The
# sweep grid must not count the same cell three times.
hourly_box_sweep.SWEEP_RANGES = (None,)


def failed_daily_level(bars, session_start=0, range_bars=None):
    """Failed New High/Low of the Day, 1.5R target.

    The day boundary is a rolling UTC day, so no session anchor is needed.
    """
    result = daily_scan(bars, atr_value=orf_atr(bars))
    if result.setup is None:
        return None
    s = result.setup
    return Setup(s.side, s.entry, s.stop, s.target)


failed_daily_level.SWEEP_RANGES = (None,)


def vwap_bounce(bars, session_start=0, range_bars=None):
    """VWAP Bounce with Engulfing Candle, 1.5R target.

    Needs tick volume, which the stored bars carry. The harness passes plain
    `Bar` objects, so the volume is attached here from the bar's own `ticks`
    attribute when present.
    """
    from .vwap_bounce import VolumeBar

    converted = []
    for bar in bars:
        volume = getattr(bar, "volume", None)
        if volume is None:
            volume = getattr(bar, "ticks", None)
        if volume is None:
            return None
        converted.append(VolumeBar(bar.open_utc, bar.open, bar.high, bar.low,
                                   bar.close, Decimal(str(volume))))
    result = vwap_scan(converted, atr_value=orf_atr(bars))
    if result.setup is None:
        return None
    s = result.setup
    return Setup(s.side, s.entry, s.stop, s.target)


vwap_bounce.SWEEP_RANGES = (None,)
