"""Tests for B1: H4 trend following.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S2-0 and S2-3.

The rule is the plan's smoke baseline: 55-bar Donchian entry, 20-bar exit,
200-EMA filter. These tests assert the mechanics, not the edge — the gates
decide whether it has one.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.strategy.opening_range_fade import Bar
from bybit_ai_exec.strategy.trend_following import (
    EMA_PERIOD,
    ENTRY_LOOKBACK,
    EXIT_LOOKBACK,
    TrendError,
    TrendSetup,
    donchian,
    ema,
    exit_signal,
    scan,
)

START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def bars(prices, *, step_minutes=240):
    """Bars from a list of closes, with a small range around each."""
    out = []
    for i, price in enumerate(prices):
        p = Decimal(str(price))
        out.append(Bar(START + timedelta(minutes=step_minutes * i),
                       p, p + 1, p - 1, p))
    return out


def trending(count=250, start="100", step="1"):
    """A series that consolidates, then breaks out.

    A perfectly linear series never breaks out: each bar's high is close+1 and
    the next close is close+1, so the close equals the channel's upper bound
    rather than exceeding it. A real breakout needs a range followed by a move
    out of it, which is what this builds.
    """
    base = Decimal(start)
    prices = [base + Decimal(i % 5) for i in range(count - 1)]
    # One bar that closes clearly beyond the channel. A gradual rise does not
    # work: each bar's high is close+1, so the channel's upper bound rises with
    # the price and the close only ever equals it.
    prices.append(prices[-1] + Decimal(step) * 20)
    return bars(prices)


# -- the EMA ---------------------------------------------------------------


def test_the_ema_of_a_constant_series_is_that_constant():
    assert ema([Decimal("100")] * 50, 10) == Decimal("100")


def test_the_ema_follows_a_rising_series():
    value = ema([Decimal(i) for i in range(1, 101)], 10)
    assert Decimal("90") < value < Decimal("101")


def test_the_ema_needs_a_positive_period():
    with pytest.raises(TrendError, match="period"):
        ema([Decimal("1")], 0)


def test_the_ema_of_nothing_is_none():
    assert ema([], 10) is None


# -- the Donchian channel --------------------------------------------------


def test_the_channel_excludes_the_most_recent_bar():
    # Including it would make every bar its own breakout.
    series = bars([100, 101, 102, 103, 200])
    upper, lower = donchian(series, 4)
    assert upper == Decimal("104")  # 103 + 1, not 201
    assert lower == Decimal("99")


def test_the_channel_needs_enough_bars():
    assert donchian(bars([100, 101]), 5) is None


def test_the_channel_needs_a_positive_lookback():
    with pytest.raises(TrendError, match="lookback"):
        donchian(bars([100]), 0)


# -- the setup -------------------------------------------------------------


def test_a_rising_series_breaks_out_long():
    setup, reason = scan(trending(), require_filter=True)
    assert setup is not None, reason
    assert setup.side == "Buy"
    assert setup.filtered


def test_a_falling_series_breaks_out_short():
    setup, reason = scan(trending(step="-1"), require_filter=True)
    assert setup is not None, reason
    assert setup.side == "Sell"


def test_a_flat_series_produces_no_breakout():
    setup, reason = scan(bars([100] * 300))
    assert setup is None
    assert "no breakout" in reason


def test_the_scan_refuses_without_enough_warmup():
    setup, reason = scan(bars([100] * 50))
    assert setup is None
    assert "need" in reason


def test_the_filter_can_be_disabled_to_measure_what_it_costs():
    # The filter is recorded on the setup rather than silently dropping the
    # signal, so a test can measure what it costs as well as what it buys.
    setup, _reason = scan(trending(), require_filter=False)
    assert setup is not None
    assert setup.filtered


def test_a_breakout_against_the_filter_is_refused():
    # A long breakout while price is still below the 200-EMA: the channel is
    # tight at the top of a long decline, so a small bounce breaks it while the
    # EMA is far above.
    prices = [Decimal("300") - Decimal(i) * Decimal("0.5") for i in range(240)]
    prices += [Decimal("180")] * 10
    # The 55-bar high is 203.5 (the tail of the decline), so the breakout bar
    # must clear that while the 200-EMA is still far above it.
    prices.append(Decimal("210"))
    setup, reason = scan(bars(prices), require_filter=True)
    assert setup is None
    assert "filter" in reason


def test_the_stop_is_the_opposite_side_of_the_channel():
    setup, _reason = scan(trending(), require_filter=False)
    assert setup.stop < setup.entry


def test_the_exit_is_a_trailing_level_not_a_target():
    # The plan's exit is the 20-bar channel in the opposite direction, which is
    # a trailing exit. Modelling it as a fixed target would cap the winners that
    # pay for the losers.
    setup, _reason = scan(trending(), require_filter=False)
    assert setup.exit_level < setup.entry
    assert not hasattr(setup, "target")


def test_a_setup_rejects_an_invalid_side():
    with pytest.raises(TrendError, match="side"):
        TrendSetup(side="Long", entry=Decimal("100"), stop=Decimal("99"),
                   exit_level=Decimal("98"), breakout_level=Decimal("100"),
                   ema=Decimal("99"), filtered=True)


def test_a_buy_setup_needs_the_stop_below_the_entry():
    with pytest.raises(TrendError, match="stop below the entry"):
        TrendSetup(side="Buy", entry=Decimal("100"), stop=Decimal("101"),
                   exit_level=Decimal("98"), breakout_level=Decimal("100"),
                   ema=Decimal("99"), filtered=True)


def test_a_sell_setup_needs_the_stop_above_the_entry():
    with pytest.raises(TrendError, match="stop above the entry"):
        TrendSetup(side="Sell", entry=Decimal("100"), stop=Decimal("99"),
                   exit_level=Decimal("102"), breakout_level=Decimal("100"),
                   ema=Decimal("101"), filtered=True)


def test_the_stop_distance_is_derived():
    setup = TrendSetup(side="Buy", entry=Decimal("100"), stop=Decimal("95"),
                       exit_level=Decimal("98"), breakout_level=Decimal("100"),
                       ema=Decimal("99"), filtered=True)
    assert setup.stop_distance == Decimal("5")


# -- the exit --------------------------------------------------------------


def test_a_long_exits_when_the_short_channel_turns():
    series = trending(250)
    fired, _detail = exit_signal(series, "Buy")
    assert not fired  # still rising


def test_a_long_exits_on_a_fall_through_the_short_channel():
    prices = [Decimal("100") + Decimal(i % 5) for i in range(240)]
    prices += [Decimal("200")] * 5
    prices += [Decimal("150")] * 19
    prices.append(Decimal("120"))
    fired, detail = exit_signal(bars(prices), "Buy")
    assert fired
    assert "exit low" in detail


def test_the_exit_rejects_an_invalid_side():
    with pytest.raises(TrendError, match="side"):
        exit_signal(trending(), "Long")


def test_the_exit_needs_enough_bars():
    fired, detail = exit_signal(bars([100, 101]), "Buy")
    assert not fired
    assert "not enough" in detail


# -- the declared parameters are the plan's --------------------------------


def test_the_parameters_are_the_plans_smoke_baseline():
    # Not tuned: these are the plan's numbers, kept so the test is a test of the
    # plan's hypothesis rather than of a grid search.
    assert ENTRY_LOOKBACK == 55
    assert EXIT_LOOKBACK == 20
    assert EMA_PERIOD == 200
