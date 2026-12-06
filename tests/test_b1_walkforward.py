"""The walk-forward must score the same rule the backtest measured.

The performance rewrite in `b1_walkforward` precomputes the EMA and Donchian
series instead of calling `trend_following.scan` on every bar. That is only
legitimate if the precomputed values are identical to the originals. These tests
assert exactly that, on real bars, so a future "optimisation" that changes a
signal is caught here rather than in a result.
"""
from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from bybit_ai_exec.b1_walkforward import (  # noqa: E402
    WARMUP_BARS,
    _donchian_series,
    _ema_series,
    _simulate,
    run,
    summarise,
)
from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.strategy.trend_following import (  # noqa: E402
    donchian,
    ema,
    scan,
)

DATA = ROOT / "data" / "BTCUSDT_240m_bars.csv"


def _bars(limit=400):
    from stop_distribution import load_bars

    bars = load_bars(str(DATA))
    return bars if limit is None else bars[:limit]


@pytest.mark.skipif(not DATA.is_file(), reason="BTCUSDT H4 data not present")
def test_the_precomputed_ema_matches_the_rule_ema():
    bars = _bars()
    closes = [b.close for b in bars]
    for period in (150, 200, 250):
        series = _ema_series(closes, period)
        for index in (period, period + 1, len(bars) - 1):
            assert series[index] == ema(closes[:index + 1], period)


@pytest.mark.skipif(not DATA.is_file(), reason="BTCUSDT H4 data not present")
def test_the_precomputed_donchian_matches_the_rule_donchian():
    bars = _bars()
    highs = [b.high for b in bars]
    lows = [b.low for b in bars]
    for lookback in (10, 20, 30, 40, 55, 70):
        series = _donchian_series(highs, lows, lookback)
        for index in (lookback, lookback + 1, len(bars) - 1):
            assert series[index] == donchian(bars[:index + 1], lookback)


@pytest.mark.skipif(not DATA.is_file(), reason="BTCUSDT H4 data not present")
def test_the_fast_simulation_agrees_with_the_scan_based_rule():
    """The decisive check: same signals, same trades, same R.

    `scan` is the frozen rule. If the fast path disagrees with it on any bar,
    the walk-forward is measuring a different strategy.
    """
    bars = _bars(limit=1200)
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    entry, exit_, ema_period = 55, 20, 200

    fast = _simulate(bars, entry_lookback=entry, exit_lookback=exit_,
                     ema_period=ema_period, rt_cost=rt,
                     on_evaluation=lambda *_a: None)

    # The reference: the same loop, but asking `scan` for every signal.
    reference = []
    index = WARMUP_BARS
    while index < len(bars):
        setup, _reason = scan(bars[:index + 1], entry_lookback=entry,
                              exit_lookback=exit_, ema_period=ema_period)
        if setup is None:
            index += 1
            continue
        risk = setup.stop_distance
        if risk <= 0:
            index += 1
            continue
        cost_r = rt / (risk / setup.entry)
        exit_index = None
        exit_price = None
        for forward in range(index + 1, len(bars)):
            bar = bars[forward]
            if setup.side == "Buy":
                if bar.low <= setup.stop:
                    exit_index, exit_price = forward, setup.stop
                    break
                if bar.close < donchian(bars[:forward + 1], exit_)[1]:
                    exit_index, exit_price = forward, bar.close
                    break
            else:
                if bar.high >= setup.stop:
                    exit_index, exit_price = forward, setup.stop
                    break
                if bar.close > donchian(bars[:forward + 1], exit_)[0]:
                    exit_index, exit_price = forward, bar.close
                    break
        if exit_index is None:
            exit_index = len(bars) - 1
            exit_price = bars[-1].close
        move = ((exit_price - setup.entry) if setup.side == "Buy"
                else (setup.entry - exit_price))
        reference.append(move / risk - cost_r)
        index = exit_index + 1

    assert len(fast) == len(reference)
    for got, want in zip(fast, reference):
        assert abs(got - want) < Decimal("1e-18")


@pytest.mark.skipif(not DATA.is_file(), reason="BTCUSDT H4 data not present")
def test_the_walk_forward_never_scores_a_train_window():
    """Every fold's test window must start at or after its train window ends."""
    bars = _bars(limit=None)
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    folds, pooled = run(bars, rt_cost=rt, test_days=180, min_train_days=365,
                        on_cell_evaluation=lambda *_a, **_k: None)
    assert folds
    for fold in folds:
        assert fold.train_end <= fold.test_start
    # The pooled sample is the union of the test windows only.
    assert len(pooled) == sum(f.chosen.test_trades for f in folds)


@pytest.mark.skipif(not DATA.is_file(), reason="BTCUSDT H4 data not present")
def test_the_walk_forward_is_deterministic():
    bars = _bars(limit=None)
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    first, pooled_a = run(bars, rt_cost=rt, test_days=180, min_train_days=365,
                          on_cell_evaluation=lambda *_a, **_k: None)
    second, pooled_b = run(bars, rt_cost=rt, test_days=180, min_train_days=365,
                          on_cell_evaluation=lambda *_a, **_k: None)
    assert pooled_a == pooled_b
    assert [f.chosen.params() for f in first] == [f.chosen.params() for f in second]


@pytest.mark.skipif(not DATA.is_file(), reason="BTCUSDT H4 data not present")
def test_the_summary_counts_only_out_of_sample_trades():
    bars = _bars(limit=None)
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    folds, pooled = run(bars, rt_cost=rt, test_days=180, min_train_days=365,
                        on_cell_evaluation=lambda *_a, **_k: None)
    summary = summarise(folds, pooled)
    assert summary["folds"] == len(folds)
    assert summary["pooled_trades"] == len(pooled)
    assert summary["positive_folds"] <= summary["folds"]

@pytest.mark.skipif(not DATA.is_file(), reason="BTCUSDT H4 data not present")
def test_the_warmup_matches_the_rule_it_reproduces():
    """The first scanned index must be the rule's, not a stricter one.

    `scripts/backtest_trend.py` starts at `EMA_PERIOD + 10` = 210 and the spec
    records 210 as governing. A stricter warmup silently drops the first trade,
    which is how this module once scored 148 trades against a 149-trade
    baseline.
    """
    from bybit_ai_exec.strategy.trend_following import EMA_PERIOD

    assert WARMUP_BARS == EMA_PERIOD + 10


@pytest.mark.skipif(not DATA.is_file(), reason="BTCUSDT H4 data not present")
def test_the_base_cell_reproduces_the_baseline_trade_count():
    """149 trades and +0.221R, the numbers every B1 document cites."""
    bars = _bars(limit=None)
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    rs = _simulate(bars, entry_lookback=55, exit_lookback=20, ema_period=200,
                   rt_cost=rt, on_evaluation=lambda *_a: None)
    assert len(rs) == 149
    mean = sum(rs, Decimal("0")) / len(rs)
    assert f"{mean:+.3f}" == "+0.221"
