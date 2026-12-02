"""A genuine walk-forward for B1: fit on a train window, freeze, score the test.

The defect this closes is the one the external audit named. `backtest_trend.py`
was passing six-month calendar buckets to `v4_walk_forward`, which answers "were
most half-years profitable" — not "does a rule chosen on past data survive on
data it never saw". No parameter was fitted on a train window and frozen before
a test window, so nothing was out of sample.

This module does the real thing:

1. Split the bars chronologically with `walkforward.anchored_splits`, which
   guarantees no train window overlaps its own test window and no two test
   windows overlap.
2. On each train window, choose the parameter cell by a **pre-declared rule**
   (highest mean net R, ties broken deterministically). The rule is fixed here,
   not chosen per fold.
3. Freeze that cell and score it on the test window that follows. The test
   window's trades are the only ones that count toward the verdict.
4. Pool the out-of-sample trades and hand them to `gates.v4_walk_forward`.

Two things this deliberately does not do:

- It does not re-tune on the test window. A fold that fails is a fold that
  failed; the next fold's train window may include that data, which is what a
  live trader would have had, but the failed fold's verdict is not revisited.
- It does not claim the folds are independent. Consecutive test windows tile
  forward without overlap, but the rule is the same rule throughout, so the
  pooled sample is one strategy's out-of-sample record, not N independent
  experiments.

Pure functions over bars. No network, no clock, no file I/O.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass
from decimal import Decimal

from bybit_ai_exec.strategy.trend_following import (  # noqa: F401
    EMA_PERIOD,
    ENTRY_LOOKBACK,
    EXIT_LOOKBACK,
)
from bybit_ai_exec.walkforward import anchored_splits, verify_no_leakage


class WalkForwardError(ValueError):
    """A walk-forward that cannot be evaluated honestly."""


# The grid the train window may choose from. Fixed here, before any result is
# seen, and deliberately the same 27 cells as `scripts/b1_grid.py` so the
# in-sample search and the walk-forward search are the same search.
ENTRY_GRID = (40, 55, 70)
EXIT_GRID = (10, 20, 30)
EMA_GRID = (150, 200, 250)

# The first bar index this module will scan. It must match the rule it claims to
# reproduce: `scripts/backtest_trend.py` starts at `EMA_PERIOD + 10` = 210, and
# `specs/b1-btcusdt-h4-v1.json` records 210 as the governing first scanned index
# (202 is only `scan()`'s hard minimum). An earlier value of
# `max(entry, ema) + 2` = 252 was stricter than the rule and silently dropped the
# first trade, so the walk-forward scored 148 trades where the baseline has 149.
# The warmup still comes from *before* the window, so a fold's first bar sees the
# history it would have had live.
WARMUP_BARS = EMA_PERIOD + 10


@dataclass(frozen=True)
class Cell:
    """One parameter cell, and the out-of-sample record it produced."""

    entry_lookback: int
    exit_lookback: int
    ema_period: int
    train_trades: int
    train_mean_r: Decimal
    test_trades: int
    test_mean_r: Decimal
    test_total_r: Decimal

    def params(self):
        return (("ema_period", str(self.ema_period)),
                ("entry_lookback", str(self.entry_lookback)),
                ("exit_lookback", str(self.exit_lookback)))


@dataclass(frozen=True)
class Fold:
    """One train/test pair, with the cell the train window chose."""

    label: str
    train_start: object
    train_end: object
    test_start: object
    test_end: object
    chosen: Cell

    def describe(self):
        return (f"{self.label}: train {self.train_start:%Y-%m-%d}"
                f"..{self.train_end:%Y-%m-%d} -> "
                f"test {self.test_start:%Y-%m-%d}..{self.test_end:%Y-%m-%d}"
                f" cell {self.chosen.entry_lookback}/"
                f"{self.chosen.exit_lookback}/{self.chosen.ema_period}")


def _ema_series(closes, period):
    """The EMA at every index, seeded with the first close.

    Precomputed once per cell instead of recomputed per bar. `scan` calls
    `ema()` over the whole history on every bar, which is O(n^2) per cell and
    made a 27-cell walk-forward take tens of minutes. The recurrence here is the
    same one `trend_following.ema` uses, so the values are identical; only the
    cost changes.
    """
    alpha = Decimal(2) / (Decimal(period) + Decimal(1))
    out = []
    current = None
    for close in closes:
        current = close if current is None else alpha * close + (Decimal(1) - alpha) * current
        out.append(current)
    return out


def _donchian_series(highs, lows, lookback):
    """The (upper, lower) channel at every index, excluding that index's bar.

    Same definition as `trend_following.donchian`: the range *before* the bar
    being tested. Returns None where there is not yet enough history.

    Implemented with monotonic deques so the whole series is O(n) rather than
    O(n * lookback). The naive version made a 27-cell walk-forward take tens of
    minutes; the values are identical, which
    `tests/test_b1_walkforward.py` asserts against `trend_following.donchian`.
    """
    from collections import deque

    out = [None] * len(highs)
    max_deque = deque()  # indices, highs decreasing
    min_deque = deque()  # indices, lows increasing
    for index in range(len(highs)):
        # The window for bar `index` is [index - lookback, index). Push the bar
        # that just entered that window, which is index - 1.
        entering = index - 1
        if entering >= 0:
            while max_deque and highs[max_deque[-1]] <= highs[entering]:
                max_deque.pop()
            max_deque.append(entering)
            while min_deque and lows[min_deque[-1]] >= lows[entering]:
                min_deque.pop()
            min_deque.append(entering)
        # Evict anything that has fallen out of the window.
        left = index - lookback
        while max_deque and max_deque[0] < left:
            max_deque.popleft()
        while min_deque and min_deque[0] < left:
            min_deque.popleft()
        if index >= lookback and max_deque and min_deque:
            out[index] = (highs[max_deque[0]], lows[min_deque[0]])
    return out


def _simulate(bars, *, entry_lookback, exit_lookback, ema_period, rt_cost,
              with_index=False):
    """Trade one cell over `bars`, returning the per-trade R list.

    This mirrors `scripts/backtest_trend.py::backtest` exactly, including the
    conservative resolution of a bar that both stops out and closes beyond the
    exit channel: the stop wins. Keeping the two in step matters, because a
    walk-forward that scores a different rule than the backtest measured is not
    a walk-forward of that rule.

    The indicators are precomputed as series rather than recomputed per bar.
    That is a performance change only: `_ema_series` and `_donchian_series`
    reproduce `trend_following.ema` and `trend_following.donchian` value for
    value, and `tests/test_b1_walkforward.py` asserts that against the originals.
    """
    closes = [b.close for b in bars]
    highs = [b.high for b in bars]
    lows = [b.low for b in bars]
    ema_values = _ema_series(closes, ema_period)
    entry_channel = _donchian_series(highs, lows, entry_lookback)
    exit_channel = _donchian_series(highs, lows, exit_lookback)

    trades = []
    index = WARMUP_BARS
    while index < len(bars):
        channel = entry_channel[index]
        if channel is None:
            index += 1
            continue
        upper, lower = channel
        close = closes[index]
        if close > upper:
            side, stop = "Buy", lower
        elif close < lower:
            side, stop = "Sell", upper
        else:
            index += 1
            continue
        ema_value = ema_values[index]
        filtered = (close > ema_value) if side == "Buy" else (close < ema_value)
        if not filtered:
            index += 1
            continue
        risk = abs(close - stop)
        if risk <= 0:
            index += 1
            continue
        cost_r = rt_cost / (risk / close)
        exit_index = None
        exit_price = None
        for forward in range(index + 1, len(bars)):
            bar = bars[forward]
            if side == "Buy":
                if bar.low <= stop:
                    exit_index, exit_price = forward, stop
                    break
                channel_out = exit_channel[forward]
                if channel_out is not None and bar.close < channel_out[1]:
                    exit_index, exit_price = forward, bar.close
                    break
            else:
                if bar.high >= stop:
                    exit_index, exit_price = forward, stop
                    break
                channel_out = exit_channel[forward]
                if channel_out is not None and bar.close > channel_out[0]:
                    exit_index, exit_price = forward, bar.close
                    break
        if exit_index is None:
            # Still open at the end of the window. Excluding it would flatter
            # the result by dropping the trade that never resolved.
            exit_index = len(bars) - 1
            exit_price = closes[-1]
        move = ((exit_price - close) if side == "Buy"
                else (close - exit_price))
        r = move / risk - cost_r
        trades.append((index, r) if with_index else r)
        index = exit_index + 1
    return trades


def aligned_block_returns(bars, *, rt_cost, blocks=10):
    """Per-block mean R for every grid cell, aligned to the same time blocks.

    This is the input `gates.pbo_cscv` requires. The alignment is by *bar index*
    rather than by trade count: block `b` covers bars
    `[n*b/blocks, n*(b+1)/blocks)`, and a trade belongs to the block its entry
    bar falls in. Bucketing by trade count instead would silently assume trades
    are uniformly distributed in time, which they are not — a trend follower
    clusters them in trending periods, and that clustering is exactly what a
    PBO is supposed to see.

    A block with no trades contributes 0.0, which is the honest value: the cell
    made nothing in that period. Dropping empty blocks would let a cell that
    traded only in its best period look consistent.
    """
    if blocks < 2:
        raise WalkForwardError("blocks must be at least 2")
    n = len(bars)
    edges = [n * i // blocks for i in range(blocks + 1)]

    def block_of(index):
        for b in range(blocks):
            if edges[b] <= index < edges[b + 1]:
                return b
        return blocks - 1

    cells = []
    for entry, exit_, ema in itertools.product(ENTRY_GRID, EXIT_GRID, EMA_GRID):
        pairs = _simulate(bars, entry_lookback=entry, exit_lookback=exit_,
                          ema_period=ema, rt_cost=rt_cost, with_index=True)
        buckets = [[] for _ in range(blocks)]
        for index, r in pairs:
            buckets[block_of(index)].append(r)
        cells.append(tuple(
            (sum(chunk, Decimal("0")) / Decimal(len(chunk))) if chunk
            else Decimal("0")
            for chunk in buckets))
    return tuple(cells)


def _mean(values):
    if not values:
        return Decimal("0")
    return sum(values, Decimal("0")) / Decimal(len(values))


def _choose_cell(train_bars, rt_cost):
    """Pick the train window's best cell by a rule fixed before the run.

    Highest mean net R wins. Ties break on the smallest entry lookback, then the
    smallest exit lookback, then the smallest EMA period — deterministic, so two
    runs on the same data choose the same cell. A cell with no trades cannot win,
    because a mean over zero trades is not a result.
    """
    best = None
    for entry, exit_, ema in itertools.product(ENTRY_GRID, EXIT_GRID, EMA_GRID):
        rs = _simulate(train_bars, entry_lookback=entry,
                       exit_lookback=exit_, ema_period=ema, rt_cost=rt_cost)
        if not rs:
            continue
        mean_r = _mean(rs)
        key = (mean_r, -entry, -exit_, -ema)
        if best is None or key > best[0]:
            best = (key, entry, exit_, ema, len(rs), mean_r)
    if best is None:
        return None
    _key, entry, exit_, ema, count, mean_r = best
    return entry, exit_, ema, count, mean_r


def run(bars, *, rt_cost, test_days=180, min_train_days=365, step_days=None):
    """Run the walk-forward and return `(folds, pooled_out_of_sample_rs)`.

    `test_days` defaults to 180 because the plan's floor is six months: a
    shorter test window on H4 holds too few trades for its total to mean
    anything. `min_train_days` defaults to a year for the same reason.
    """
    if not bars:
        raise WalkForwardError("bars must not be empty")
    if rt_cost < 0:
        raise WalkForwardError("rt_cost must not be negative")

    splits = anchored_splits(bars, test_days=test_days,
                             min_train_days=min_train_days,
                             step_days=step_days)
    verify_no_leakage(splits)

    folds = []
    pooled = []
    for split in splits:
        train_bars = split.train.with_warmup(bars, WARMUP_BARS)
        test_bars = split.test.with_warmup(bars, WARMUP_BARS)
        chosen = _choose_cell(train_bars, rt_cost)
        if chosen is None:
            # No cell traded in the train window. That is a real outcome and it
            # is recorded as a fold with zero trades rather than skipped, so the
            # fold count cannot be inflated by dropping the empty ones.
            folds.append(Fold(split.train.label, split.train.start,
                              split.train.end, split.test.start,
                              split.test.end,
                              Cell(0, 0, 0, 0, Decimal("0"), 0,
                                   Decimal("0"), Decimal("0"))))
            continue
        entry, exit_, ema, train_count, train_mean = chosen
        test_rs = _simulate(test_bars, entry_lookback=entry,
                            exit_lookback=exit_, ema_period=ema,
                            rt_cost=rt_cost)
        pooled.extend(test_rs)
        folds.append(Fold(
            split.train.label, split.train.start, split.train.end,
            split.test.start, split.test.end,
            Cell(entry, exit_, ema, train_count, train_mean, len(test_rs),
                 _mean(test_rs), sum(test_rs, Decimal("0")))))
    return tuple(folds), tuple(pooled)


def summarise(folds, pooled):
    """The numbers `gates.v4_walk_forward` needs, plus what a reader needs."""
    if not folds:
        raise WalkForwardError("no folds were evaluated")
    fold_totals = [f.chosen.test_total_r for f in folds]
    positive = sum(1 for total in fold_totals if total > 0)
    return {
        "folds": len(folds),
        "folds_with_trades": sum(1 for f in folds if f.chosen.test_trades > 0),
        "positive_folds": positive,
        "pooled_trades": len(pooled),
        "pooled_mean_r": _mean(pooled),
        "pooled_total_r": sum(pooled, Decimal("0")),
        "fold_totals": fold_totals,
        "distinct_cells": len({(f.chosen.entry_lookback,
                                f.chosen.exit_lookback,
                                f.chosen.ema_period) for f in folds}),
    }
