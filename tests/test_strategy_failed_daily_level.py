from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.scan import Decision, ReasonCode
from bybit_ai_exec.strategy.failed_daily_level import (
    Bar,
    DayRange,
    build_setup,
    find_failed_break,
    is_rejection_bar,
    previous_day_range,
    scan,
)

UTC = timezone.utc
DAY1 = datetime(2026, 11, 29, 0, 0, tzinfo=UTC)
DAY2 = datetime(2026, 11, 30, 0, 0, tzinfo=UTC)


def bar(when, o, h, l, c):
    return Bar(when, Decimal(str(o)), Decimal(str(h)),
               Decimal(str(l)), Decimal(str(c)))


def day_of_bars(start, prices):
    return [bar(start + timedelta(minutes=15 * i), *p)
            for i, p in enumerate(prices)]


def test_previous_day_range_uses_only_the_completed_day():
    bars = day_of_bars(DAY1, [(100, 105, 99, 101)] * 4)
    bars += day_of_bars(DAY2, [(101, 103, 100, 102)] * 4)
    day = previous_day_range(bars)
    assert day.high == Decimal("105")
    assert day.low == Decimal("99")
    assert day.start_utc == DAY1
    assert day.end_utc == DAY2


def test_previous_day_range_is_none_without_a_completed_day():
    bars = day_of_bars(DAY2, [(100, 105, 99, 101)] * 4)
    assert previous_day_range(bars) is None


def test_previous_day_range_rejects_an_inverted_range():
    with pytest.raises(Exception):
        DayRange(high=Decimal("99"), low=Decimal("105"),
                 start_utc=DAY1, end_utc=DAY2)


def test_find_failed_break_buy_after_sweeping_the_low():
    day = DayRange(Decimal("105"), Decimal("99"), DAY1, DAY2)
    bars = [bar(DAY2, 100, 101, 98.5, 99.5)]
    side, extreme = find_failed_break(bars, day, Decimal("1"))
    assert side == "Buy"
    assert extreme == Decimal("98.5")


def test_find_failed_break_sell_after_sweeping_the_high():
    day = DayRange(Decimal("105"), Decimal("99"), DAY1, DAY2)
    bars = [bar(DAY2, 104, 105.5, 103, 104.5)]
    side, extreme = find_failed_break(bars, day, Decimal("1"))
    assert side == "Sell"
    assert extreme == Decimal("105.5")


def test_find_failed_break_rejects_a_weak_poke():
    day = DayRange(Decimal("105"), Decimal("99"), DAY1, DAY2)
    bars = [bar(DAY2, 100, 101, 98.99, 99.5)]
    assert find_failed_break(bars, day, Decimal("1")) is None


def test_find_failed_break_ignores_a_break_that_holds_outside():
    day = DayRange(Decimal("105"), Decimal("99"), DAY1, DAY2)
    bars = [bar(DAY2, 100, 101, 98.0, 98.5)]
    assert find_failed_break(bars, day, Decimal("1")) is None


def test_is_rejection_bar_accepts_a_long_lower_wick():
    b = bar(DAY2, 100, 100.2, 98.0, 100.1)
    assert is_rejection_bar(b, "Buy", Decimal("1"))


def test_is_rejection_bar_rejects_a_bar_with_no_wick():
    b = bar(DAY2, 100, 100.2, 99.9, 100.1)
    assert not is_rejection_bar(b, "Buy", Decimal("1"))


def test_is_rejection_bar_needs_a_positive_atr():
    b = bar(DAY2, 100, 100.2, 98.0, 100.1)
    assert not is_rejection_bar(b, "Buy", None)


def test_build_setup_targets_the_opposite_day_boundary():
    day = DayRange(Decimal("105"), Decimal("99"), DAY1, DAY2)
    bars = [bar(DAY2, 100, 101, 98.5, 99.5)]
    setup, why = build_setup(bars, day, ("Buy", Decimal("98.5")), Decimal("1"))
    assert why == "ok"
    assert setup.stop == Decimal("98.5")
    assert setup.target == Decimal("105")


def test_build_setup_rejects_a_stop_wider_than_the_atr_cap():
    day = DayRange(Decimal("105"), Decimal("99"), DAY1, DAY2)
    bars = [bar(DAY2, 100, 101, 90.0, 99.5)]
    setup, why = build_setup(bars, day, ("Buy", Decimal("90.0")), Decimal("1"))
    assert setup is None
    assert "stop_too_wide" in why


def test_scan_blocks_without_a_completed_previous_day():
    bars = day_of_bars(DAY2, [(100, 105, 99, 101)] * 4)
    result = scan(bars)
    assert result.decision is Decision.BLOCKED
    assert result.reason_code is ReasonCode.DATA_STALE


def test_scan_returns_no_setup_when_price_stays_inside_the_day():
    bars = day_of_bars(DAY1, [(100, 105, 99, 101)] * 4)
    bars += [bar(DAY2, 101, 104, 100, 102)]
    result = scan(bars, atr_value=Decimal("1"))
    assert result.decision is Decision.NO_SETUP


def test_scan_returns_a_ticket_on_a_failed_low_with_a_rejection_wick():
    bars = day_of_bars(DAY1, [(100, 105, 99, 101)] * 4)
    bars += [bar(DAY2, 100, 100.2, 98.5, 100.1)]
    result = scan(bars, atr_value=Decimal("1"))
    assert result.decision is Decision.TICKET
    assert result.setup.side == "Buy"


def test_scan_can_skip_the_rejection_requirement():
    bars = day_of_bars(DAY1, [(100, 105, 99, 101)] * 4)
    # Close just above the day low, so the lower wick is small and this is not
    # a pin bar, but the reclaim is still valid.
    bars += [bar(DAY2, 100, 100.2, 98.5, 99.05)]
    assert scan(bars, atr_value=Decimal("1")).decision is Decision.NO_SETUP
    relaxed = scan(bars, atr_value=Decimal("1"), require_rejection=False)
    assert relaxed.decision is Decision.TICKET
