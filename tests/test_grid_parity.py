"""C-1 criterion 9: the grid must equal HEAD's engine trade for trade.

`scripts/b1_grid.py` used to call `b1_walkforward._simulate` with its default
scan origin, `WARMUP_BARS = EMA_PERIOD + 10 = 210`. HEAD's grid called
`backtest_trend.backtest`, which starts at `max(entry_lookback, ema_period) + 10`
(`backtest_trend.py:161`). The two origins agree for every EMA 200 cell — all
nine of them — and differ for the EMA 150 and 250 cells, so 48 of 81 cells
produced different trades (Checker C-1 round 2). The grid also had to stop
entering on the final bar, which the reference engine's `while index <
len(bars) - 1` loop never does.

These tests compare the grid against the reference engine itself, per cell, for
all three symbols, cold and warm, matched by entry time rather than list
position. Comparing two cached runs would not be enough: both could repeat the
same wrong answer.
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import b1_grid  # noqa: E402
import backtest_trend  # noqa: E402
from bybit_ai_exec import b1_walkforward as W  # noqa: E402
from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.runcache import (  # noqa: E402
    RunCache,
    file_sha256,
    window_digest,
)
from stop_distribution import load_bars  # noqa: E402

SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT")
GRID = tuple(itertools.product((40, 55, 70), (10, 20, 30), (150, 200, 250)))
BASE = (55, 20, 200)
# The card's example: 235 trades at HEAD, 234 with the walk-forward origin.
NON_DEFAULT = (40, 10, 150)


@pytest.fixture(autouse=True)
def collecting_walkforward_accounting(monkeypatch):
    original_simulate = W._simulate
    original_run = W.run
    original_aligned = W.aligned_block_returns

    def simulate(*args, **kwargs):
        kwargs.setdefault("on_evaluation", lambda *_args: None)
        return original_simulate(*args, **kwargs)

    def run(*args, **kwargs):
        kwargs.setdefault("on_cell_evaluation", lambda *_a, **_k: None)
        return original_run(*args, **kwargs)

    def aligned(*args, **kwargs):
        kwargs.setdefault("on_pbo_evaluation", lambda *_a, **_k: None)
        return original_aligned(*args, **kwargs)

    monkeypatch.setattr(W, "_simulate", simulate)
    monkeypatch.setattr(W, "run", run)
    monkeypatch.setattr(W, "aligned_block_returns", aligned)


def _data_path(symbol):
    return ROOT / "data" / f"{symbol}_240m_bars.csv"


def _bars(symbol):
    path = _data_path(symbol)
    if not path.is_file():
        pytest.skip(f"{symbol} H4 data not present")
    return load_bars(str(path))


def _rt():
    return round_trip_cost(entry_is_maker=True, exit_is_maker=True)


def _by_entry(trades):
    """Index trades by entry timestamp, rejecting duplicate entries.

    Matching by time rather than list position is the point: a shifted list
    would still compare equal element-wise if the shift were symmetric.
    """
    out = {}
    for trade in trades:
        stamp = trade["entry_utc"]
        assert stamp not in out, f"two trades entered at {stamp}"
        out[stamp] = trade
    return out


def _reference(bars, cell):
    entry, exit_, ema = cell
    return backtest_trend.backtest(bars, rt_cost=_rt(), entry_lookback=entry,
                                   exit_lookback=exit_, ema_period=ema)


def _assert_same_trades(cell, grid_records, reference_trades, bars):
    """Compare one cell's grid output with the reference engine, by time."""
    grid = _by_entry(grid_records)
    ref = _by_entry(reference_trades)
    assert set(grid) == set(ref), (
        f"{cell}: entry times differ; "
        f"grid-only={sorted(set(grid) - set(ref))[:3]} "
        f"ref-only={sorted(set(ref) - set(grid))[:3]}")

    stamp_to_index = {bar.open_utc: i for i, bar in enumerate(bars)}
    for stamp, expected in ref.items():
        got = grid[stamp]
        assert got["side"] == expected["side"], (cell, stamp)
        assert got["r"] == expected["r"], (cell, stamp)
        assert got["stop_frac"] == expected["stop_frac"], (cell, stamp)
        assert got["bars_held"] == expected["bars_held"], (cell, stamp)
        # Exit time, derived independently from the reference's entry bar and
        # holding period, so a grid that closed a trade early is caught.
        ref_exit = stamp_to_index[stamp] + expected["bars_held"]
        assert got["exit_utc"] == bars[ref_exit].open_utc, (cell, stamp)
        assert got["exit_index"] == ref_exit, (cell, stamp)


