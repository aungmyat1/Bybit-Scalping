"""Rule adapters for the generic harness and the operational runner.

Each function has the signature `rule(bars, **spec_params) -> Setup | None`,
where `bars` is the closed-bar history up to and including the trigger bar.

Two callers use these:

- the calibration harness, which passes a session slice and a `session_start`;
- the operational runner, which passes the full history and the frozen spec's
  `params` verbatim.

The second caller is why every adapter must accept the spec's parameter
vocabulary. A spec that names a parameter the adapter rejects is a wiring bug
that only shows up at run time, so the adapters take `**kwargs` and forward
what the strategy understands rather than silently dropping it.

These adapters wrap the strategy modules; they do not reimplement them.
"""
from __future__ import annotations

from datetime import time, timedelta, timezone
from decimal import Decimal

from .ema_pullback import scan as ema_scan
from .failed_daily_level import scan as daily_scan
from .hourly_box_sweep import scan as box_scan
from .opening_range_fade import atr as orf_atr
from .opening_range_fade import scan as orf_scan
from .rule_harness_types import Setup
from .vwap_bounce import scan as vwap_scan

# The session windows a spec may name, as UTC hour ranges. Kept here rather
# than imported from `windows.py` because that module classifies the *current*
# moment, while this needs the window's clock boundaries.
WINDOW_HOURS = {
    "london_open": (7, 10),
    "us_equity_open": (13, 16),
}


def session_start_for(bars, windows):
    """Index of the first bar of the most recent session window.

    The opening-range rule needs a session anchor, and 24/7 crypto has none, so
    the anchor has to come from the spec's declared windows. Returns 0 when no
    window is declared or none is found, which makes the rule fall back to the
    whole history — the caller sees that as "no setup" rather than a crash.
    """
    if not windows:
        return 0
    spans = [WINDOW_HOURS[w] for w in windows if w in WINDOW_HOURS]
    if not spans:
        return 0
    for index in range(len(bars) - 1, -1, -1):
        moment = bars[index].open_utc
        for start_hour, end_hour in spans:
            if start_hour <= moment.hour < end_hour:
                # Walk back to the first bar of this window.
                first = index
                while first > 0:
                    previous = bars[first - 1].open_utc
                    same_day = previous.date() == moment.date()
                    if same_day and start_hour <= previous.hour < end_hour:
                        first -= 1
                    else:
                        break
                return first
    return 0


def opening_range_fade(bars, session_start=None, range_bars=None,
                       max_bars=None, min_rr=None, min_range_to_atr=None,
                       max_range_to_atr=None, windows=None, **_ignored):
    """Opening Range Fade, one-bar range, 2R target.

    Only the session's own bars are passed to the strategy: the opening range
    must anchor on the session's first bar, never on a warmup bar. The ATR is
    computed over the full context, because a live runner has the warmup and
    would not compute a session-only ATR.

    A setup is returned only when the sweep bar is the most recent bar. The
    strategy scans a window, so it can keep reporting a sweep that closed
    several bars ago; acting on that would enter at a stale price.
    """
    if session_start is None:
        session_start = session_start_for(bars, windows)
    session = bars[session_start:]
    kwargs = {"atr_value": orf_atr(bars)}
    if range_bars is not None:
        kwargs["range_bars"] = range_bars
    if max_bars is not None:
        kwargs["max_bars"] = max_bars
    if min_rr is not None:
        kwargs["min_rr"] = Decimal(str(min_rr))
    if min_range_to_atr is not None:
        kwargs["min_ratio"] = Decimal(str(min_range_to_atr))
    if max_range_to_atr is not None:
        kwargs["max_ratio"] = Decimal(str(max_range_to_atr))
    result = orf_scan(session, **kwargs)
    if result.setup is None:
        return None
    s = result.setup
    trigger = (range_bars if range_bars is not None else 1) + s.bars_to_reversal
    if len(session) != trigger:
        return None
    return Setup(s.side, s.entry, s.stop, s.target)


def ema_pullback(bars, session_start=None, range_bars=None, **_ignored):
    """EMA Trend Pullback, 1.5R target.

    Indicators need the warmup, so the full context is passed; the strategy
    reads only the last bar as the trigger.
    """
    result = ema_scan(bars)
    if result.setup is None:
        return None
    s = result.setup
    return Setup(s.side, s.entry, s.stop, s.target)


def hourly_box_sweep(bars, session_start=None, range_bars=None, **_ignored):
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


def failed_daily_level(bars, session_start=None, range_bars=None, **_ignored):
    """Failed New High/Low of the Day, 1.5R target.

    The day boundary is a rolling UTC day, so no session anchor is needed.
    """
    result = daily_scan(bars, atr_value=orf_atr(bars))
    if result.setup is None:
        return None
    s = result.setup
    return Setup(s.side, s.entry, s.stop, s.target)


failed_daily_level.SWEEP_RANGES = (None,)


def vwap_bounce(bars, session_start=None, range_bars=None, **_ignored):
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
