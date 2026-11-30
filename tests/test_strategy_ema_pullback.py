"""EMA Trend Pullback strategy tests."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.scan import Decision, ReasonCode
from bybit_ai_exec.strategy.ema_pullback import (
    StrategyError,
    atr,
    ema,
    rsi,
    scan,
)
from bybit_ai_exec.strategy.opening_range_fade import Bar

UTC = timezone.utc
T0 = datetime(2026, 11, 30, 8, 0, tzinfo=UTC)


def bar(i, o, h, l, c):
    return Bar(T0 + timedelta(minutes=15 * i), Decimal(str(o)),
               Decimal(str(h)), Decimal(str(l)), Decimal(str(c)))


def test_ema_returns_empty_below_period():
    assert ema([Decimal("1"), Decimal("2")], 5) == []


def test_ema_of_a_constant_series_is_that_constant():
    series = ema([Decimal("10")] * 30, 9)
    assert series[-1] == Decimal("10")


def test_ema_rises_on_a_rising_series():
    series = ema([Decimal(i) for i in range(1, 40)], 9)
    assert series[-1] > series[0]


def test_ema_rejects_non_positive_period():
    with pytest.raises(StrategyError):
        ema([Decimal("1")], 0)


def test_rsi_returns_empty_below_period():
    assert rsi([Decimal("1")] * 5, 14) == []


def test_rsi_is_high_on_a_monotonic_rise():
    series = rsi([Decimal(i) for i in range(1, 40)], 14)
    assert series[-1] > Decimal("90")


def test_rsi_is_low_on_a_monotonic_fall():
    series = rsi([Decimal(100 - i) for i in range(1, 40)], 14)
    assert series[-1] < Decimal("10")


def test_atr_returns_none_with_too_few_bars():
    assert atr([bar(i, 100, 101, 99, 100) for i in range(5)], 14) is None


def _zigzag(start, step, count=60, amplitude=2.0, frequency=0.22, phase=3.0):
    """A mildly trending series with slow oscillation, so RSI sits mid-range.

    A monotonic series drives RSI to 0 or 100, which correctly trips the
    exhaustion gate — so the fixture must contain real two-way movement, and
    the trend must be mild relative to the oscillation or RSI still saturates.
    `phase` places the last bar on the downswing, where a pullback belongs.
    """
    import math
    bars = []
    for i in range(count):
        mid = start + step * i + amplitude * math.sin(i * frequency + phase)
        bars.append(bar(i, mid - 0.1, mid + 0.25, mid - 0.25, mid))
    return bars


def _pullback_bar(index, zone_low, zone_high, side):
    """Build a rejection bar that spans the 9/21 zone and closes with the trend.

    The bar must span the zone, not merely approach it: the strategy recomputes
    the EMAs including this bar, so the zone shifts slightly.
    """
    low = Decimal(str(zone_low))
    high = Decimal(str(zone_high))
    if side == "Buy":
        open_ = low - Decimal("0.10")
        close = high + Decimal("0.15")
        return bar(index, open_, close + Decimal("0.05"),
                   low - Decimal("0.10"), close)
    open_ = high + Decimal("0.10")
    close = low - Decimal("0.15")
    return bar(index, open_, high + Decimal("0.10"),
               close - Decimal("0.05"), close)


def _trending_bars(count=60):
    """An oscillating uptrend, then a pullback bar that spans the 9/21 zone."""
    bars = _zigzag(100.0, 0.05, count)
    closes = [b.close for b in bars]
    zone_low = min(ema(closes, 9)[-1], ema(closes, 21)[-1])
    zone_high = max(ema(closes, 9)[-1], ema(closes, 21)[-1])
    bars.append(_pullback_bar(count, zone_low, zone_high, "Buy"))
    return bars

def test_scan_blocks_on_insufficient_data():
    result = scan([bar(i, 100, 101, 99, 100) for i in range(5)])
    assert result.decision is Decision.BLOCKED
    assert result.reason_code is ReasonCode.DATA_STALE


def test_scan_returns_no_setup_without_a_pullback():
    bars = [bar(i, 100 + i * 0.5, 100.6 + i * 0.5, 99.9 + i * 0.5,
                100.5 + i * 0.5) for i in range(60)]
    result = scan(bars)
    assert result.decision is Decision.NO_SETUP


def test_scan_finds_a_bullish_pullback():
    result = scan(_trending_bars())
    assert result.decision is Decision.TICKET, result.detail
    assert result.setup is not None
    assert result.setup.side == "Buy"
    assert result.setup.stop < result.setup.entry < result.setup.target


def test_scan_rejects_a_bearish_rejection_in_an_uptrend():
    bars = _trending_bars()
    last = bars[-1]
    # Same pullback, but the bar closes below its open: no bullish rejection.
    bars[-1] = bar(len(bars) - 1, last.high, last.high, last.low,
                   last.low + Decimal("0.05"))
    result = scan(bars)
    assert result.decision is Decision.NO_SETUP


def test_scan_reports_neutral_bias_in_a_flat_market():
    bars = [bar(i, 100, 100.2, 99.8, 100) for i in range(60)]
    result = scan(bars)
    assert result.decision is Decision.NO_SETUP
    assert result.reason_code is ReasonCode.BIAS_NEUTRAL


def test_scan_finds_a_bearish_pullback():
    bars = _zigzag(200.0, -0.05, 60, phase=0.0)
    closes = [b.close for b in bars]
    zone_low = min(ema(closes, 9)[-1], ema(closes, 21)[-1])
    zone_high = max(ema(closes, 9)[-1], ema(closes, 21)[-1])
    bars.append(_pullback_bar(60, zone_low, zone_high, "Sell"))
    # The stop must clear the cost gate, so the ATR buffer is widened here.
    # A 0.31% stop is blocked because the round-trip cost would be 0.26R.
    result = scan(bars, stop_buffer_atr=Decimal("3"),
                  max_stop_atr=Decimal("5"))
    assert result.decision is Decision.TICKET, result.detail
    assert result.setup.side == "Sell"
    assert result.setup.target < result.setup.entry < result.setup.stop