@pytest.mark.parametrize("symbol", SYMBOLS)
def test_the_grid_matches_the_reference_engine_cold(symbol, tmp_path):
    """Every cell, cold cache, must equal `backtest_trend.backtest`."""
    bars = _bars(symbol)
    rt = _rt()
    cache = RunCache(tmp_path / "cache")
    window_sha = window_digest(bars)
    data_sha = file_sha256(_data_path(symbol))

    for cell in GRID:
        records = b1_grid.simulate_cell(bars, cell, rt, cache=cache,
                                        data_sha256=data_sha,
                                        window_sha256=window_sha)
        _assert_same_trades(cell, records, _reference(bars, cell), bars)


@pytest.mark.parametrize("symbol", SYMBOLS)
def test_the_grid_matches_the_reference_engine_warm(symbol, tmp_path):
    """Every cell, warm cache, must still equal the reference engine."""
    bars = _bars(symbol)
    rt = _rt()
    cache = RunCache(tmp_path / "cache")
    window_sha = window_digest(bars)
    data_sha = file_sha256(_data_path(symbol))

    cold = {cell: b1_grid.simulate_cell(bars, cell, rt, cache=cache,
                                        data_sha256=data_sha,
                                        window_sha256=window_sha)
            for cell in GRID}
    before = cache.stats()
    warm = {cell: b1_grid.simulate_cell(bars, cell, rt, cache=cache,
                                        data_sha256=data_sha,
                                        window_sha256=window_sha)
            for cell in GRID}
    after = cache.stats()

    assert after["hits"] - before["hits"] == len(GRID), (
        "the warm pass must be served entirely from the cache")
    for cell in GRID:
        assert warm[cell] == cold[cell], cell
        _assert_same_trades(cell, warm[cell], _reference(bars, cell), bars)


def test_the_grid_scan_origin_is_the_reference_origin():
    """The grid must pass the reference engine's origin, not `WARMUP_BARS`.

    `WARMUP_BARS` is 210 for every cell; the reference engine starts at
    `max(entry_lookback, ema_period) + 10`, which is 160 for the 40/10/150 cell.
    The two agree for every EMA 200 cell — all nine of them — and differ for the
    EMA 150 and 250 cells. If `simulate_cell` ever stops passing the reference
    origin, this fails.
    """
    for entry, _exit, ema in GRID:
        assert W.reference_scan_origin(entry, ema) == max(entry, ema) + 10
    ema_200 = [cell for cell in GRID if cell[2] == 200]
    assert len(ema_200) == 9
    for entry, _exit, ema in ema_200:
        assert W.reference_scan_origin(entry, ema) == W.WARMUP_BARS
    assert W.reference_scan_origin(NON_DEFAULT[0], NON_DEFAULT[2]) != W.WARMUP_BARS


def test_the_grid_never_enters_on_the_final_bar():
    """HEAD's `backtest` loop is `while index < len(bars) - 1`.

    A signal on the last bar is not an entry there, because the trade would have
    no bar to resolve on. `_simulate`'s walk-forward loop is `while index <
    len(bars)`, so the grid must pass `final_bar_entry=False` to match.
    """
    bars = _bars("BTCUSDT")
    rt = _rt()
    for cell in GRID:
        records = b1_grid.simulate_cell(bars, cell, rt)
        assert all(row["entry_index"] < len(bars) - 1 for row in records), cell
        assert all(row["exit_index"] <= len(bars) - 1 for row in records), cell


def test_a_final_bar_signal_is_not_an_entry_for_the_grid():
    """Synthetic proof: a signal on the last bar is dropped by the grid.

    The fixture is built so the final bar is the only bar that can signal, which
    makes the difference between the two loop bounds observable rather than
    incidental. The walk-forward path keeps the final-bar entry.
    """
    bars = _bars("BTCUSDT")
    rt = _rt()
    entry, exit_, ema = NON_DEFAULT
    origin = W.reference_scan_origin(entry, ema)

    # A flat prefix, then a single bar that breaks the entry channel and the
    # EMA filter, placed last. Nothing before it can signal.
    flat = bars[:origin]
    last = bars[-1]
    spike = type(last)(open_utc=last.open_utc, open=last.close * 2,
                       high=last.close * 2, low=last.close * 2,
                       close=last.close * 2)
    synthetic = list(flat) + [spike]

    grid = b1_grid.simulate_cell(synthetic, (entry, exit_, ema), rt)
    walk = W._simulate(synthetic, entry_lookback=entry, exit_lookback=exit_,
                       ema_period=ema, rt_cost=rt, records=True,
                       scan_origin=origin)

    assert grid == []
    assert [row["entry_index"] for row in walk] == [len(synthetic) - 1]


