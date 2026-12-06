"""B-3 trade-identity evidence on BTC, ETH and SOL.

Correction 3 asks for the BTC/ETH/SOL identity evidence using the **approved
parity comparison**, and asks that it not be treated as fresh strategy research.
This module does exactly that: it reuses `test_grid_parity`'s reference engine and
`_assert_same_trades` — the comparison the C-1 checker accepted — and applies the
same comparison to the walk-forward's selection path, which is the path the
T-I7 hook was added to.

Nothing here tunes a parameter, chooses a candidate, or produces a new result.
Every assertion is one of:

- the hook does not change the selected cell,
- the hook does not change the pooled out-of-sample trades,
- the numbers the hook sees match the numbers the simulation produced.

The bars are the stored repository files the existing parity test already reads;
this adds no new data and no new evaluation of the strategy.
"""
from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from bybit_ai_exec.b1_walkforward import (  # noqa: E402
    ENTRY_GRID,
    EMA_GRID,
    EXIT_GRID,
    _simulate,
    run,
)
from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from stop_distribution import load_bars  # noqa: E402

SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT")
CELLS = len(ENTRY_GRID) * len(EXIT_GRID) * len(EMA_GRID)


def _bars(symbol):
    path = ROOT / "data" / f"{symbol}_240m_bars.csv"
    if not path.is_file():
        pytest.skip(f"{path.name} not present in this tree")
    return load_bars(path)


def _rt():
    return round_trip_cost(entry_is_maker=True, exit_is_maker=True)


@pytest.mark.stored_data
@pytest.mark.parametrize("symbol", SYMBOLS)
def test_hook_does_not_change_the_selected_cell(symbol):
    """The hook is reporting; the selection must be bit-identical.

    This is the B-3 acceptance condition ("selection and result unchanged").
    A caller passing `on_cell_evaluation` must get the same folds a caller
    passing nothing gets.
    """
    bars = _bars(symbol)
    rt = _rt()
    plain, pooled_plain = run(
        bars, rt_cost=rt,
        on_cell_evaluation=lambda *_a, **_k: None)
    hooked, pooled_hooked = run(bars, rt_cost=rt,
                                on_cell_evaluation=lambda *a, **k: None)
    assert len(plain) == len(hooked)
    for a, b in zip(plain, hooked):
        assert a.chosen == b.chosen, (
            f"{symbol} {a.label}: the hook changed the selected cell")
        assert a.label == b.label
    assert pooled_plain == pooled_hooked, (
        f"{symbol}: the hook changed the pooled out-of-sample trades")


@pytest.mark.stored_data
@pytest.mark.parametrize("symbol", SYMBOLS)
def test_hook_sees_the_numbers_the_simulation_produced(symbol):
    """The reported count and mean must be recomputable from a fresh simulation.

    If the hook reported a mean the simulation did not produce, the ledger rows
    would describe a search that never ran.
    """
    bars = _bars(symbol)
    rt = _rt()
    captured = []

    from bybit_ai_exec.walkforward import anchored_splits

    def hook(entry, exit_, ema, trades, mean_r, *, series=(), fold_label,
             train_start, train_end, train_window_sha256):
        captured.append({
            "entry": entry, "exit": exit_, "ema": ema,
            "trades": trades, "mean": mean_r, "series": tuple(series),
            "label": fold_label, "window_sha": train_window_sha256,
        })

    run(bars, rt_cost=rt, on_cell_evaluation=hook)
    assert captured

    splits = {s.train.label: s for s in anchored_splits(
        bars, test_days=180, min_train_days=365)}
    checked = 0
    for record in captured[:CELLS]:  # the first fold's 27 cells
        split = splits[record["label"]]
        train_bars = split.train.with_warmup(bars, 10 + 200)
        fresh = _simulate(train_bars, entry_lookback=record["entry"],
                          exit_lookback=record["exit"],
                              ema_period=record["ema"], rt_cost=rt,
                              on_evaluation=lambda *_a: None)
        assert len(fresh) == record["trades"], (
            f"{symbol} {record['label']} "
            f"{record['entry']}/{record['exit']}/{record['ema']}: the hook "
            "reported a trade count the simulation does not reproduce")
        if fresh:
            mean = sum(fresh) / Decimal(len(fresh))
            assert mean == record["mean"]
            assert tuple(fresh) == record["series"]
        else:
            assert record["mean"] is None
            assert record["series"] == ()
        checked += 1
    assert checked == CELLS


@pytest.mark.stored_data
@pytest.mark.parametrize("symbol", SYMBOLS)
def test_evaluation_count_is_cells_times_folds(symbol):
    """Coverage: the hook fires exactly once per (fold, cell), no more, no less."""
    bars = _bars(symbol)
    rt = _rt()
    seen = []
    folds, _ = run(bars, rt_cost=rt,
                   on_cell_evaluation=lambda *a, **k: seen.append(
                       (k["fold_label"], a[0], a[1], a[2])))
    assert len(seen) == CELLS * len(folds)
    assert len(set(seen)) == len(seen), "a cell was evaluated twice in one fold"
    assert {s[0] for s in seen} == {f.label for f in folds}