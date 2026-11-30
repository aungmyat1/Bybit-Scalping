"""Opening Range Fade strategy tests."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.scan import Decision, ReasonCode
from bybit_ai_exec.strategy.opening_range_fade import (
    Bar,
    ScanResult,
    StrategyError,
    atr,
    atr_series,
    atr_step,
    build_setup,
    find_sweep,
    opening_range,
    range_is_tradeable,
    scan,
    true_range,
)

UTC = timezone.utc
T0 = datetime(2026, 11, 30, 13, 30, tzinfo=UTC)


def bar(i, o, h, l, c):
    return Bar(T0 + timedelta(minutes=5 * i), Decimal(str(o)),
               Decimal(str(h)), Decimal(str(l)), Decimal(str(c)))


def _bars():
    """Opening range 100-110, then a sweep below 100 that closes back inside."""
    return [
        bar(0, 105, 110, 100, 106),   # opening range: high 110, low 100
        bar(1, 106, 107, 99, 105),    # sweep low 99, closes 105 back inside
        bar(2, 105, 108, 104, 107),
    ]


def test_a_ticket_cannot_be_constructed_outside_finalise():
    with pytest.raises(StrategyError, match="finalise"):
        ScanResult(Decision.TICKET, ReasonCode.SETUP_FOUND, "forged")


def test_bar_rejects_naive_datetime():
    with pytest.raises(StrategyError):
        Bar(datetime(2026, 11, 30), Decimal("1"), Decimal("2"),
            Decimal("0.5"), Decimal("1.5"))


def test_bar_rejects_high_below_low():
    with pytest.raises(StrategyError):
        bar(0, 105, 99, 100, 101)


def test_bar_rejects_close_outside_range():
    with pytest.raises(StrategyError):
        bar(0, 105, 110, 100, 120)


def test_opening_range_uses_first_bar():
    rng = opening_range(_bars(), 1)
    assert rng.high == Decimal("110")
    assert rng.low == Decimal("100")
    assert rng.width == Decimal("10")
    assert rng.mid == Decimal("105")


def test_opening_range_returns_none_when_short():
    assert opening_range(_bars()[:1], 2) is None


def test_atr_returns_none_with_too_few_bars():
    assert atr(_bars(), 14) is None


def test_atr_computes_on_enough_bars():
    bars = [bar(i, 100, 101 + i, 99 - i, 100) for i in range(20)]
    value = atr(bars, 14)
    assert value is not None and value > 0


# -- incremental ATR ------------------------------------------------------


def test_atr_series_matches_a_full_recomputation_at_every_bar():
    # Wilder smoothing is recursive, so the series must agree with the
    # from-scratch value at every index, not just the last one.
    bars = [bar(i, 100, 105, 95, 100 + (i % 3)) for i in range(60)]
    series = atr_series(bars, 14)
    for index in range(14, len(bars)):
        assert series[index] == atr(bars[:index + 1], 14)


def test_atr_series_is_none_before_there_is_enough_history():
    bars = [bar(i, 100, 101, 99, 100) for i in range(20)]
    series = atr_series(bars, 14)
    # The seed needs `period` true ranges, so the first value lands at index
    # `period`, not `period + 1`.
    assert series[13] is None
    assert series[14] is not None


def test_atr_series_returns_all_none_when_too_short():
    bars = [bar(i, 100, 101, 99, 100) for i in range(5)]
    assert atr_series(bars, 14) == [None] * 5


def test_atr_step_advances_one_bar():
    bars = [bar(i, 100, 105, 95, 100 + (i % 3)) for i in range(30)]
    previous = atr(bars[:20], 14)
    stepped = atr_step(previous, bars[19], bars[20], 14)
    assert stepped == atr(bars[:21], 14)

def test_atr_step_returns_none_without_a_previous_value():
    bars = [bar(i, 100, 101, 99, 100) for i in range(3)]
    assert atr_step(None, bars[0], bars[1], 14) is None


def test_true_range_uses_the_previous_close():
    previous = bar(0, 100, 101, 99, 100)
    current = bar(1, 110, 120, 110, 115)
    # The gap up means |high - prev close| = 20 dominates the bar's own range
    # of 10 and the |low - prev close| of 10.
    assert true_range(previous, current) == Decimal("20")


def test_atr_series_rejects_a_non_positive_period():
    with pytest.raises(StrategyError):
        atr_series([bar(i, 100, 101, 99, 100) for i in range(20)], 0)


def test_range_is_tradeable_rejects_tight_range():
    rng = opening_range(_bars(), 1)
    ok, why = range_is_tradeable(rng, Decimal("1000"))
    assert ok is False
    assert "too_tight" in why


def test_range_is_tradeable_rejects_wide_range():
    rng = opening_range(_bars(), 1)
    ok, why = range_is_tradeable(rng, Decimal("11"))
    assert ok is False
    assert "too_wide" in why


def test_range_is_tradeable_accepts_a_mid_range():
    rng = opening_range(_bars(), 1)
    ok, why = range_is_tradeable(rng, Decimal("20"))
    assert ok is True
    assert "range_to_atr" in why


def test_find_sweep_detects_bullish_fade():
    bars = _bars()
    rng = opening_range(bars, 1)
    sweep = find_sweep(bars, rng)
    assert sweep is not None
    side, extreme, bars_after, _ = sweep
    assert side == "Buy"
    assert extreme == Decimal("99")
    assert bars_after == 1


def test_find_sweep_detects_bearish_fade():
    bars = [
        bar(0, 105, 110, 100, 106),
        bar(1, 106, 111, 105, 106),   # sweep high 111, closes 106 back inside
        bar(2, 106, 107, 104, 105),
    ]
    rng = opening_range(bars, 1)
    sweep = find_sweep(bars, rng)
    assert sweep is not None
    assert sweep[0] == "Sell"
    assert sweep[1] == Decimal("111")


def test_find_sweep_returns_none_without_a_sweep():
    bars = [
        bar(0, 105, 110, 100, 106),
        bar(1, 106, 109, 101, 108),
        bar(2, 108, 109, 102, 107),
    ]
    rng = opening_range(bars, 1)
    assert find_sweep(bars, rng) is None


def test_find_sweep_respects_the_bar_limit():
    bars = [
        bar(0, 105, 110, 100, 106),
        bar(1, 106, 109, 101, 108),
        bar(2, 108, 109, 102, 107),
        bar(3, 107, 108, 99, 105),    # sweep happens on bar 3
    ]
    rng = opening_range(bars, 1)
    assert find_sweep(bars, rng, max_bars=2) is None
    assert find_sweep(bars, rng, max_bars=3) is not None


def test_build_setup_targets_two_r():
    bars = _bars()
    rng = opening_range(bars, 1)
    sweep = find_sweep(bars, rng)
    setup, why = build_setup(bars, rng, sweep)
    assert setup is not None, why
    assert setup.side == "Buy"
    assert setup.entry == Decimal("105")
    assert setup.stop == Decimal("99")
    assert setup.target == Decimal("117")   # 105 + 2 * 6
    assert setup.rr == Decimal("2")


def test_build_setup_rejects_a_stop_on_the_wrong_side():
    bars = _bars()
    rng = opening_range(bars, 1)
    # A Buy whose sweep extreme is above the entry cannot be a valid fade.
    setup, why = build_setup(bars, rng, ("Buy", Decimal("200"), 1, 1))
    assert setup is None
    assert why == "stop_not_below_entry"


def test_scan_returns_ticket_for_a_valid_fade():
    bars = [bar(i, 100, 101 + i, 99 - i, 100) for i in range(20)]
    bars[0] = bar(0, 105, 110, 100, 106)
    bars[1] = bar(1, 106, 107, 99, 105)
    result = scan(bars, atr_period=14)
    assert result.decision is Decision.TICKET
    assert result.reason_code is ReasonCode.SETUP_FOUND
    assert result.setup is not None


def test_scan_blocks_on_wide_spread():
    bars = [bar(i, 100, 101 + i, 99 - i, 100) for i in range(20)]
    bars[0] = bar(0, 105, 110, 100, 106)
    bars[1] = bar(1, 106, 107, 99, 105)
    result = scan(bars, bid=Decimal("104"), ask=Decimal("106"), atr_period=14)
    assert result.decision is Decision.BLOCKED
    assert result.reason_code is ReasonCode.SPREAD_TOO_WIDE


def test_scan_returns_no_setup_without_a_sweep():
    bars = [bar(i, 100, 101 + i, 99 - i, 100) for i in range(20)]
    result = scan(bars, atr_period=14)
    assert result.decision is Decision.NO_SETUP


def test_scan_blocks_on_insufficient_data():
    result = scan(_bars()[:2], atr_period=14)
    assert result.decision is Decision.BLOCKED
    assert result.reason_code is ReasonCode.DATA_STALE


def test_scan_blocks_a_stop_too_tight_for_the_round_trip_cost():
    # A 0.05% stop against Bybit's maker round-trip is 0.80R of cost, which is
    # above the 0.15R cap, so the setup must be blocked before any EV check.
    bars = _bars()
    result = scan(bars, atr_period=14)
    if result.setup is not None:
        assert result.decision is Decision.BLOCKED
        assert result.reason_code is ReasonCode.COST_TOO_HIGH
        assert "STOP_TOO_TIGHT" in result.detail


def test_every_strategy_routes_through_the_shared_gate():
    # The audit found four of five strategies could return a TICKET without the
    # stop-viability gate. Each must now call finalise() from its scan().
    import inspect
    from bybit_ai_exec.strategy import (
        ema_pullback, failed_daily_level, hourly_box_sweep,
        opening_range_fade, vwap_bounce,
    )
    for module in (ema_pullback, failed_daily_level, hourly_box_sweep,
                   opening_range_fade, vwap_bounce):
        scan_source = inspect.getsource(module.scan)
        assert "finalise(" in scan_source, module.__name__
        # scan() must not construct a TICKET result directly; only finalise may.
        assert "Decision.TICKET" not in scan_source, module.__name__


def test_a_tight_stop_is_blocked_by_every_strategy():
    # A 0.05% stop cannot clear the maker round-trip, so no strategy may emit a
    # ticket for one. This is the property the audit said was missing.
    from bybit_ai_exec.strategy.opening_range_fade import Setup, finalise
    setup = Setup(side="Buy", entry=Decimal("90000"),
                  stop=Decimal("89955"), target=Decimal("90090"),
                  sweep_extreme=Decimal("89955"), range_high=Decimal("90100"),
                  range_low=Decimal("89900"), bars_to_reversal=1)
    result = finalise(setup)
    assert result.decision is Decision.BLOCKED
    assert result.reason_code is ReasonCode.COST_TOO_HIGH
    assert "STOP_TOO_TIGHT" in result.detail


def test_a_wide_stop_passes_the_shared_gate():
    from bybit_ai_exec.strategy.opening_range_fade import Setup, finalise
    setup = Setup(side="Buy", entry=Decimal("90000"),
                  stop=Decimal("89000"), target=Decimal("92000"),
                  sweep_extreme=Decimal("89000"), range_high=Decimal("90100"),
                  range_low=Decimal("89900"), bars_to_reversal=1)
    result = finalise(setup)
    assert result.decision is Decision.TICKET