def test_the_grid_diverges_from_the_reference_engine_without_the_origin(
        monkeypatch):
    """Mutation proof: break the origin and the parity tests above must fail.

    This is what makes the parity tests meaningful. If `simulate_cell` silently
    fell back to `WARMUP_BARS`, the trades for a non-default cell would change,
    and this test shows the difference is real rather than a coincidence of the
    fixture.
    """
    bars = _bars("BTCUSDT")
    rt = _rt()
    reference = _reference(bars, NON_DEFAULT)

    monkeypatch.setattr(W, "reference_scan_origin",
                        lambda entry, ema: W.WARMUP_BARS)
    wrong = b1_grid.simulate_cell(bars, NON_DEFAULT, rt)

    assert _by_entry(wrong) != _by_entry(reference)


def test_the_grid_diverges_from_the_reference_engine_with_a_final_bar_entry(
        monkeypatch):
    """Mutation proof for the loop bound, not just the origin.

    With the origin correct but `final_bar_entry` left at the walk-forward
    default, a cell whose last bar signals gains a trade the reference engine
    does not have.
    """
    bars = _bars("BTCUSDT")
    rt = _rt()
    entry, exit_, ema = NON_DEFAULT
    origin = W.reference_scan_origin(entry, ema)
    last = bars[-1]
    spike = type(last)(open_utc=last.open_utc, open=last.close * 2,
                       high=last.close * 2, low=last.close * 2,
                       close=last.close * 2)
    synthetic = list(bars[:origin]) + [spike]

    monkeypatch.setattr(b1_grid, "simulate_cell",
                        lambda bars, cell, rt, **kw: W._simulate(
                            bars, entry_lookback=cell[0],
                            exit_lookback=cell[1], ema_period=cell[2],
                            rt_cost=rt, records=True,
                            scan_origin=W.reference_scan_origin(cell[0],
                                                                cell[2])))
    wrong = b1_grid.simulate_cell(synthetic, (entry, exit_, ema), rt)

    assert [row["entry_index"] for row in wrong] == [len(synthetic) - 1]
    assert _reference(synthetic, (entry, exit_, ema)) == []


def test_a_cell_cached_at_one_origin_is_not_served_to_another(tmp_path):
    """The resolved origin is part of the cache key.

    A caller asking for the walk-forward origin must not receive the grid's
    reference-origin entry, even for the same bars, cell and cost.
    """
    bars = _bars("BTCUSDT")
    rt = _rt()
    cache = RunCache(tmp_path / "cache")
    window_sha = window_digest(bars)
    data_sha = file_sha256(_data_path("BTCUSDT"))
    entry, exit_, ema = NON_DEFAULT

    grid = b1_grid.simulate_cell(bars, NON_DEFAULT, rt, cache=cache,
                                 data_sha256=data_sha,
                                 window_sha256=window_sha)
    walk = W._simulate(bars, entry_lookback=entry, exit_lookback=exit_,
                       ema_period=ema, rt_cost=rt, records=True, cache=cache,
                       data_sha256=data_sha, window_sha256=window_sha,
                       consumer="walkforward")

    assert grid != walk
    assert cache.stats()["misses"] == 2


def test_a_cell_cached_with_a_final_bar_entry_is_not_served_to_the_grid(
        tmp_path):
    """`final_bar_entry` is part of the cache key too.

    The grid and the walk-forward differ in two ways now: the scan origin and
    whether the last bar may be an entry. Both must be in the key, or a
    walk-forward entry could be served to the grid.
    """
    bars = _bars("BTCUSDT")
    rt = _rt()
    cache = RunCache(tmp_path / "cache")
    window_sha = window_digest(bars)
    data_sha = file_sha256(_data_path("BTCUSDT"))
    entry, exit_, ema = NON_DEFAULT
    origin = W.reference_scan_origin(entry, ema)

    grid = b1_grid.simulate_cell(bars, NON_DEFAULT, rt, cache=cache,
                                 data_sha256=data_sha,
                                 window_sha256=window_sha)
    same_origin_final_entry = W._simulate(
        bars, entry_lookback=entry, exit_lookback=exit_, ema_period=ema,
        rt_cost=rt, records=True, cache=cache, data_sha256=data_sha,
        window_sha256=window_sha, consumer="walkforward",
        scan_origin=origin, final_bar_entry=True)

    assert cache.stats()["misses"] == 2
    assert grid == same_origin_final_entry  # same trades on this fixture ...
    assert cache.stats()["hits"] == 0       # ... but two distinct entries
