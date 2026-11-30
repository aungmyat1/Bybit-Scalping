from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.scan import Decision, ReasonCode
from bybit_ai_exec.strategy.hourly_box_sweep import (
    Bar,
    Box,
    build_setup,
    find_reclaim,
    has_space,
    previous_hour_box,
    scan,
)

UTC = timezone.utc
BASE = datetime(2026, 11, 30, 10, 0, tzinfo=UTC)


def bar(minute, o, h, l, c):
    return Bar(BASE + timedelta(minutes=minute), Decimal(str(o)),
               Decimal(str(h)), Decimal(str(l)), Decimal(str(c)))


def hour_of_bars(start_minute, prices):
    """Four M15 bars forming one hour, from (o, h, l, c) tuples."""
    return [bar(start_minute + i * 15, *p) for i, p in enumerate(prices)]


def test_previous_hour_box_uses_only_the_completed_hour():
    bars = hour_of_bars(0, [(100, 105, 99, 101)] * 4)
    bars += hour_of_bars(60, [(101, 103, 100, 102)] * 4)
    box = previous_hour_box(bars)
    assert box.high == Decimal("105")
    assert box.low == Decimal("99")
    assert box.start_utc == BASE
    assert box.end_utc == BASE + timedelta(hours=1)


def test_previous_hour_box_is_none_without_a_completed_hour():
    bars = hour_of_bars(0, [(100, 105, 99, 101)] * 4)
    assert previous_hour_box(bars) is None


def test_previous_hour_box_rejects_an_inverted_box():
    with pytest.raises(Exception):
        Box(high=Decimal("99"), low=Decimal("105"),
            start_utc=BASE, end_utc=BASE + timedelta(hours=1))


def test_find_reclaim_buy_after_sweeping_the_low():
    box = Box(Decimal("105"), Decimal("99"), BASE, BASE + timedelta(hours=1))
    bars = [bar(60, 100, 101, 98.5, 99.5)]
    side, extreme = find_reclaim(bars, box, Decimal("1"))
    assert side == "Buy"
    assert extreme == Decimal("98.5")


def test_find_reclaim_sell_after_sweeping_the_high():
    box = Box(Decimal("105"), Decimal("99"), BASE, BASE + timedelta(hours=1))
    bars = [bar(60, 104, 105.5, 103, 104.5)]
    side, extreme = find_reclaim(bars, box, Decimal("1"))
    assert side == "Sell"
    assert extreme == Decimal("105.5")


def test_find_reclaim_rejects_a_weak_poke():
    # Penetration below 10% of ATR is the "barely pokes out" case the plan
    # says to skip.
    box = Box(Decimal("105"), Decimal("99"), BASE, BASE + timedelta(hours=1))
    bars = [bar(60, 100, 101, 98.99, 99.5)]
    assert find_reclaim(bars, box, Decimal("1")) is None


def test_find_reclaim_rejects_a_weak_reclaim():
    # Deep sweep but the close barely gets back inside.
    box = Box(Decimal("105"), Decimal("99"), BASE, BASE + timedelta(hours=1))
    bars = [bar(60, 100, 101, 98.0, 99.01)]
    assert find_reclaim(bars, box, Decimal("1")) is None


def test_find_reclaim_ignores_a_break_that_holds_outside():
    box = Box(Decimal("105"), Decimal("99"), BASE, BASE + timedelta(hours=1))
    bars = [bar(60, 100, 101, 98.0, 98.5)]
    assert find_reclaim(bars, box, Decimal("1")) is None


def test_find_reclaim_needs_a_positive_atr():
    box = Box(Decimal("105"), Decimal("99"), BASE, BASE + timedelta(hours=1))
    bars = [bar(60, 100, 101, 98.0, 99.5)]
    assert find_reclaim(bars, box, None) is None
    assert find_reclaim(bars, box, Decimal("0")) is None


def test_build_setup_places_the_stop_beyond_the_sweep_wick():
    box = Box(Decimal("105"), Decimal("99"), BASE, BASE + timedelta(hours=1))
    bars = [bar(60, 100, 101, 98.5, 99.5)]
    setup, why = build_setup(bars, box, ("Buy", Decimal("98.5")), Decimal("1"))
    assert why == "ok"
    assert setup.stop == Decimal("98.5")
    assert setup.entry == Decimal("99.5")
    assert setup.target == Decimal("100.5")


def test_build_setup_rejects_a_stop_wider_than_the_atr_cap():
    box = Box(Decimal("105"), Decimal("99"), BASE, BASE + timedelta(hours=1))
    bars = [bar(60, 100, 101, 90.0, 99.5)]
    setup, why = build_setup(bars, box, ("Buy", Decimal("90.0")), Decimal("1"))
    assert setup is None
    assert "stop_too_wide" in why


def test_has_space_requires_room_to_1r():
    box = Box(Decimal("105"), Decimal("99"), BASE, BASE + timedelta(hours=1))
    bars = [bar(60, 100, 101, 98.5, 99.5)]
    setup, _ = build_setup(bars, box, ("Buy", Decimal("98.5")), Decimal("1"))
    # Entry 99.5, risk 1.0, box high 105 -> 5.5 of room, plenty.
    assert has_space(setup, box)


def test_has_space_rejects_a_setup_with_no_room():
    box = Box(Decimal("100.2"), Decimal("99"), BASE, BASE + timedelta(hours=1))
    bars = [bar(60, 100, 100.1, 98.5, 99.5)]
    setup, _ = build_setup(bars, box, ("Buy", Decimal("98.5")), Decimal("1"))
    # Entry 99.5, risk 1.0, box high 100.2 -> only 0.7 of room.
    assert not has_space(setup, box)


def test_scan_blocks_without_a_completed_previous_hour():
    bars = hour_of_bars(0, [(100, 105, 99, 101)] * 4)
    result = scan(bars)
    assert result.decision is Decision.BLOCKED
    assert result.reason_code is ReasonCode.DATA_STALE


def test_scan_blocks_with_too_few_bars():
    result = scan([bar(0, 100, 101, 99, 100)])
    assert result.decision is Decision.BLOCKED


def test_scan_returns_no_setup_when_price_stays_inside_the_box():
    bars = hour_of_bars(0, [(100, 105, 99, 101)] * 4)
    bars += [bar(60, 101, 104, 100, 102)]
    result = scan(bars, atr_value=Decimal("1"))
    assert result.decision is Decision.NO_SETUP


def test_scan_returns_a_ticket_on_a_clean_reclaim():
    bars = hour_of_bars(0, [(100, 105, 99, 101)] * 4)
    bars += [bar(60, 101, 102, 98.5, 99.5)]
    result = scan(bars, atr_value=Decimal("1"))
    assert result.decision is Decision.TICKET
    assert result.reason_code is ReasonCode.SETUP_FOUND
    assert result.setup.side == "Buy"
