from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.scan import Decision, ReasonCode
from bybit_ai_exec.strategy.vwap_bounce import (
    VolumeBar,
    build_setup,
    find_bounce,
    is_engulfing,
    scan,
    session_vwap,
)

UTC = timezone.utc
DAY = datetime(2026, 11, 30, 0, 0, tzinfo=UTC)


def vbar(minute, o, h, l, c, v=100):
    return VolumeBar(DAY + timedelta(minutes=minute), Decimal(str(o)),
                     Decimal(str(h)), Decimal(str(l)), Decimal(str(c)),
                     Decimal(str(v)))


def test_session_vwap_weights_by_volume():
    bars = [vbar(0, 100, 100, 100, 100, 1),
            vbar(15, 200, 200, 200, 200, 3)]
    # (100*1 + 200*3) / 4 = 175
    assert session_vwap(bars) == Decimal("175")


def test_session_vwap_is_none_without_volume():
    bars = [vbar(0, 100, 100, 100, 100, 0)]
    assert session_vwap(bars) is None


def test_session_vwap_is_none_without_bars():
    assert session_vwap([]) is None


def test_session_vwap_respects_the_day_anchor():
    bars = [vbar(0, 100, 100, 100, 100, 1),
            vbar(15, 200, 200, 200, 200, 1)]
    later = DAY + timedelta(hours=1)
    assert session_vwap(bars, day_start=later) is None


def test_volume_bar_rejects_negative_volume():
    with pytest.raises(Exception):
        vbar(0, 100, 100, 100, 100, -1)


def test_volume_bar_rejects_an_inverted_range():
    with pytest.raises(Exception):
        vbar(0, 100, 99, 101, 100)


def test_is_engulfing_detects_a_bullish_engulfing():
    prev = vbar(0, 100, 101, 99, 100.5)
    cur = vbar(15, 99.9, 101.0, 99.8, 100.9)
    assert is_engulfing(prev, cur) == "Buy"


def test_is_engulfing_detects_a_bearish_engulfing():
    prev = vbar(0, 100, 101, 99, 100.5)
    cur = vbar(15, 100.8, 100.9, 98.5, 98.8)
    assert is_engulfing(prev, cur) == "Sell"


def test_is_engulfing_rejects_a_small_body():
    prev = vbar(0, 100, 101, 99, 100.5)
    cur = vbar(15, 100.4, 100.6, 100.3, 100.5)
    assert is_engulfing(prev, cur) is None


def test_find_bounce_requires_the_close_to_leave_vwap():
    prev = vbar(0, 100, 101, 99, 100.5)
    cur = vbar(15, 100.2, 102, 100.1, 101.8)
    # VWAP above the close means the bar did not leave VWAP upward.
    assert find_bounce([prev, cur], Decimal("102"), Decimal("1")) is None


def test_find_bounce_accepts_a_clean_bullish_rejection():
    prev = vbar(0, 100, 101, 99, 100.5)
    cur = vbar(15, 99.9, 101.0, 99.8, 100.9)
    found = find_bounce([prev, cur], Decimal("100.5"), Decimal("1"))
    assert found is not None
    assert found[0] == "Buy"


def test_find_bounce_rejects_a_bar_far_from_vwap():
    prev = vbar(0, 100, 101, 99, 100.5)
    cur = vbar(15, 99.9, 101.0, 99.8, 100.9)
    # 1.8 away from VWAP with ATR 1 and a 0.5 cap is not a bounce.
    assert find_bounce([prev, cur], Decimal("100"), Decimal("1")) is None


def test_find_bounce_needs_two_bars():
    prev = vbar(0, 100, 101, 99, 100.5)
    cur = vbar(15, 99.9, 101.0, 99.8, 100.9)
    assert find_bounce([prev, cur], Decimal("100.5"), Decimal("1")) is not None
    assert find_bounce([cur], Decimal("100.5"), Decimal("1")) is None


def test_build_setup_places_the_stop_beyond_the_engulfing_low():
    cur = vbar(15, 99.9, 101.0, 99.8, 100.9)
    setup, why = build_setup([cur], cur, "Buy", Decimal("1"))
    assert why == "ok"
    assert setup.stop == Decimal("99.8")
    assert setup.entry == Decimal("100.9")


def test_build_setup_rejects_a_stop_wider_than_the_atr_cap():
    cur = vbar(15, 100.2, 102, 95.0, 101.8)
    setup, why = build_setup([cur], cur, "Buy", Decimal("1"))
    assert setup is None
    assert "stop_too_wide" in why


def test_scan_blocks_without_volume():
    bars = [vbar(0, 100, 100, 100, 100, 0)] * 3
    result = scan(bars)
    assert result.decision is Decision.BLOCKED
    assert result.reason_code is ReasonCode.DATA_STALE


def test_scan_blocks_with_too_few_bars():
    result = scan([vbar(0, 100, 100, 100, 100)])
    assert result.decision is Decision.BLOCKED


def test_scan_returns_no_setup_without_an_engulfing():
    bars = [vbar(0, 100, 100.2, 99.8, 100.1),
            vbar(15, 100.1, 100.3, 99.9, 100.2),
            vbar(30, 100.2, 100.4, 100.0, 100.3)]
    result = scan(bars, atr_value=Decimal("1"))
    assert result.decision is Decision.NO_SETUP
