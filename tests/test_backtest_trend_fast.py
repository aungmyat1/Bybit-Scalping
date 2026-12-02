"""The fast `backtest()` must equal the slow O(n^2) `_backtest_reference()`."""
from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from backtest_trend import _backtest_reference, backtest  # noqa: E402
from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from stop_distribution import load_bars  # noqa: E402

RT = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
SLICE = 2000


def _bars(symbol):
    return load_bars(ROOT / "data" / f"{symbol}_240m_bars.csv")


@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETHUSDT", "SOLUSDT"])
def test_fast_equals_reference_on_a_slice(symbol):
    bars = _bars(symbol)[:SLICE]
    fast = backtest(bars, rt_cost=RT)
    assert fast == _backtest_reference(bars, rt_cost=RT)   # exact Decimal equality
    assert fast                                            # the slice has trades


def test_fast_equals_reference_with_parameter_overrides_and_no_filter():
    bars = _bars("BTCUSDT")[:1200]
    for kwargs in ({"entry_lookback": 30, "exit_lookback": 10, "ema_period": 100},
                   {"entry_lookback": 80, "exit_lookback": 40, "ema_period": 50},
                   {"require_filter": False}):
        fast = backtest(bars, rt_cost=RT, **kwargs)
        assert fast == _backtest_reference(bars, rt_cost=RT, **kwargs)
        assert fast
    no_filter = backtest(bars, rt_cost=RT, require_filter=False)
    assert no_filter != backtest(bars, rt_cost=RT)


def test_full_btc_series_has_149_trades_and_mean_0_221r():
    trades = backtest(_bars("BTCUSDT"), rt_cost=RT)
    assert len(trades) == 149
    mean = sum((t["r"] for t in trades), Decimal(0)) / len(trades)
    assert f"{mean:+.3f}" == "+0.221"
