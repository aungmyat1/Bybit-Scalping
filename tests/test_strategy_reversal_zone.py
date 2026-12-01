"""Tests for the Reversal Zone rule set.

The rule is a three-step checklist, so the tests are organised by step: a setup
must fail if any one step is missing. A checklist that fires when a step is
absent is not a checklist.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.scan import Decision, ReasonCode
from bybit_ai_exec.strategy.opening_range_fade import Bar
from bybit_ai_exec.strategy.reversal_zone import (
    build_setup,
    confirmation_candle,
    find_zones,
    scan,
    structure_shifted,
    swing_points,
)

UTC = timezone.utc
T0 = datetime(2026, 12, 1, 7, 0, tzinfo=UTC)


def bar(i, o, h, l, c):
    return Bar(T0 + timedelta(minutes=15 * i), Decimal(str(o)),
               Decimal(str(h)), Decimal(str(l)), Decimal(str(c)))


def atr_of(value):
    return Decimal(str(value))


# -- swing points ---------------------------------------------------------


def test_a_swing_high_is_a_local_maximum():
    bars = [bar(0, 10, 11, 9, 10), bar(1, 14, 15, 13, 14),
            bar(2, 12, 13, 11, 12)]
    swings = swing_points(bars, lookback=1)
    assert (1, Decimal("15"), "high") in swings


def test_a_swing_low_is_a_local_minimum():
    bars = [bar(0, 10, 11, 9, 10), bar(1, 6, 7, 5, 6),
            bar(2, 7, 8, 6, 7)]
    swings = swing_points(bars, lookback=1)
    assert (1, Decimal("5"), "low") in swings


def test_a_flat_top_is_not_a_swing():
    # Two equal highs are not a swing: the definition requires a unique extreme.
    bars = [bar(0, 10, 15, 9, 10), bar(1, 14, 15, 13, 14),
            bar(2, 12, 13, 11, 12)]
    swings = swing_points(bars, lookback=1)
    assert not any(k == "high" for _, _, k in swings)


# -- zones ----------------------------------------------------------------


def test_two_touches_at_the_same_price_form_a_zone():
    bars = [bar(0, 10, 11, 9, 10), bar(1, 6, 7, 5, 6),
            bar(2, 7, 8, 6, 7), bar(3, 6, 7, 5, 6),
            bar(4, 7, 8, 6, 7)]
    zones = find_zones(bars, atr_of(10), lookback=1)
    assert any(z[0] == "low" and z[3] >= 2 for z in zones)


def test_a_single_touch_is_not_a_zone():
    bars = [bar(0, 10, 11, 9, 10), bar(1, 6, 7, 5, 6),
            bar(2, 7, 8, 6, 7)]
    zones = find_zones(bars, atr_of(10), lookback=1)
    assert zones == []


def test_zones_need_an_atr():
    bars = [bar(i, 10, 11, 9, 10) for i in range(5)]
    assert find_zones(bars, None) == []


# -- structure shift ------------------------------------------------------


def test_a_higher_high_is_an_upward_shift():
    # Two swing highs, the later one higher: 12 then 15.
    bars = [bar(0, 10, 10, 9, 10), bar(1, 10, 12, 9, 10),
            bar(2, 10, 10, 9, 10), bar(3, 10, 10, 9, 10),
            bar(4, 10, 15, 9, 10), bar(5, 10, 10, 9, 10)]
    assert structure_shifted(bars, lookback=1) == "up"


def test_a_lower_low_is_a_downward_shift():
    # Two swing lows, the later one lower: 8 then 4.
    bars = [bar(0, 10, 11, 10, 10), bar(1, 10, 11, 8, 10),
            bar(2, 10, 11, 10, 10), bar(3, 10, 11, 10, 10),
            bar(4, 10, 11, 4, 10), bar(5, 10, 11, 10, 10)]
    assert structure_shifted(bars, lookback=1) == "down"


def test_no_shift_returns_none():
    bars = [bar(i, 10, 11, 9, 10) for i in range(6)]
    assert structure_shifted(bars, lookback=1) is None


# -- confirmation candle --------------------------------------------------


def test_a_bullish_engulfing_confirms_a_buy():
    bars = [bar(0, 10, 10.5, 9.5, 9.8), bar(1, 9.8, 11.5, 9.7, 11.4)]
    assert confirmation_candle(bars, "Buy", atr_of(1))


def test_a_bearish_engulfing_confirms_a_sell():
    bars = [bar(0, 10, 10.5, 9.5, 10.2), bar(1, 10.2, 10.3, 8.5, 8.6)]
    assert confirmation_candle(bars, "Sell", atr_of(1))


def test_a_doji_does_not_confirm():
    bars = [bar(0, 10, 10.5, 9.5, 10.0), bar(1, 10, 10.1, 9.9, 10.0)]
    assert not confirmation_candle(bars, "Buy", atr_of(1))


def test_confirmation_needs_two_bars():
    assert not confirmation_candle([bar(0, 10, 11, 9, 10)], "Buy", atr_of(1))


# -- build_setup ----------------------------------------------------------


def test_a_buy_stop_sits_below_the_zone():
    bars = [bar(0, 10, 11, 9, 10), bar(1, 10, 12, 9.5, 11.5)]
    setup, why = build_setup(bars, ("low", Decimal("9"), Decimal("9.5"), 2),
                             atr_of(2))
    assert why == "ok"
    assert setup.side == "Buy"
    assert setup.stop == Decimal("9")


def test_a_sell_stop_sits_above_the_zone():
    bars = [bar(0, 10, 11, 9, 10), bar(1, 10, 10.5, 8.5, 8.6)]
    setup, why = build_setup(bars, ("high", Decimal("10.5"), Decimal("11"), 2),
                             atr_of(2))
    assert why == "ok"
    assert setup.side == "Sell"
    assert setup.stop == Decimal("11")


def test_the_default_target_is_two_r():
    bars = [bar(0, 10, 11, 9, 10), bar(1, 10, 12, 9.5, 11.5)]
    setup, _ = build_setup(bars, ("low", Decimal("9"), Decimal("9.5"), 2),
                           atr_of(2))
    assert setup.rr == Decimal("2")


def test_a_stop_wider_than_the_atr_cap_is_rejected():
    bars = [bar(0, 10, 11, 9, 10), bar(1, 10, 40, 9.5, 39)]
    setup, why = build_setup(bars, ("low", Decimal("1"), Decimal("2"), 2),
                             atr_of(2))
    assert setup is None
    assert "stop_too_wide" in why


# -- scan -----------------------------------------------------------------


def test_scan_blocks_without_enough_bars():
    result = scan([bar(0, 10, 11, 9, 10)])
    assert result.decision is Decision.BLOCKED
    assert result.reason_code is ReasonCode.DATA_STALE


def test_scan_reports_no_setup_when_price_is_not_at_a_zone():
    bars = [bar(i, 100, 101, 99, 100) for i in range(12)]
    result = scan(bars, atr_value=atr_of(1))
    assert result.decision is Decision.NO_SETUP


def test_scan_accepts_the_spec_parameter_vocabulary():
    bars = [bar(i, 100, 101, 99, 100) for i in range(12)]
    result = scan(bars, atr_value=atr_of(1), lookback=2, min_rr=Decimal("2"),
                  min_touches=2, tolerance_atr=Decimal("0.25"),
                  range_bars=1, max_bars=10)
    assert result is not None
