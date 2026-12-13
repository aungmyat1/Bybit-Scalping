"""The fast `backtest()` must equal the slow O(n^2) `_backtest_reference()`."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from backtest_trend import _backtest_reference, backtest  # noqa: E402
from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from stop_distribution import Bar, load_bars  # noqa: E402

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


# --- First examined index -------------------------------------------------
# Both implementations start examining candles at max(entry_lookback,
# ema_period) + 10. It is observed from outside with a synthetic history whose
# only possible trade is one breakout at a chosen index: the trade exists if and
# only if that index is examined.

CASES = [
    pytest.param({}, 210, id="defaults-210"),
    pytest.param({"entry_lookback": 40, "ema_period": 150}, 160, id="40-150-160"),
    pytest.param({"entry_lookback": 70, "ema_period": 250}, 260, id="70-250-260"),
    pytest.param({"entry_lookback": 120, "ema_period": 50}, 130, id="120-50-130"),
]
EXIT_LOOKBACK_DEFAULT = 20
T0 = datetime(2024, 1, 1, tzinfo=timezone.utc)


def _history(breakout_index, entry_lookback=55):
    """Flat 100 market with one upside breakout and a trailing-channel exit.

    Older bars have low 90, the last 20 bars before the breakout have low 99, so
    the entry channel lower (stop) is 90 and the 20-bar exit level is 99. The bar
    after the breakout closes at 98 with low 98: above the stop, below the exit
    level, so the trade ends on the Donchian exit. Later bars stay flat, and no
    other bar can break the channel or the 200-ish EMA filter.
    """
    k = breakout_index
    bars = []
    for i in range(k + 30):
        if i < k:
            low = Decimal(99) if i >= k - EXIT_LOOKBACK_DEFAULT else Decimal(90)
            o, h, lo, c = Decimal(100), Decimal(101), low, Decimal(100)
        elif i == k:
            o, h, lo, c = Decimal(109), Decimal(111), Decimal(109), Decimal(110)
        else:
            o, h, lo, c = Decimal(98), Decimal(99), Decimal(98), Decimal(98)
        bars.append(Bar(T0 + timedelta(hours=4 * i), o, h, lo, c))
    return bars


@pytest.mark.parametrize("kwargs,first", CASES)
@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_breakout_at_first_examined_index(kwargs, first, offset):
    k = first + offset
    bars = _history(k)
    fast = backtest(bars, rt_cost=RT, **kwargs)
    ref = _backtest_reference(bars, rt_cost=RT, **kwargs)
    assert fast == ref                                     # full records, exact Decimal
    if offset < 0:
        assert fast == []                                  # index first-1 is not examined
    else:
        assert len(fast) == 1                              # first and first+1 are traded
        trade = fast[0]
        assert trade["side"] == "Buy"
        assert trade["entry_utc"] == bars[k].open_utc
        assert trade["bars_held"] == 1
        assert trade["stop_frac"] == Decimal(20) / Decimal(110)
        assert trade["r"] == (Decimal(98) - Decimal(110)) / Decimal(20) \
            - RT / (Decimal(20) / Decimal(110))
