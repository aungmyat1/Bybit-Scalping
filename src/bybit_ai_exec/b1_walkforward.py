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

import hashlib
import itertools
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from bybit_ai_exec.strategy.trend_following import (  # noqa: F401
    EMA_PERIOD,
    ENTRY_LOOKBACK,
    EXIT_LOOKBACK,
)
from bybit_ai_exec.walkforward import anchored_splits, verify_no_leakage


class WalkForwardError(ValueError):
    """A walk-forward that cannot be evaluated honestly."""


# The spec and cost model a cell evaluation is recorded against. Named here so
# the CLI and the proposal generator cannot drift apart in what they claim the
# row belongs to; both `scripts/backtest_trend.py` and `scripts/b1_grid.py`
# record the same pair.
SPEC_SHA256 = "b1-trend-following-v1"
COST_MODEL_VERSION = "costs-v1"

# The tracked trial ledger. Used only as the default `LedgerSink` path of
# `cell_evaluation_row`; the appending CLI passes its own `--ledger` and the
# proposal generator passes a sink that refuses this path.
REAL_LEDGER = Path(__file__).resolve().parents[2] / "docs" / "evidence" / "trials.jsonl"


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


def reference_scan_origin(entry_lookback, ema_period):
    """The first bar index `scripts/backtest_trend.py::backtest` scans.

    The reference engine starts at `max(entry_lookback, ema_period) + 10`. That
    equals `WARMUP_BARS` = 210 for every cell whose EMA period is 200 — all nine
    of them, not just the base cell (55/20/200) — and differs for the EMA 150
    and 250 cells. A caller that must reproduce the reference engine for a
    non-default cell passes this as `_simulate(scan_origin=...)`; the
    walk-forward keeps `WARMUP_BARS`, because its warm-up is a property of the
    fold, not of the cell.
    """
    return max(int(entry_lookback), int(ema_period)) + 10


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


# --------------------------------------------------------------------------
# T-E2: indicator cache
#
# The 27 grid cells share three EMA periods and six Donchian lookbacks, and the
# walk-forward re-simulates all 27 cells on every anchored train window. Without
# a cache each cell recomputes its series from scratch, so the same EMA(200) is
# built 9 times per window and 9 times per fold.
#
# The cache is keyed by the *content* of the input series, not by object
# identity, because a walk-forward window is a fresh list every fold. Two
# windows with the same closes must produce the same EMA, and two windows with
# different closes must not share one. Hashing the closes is the only key that
# guarantees both.
#
# The card's warning is the reason the key includes the whole input: an EMA on a
# window that starts at the window's warm-up is NOT the full-history EMA, so a
# full-series cache cannot be sliced. Keying on the exact input makes that
# mistake impossible rather than merely discouraged.
# --------------------------------------------------------------------------

_INDICATOR_CACHE: dict = {}
_INDICATOR_CACHE_HITS = [0]
_INDICATOR_CACHE_MISSES = [0]


# A series longer than this is not cached *by default*. The causality attacks
# call the signal on a fresh prefix for every sampled bar, so each call is a
# guaranteed miss; hashing a 14,000-element prefix to discover that made the
# EdgeLab report 7x slower (42 s -> 324 s, measured).
#
# The Checker's finding was that this guard also disabled caching for the full
# H4 history (13,999 bars), which is exactly the series the grid and the
# walk-forward reuse. The guard is therefore a *caller* choice, not a global
# ceiling: `_cacheable()` takes the limit as an argument, and the workloads that
# reuse long series pass `cache_long_series=True`. The causality attacks keep
# the default and stay fast.
CACHE_MAX_SERIES = 4000

# The limit used when a caller opts into caching long series. Above the largest
# dataset in the repo (BTC H4, 13,999 bars) with room for a refreshed file.
CACHE_MAX_SERIES_LONG = 100_000


def _series_key(values, *extra):
    """A content key for a numeric series plus the parameters that shape it."""
    digest = hashlib.sha256()
    for value in values:
        digest.update(str(value).encode("ascii"))
        digest.update(b",")
    digest.update(repr(extra).encode("ascii"))
    return digest.hexdigest()


def _window_digest(bars):
    """`runcache.window_digest(bars)`, imported lazily to avoid a cycle."""
    from bybit_ai_exec.runcache import window_digest

    return window_digest(bars)


_CODE_VERSIONS: dict = {}


def _code_version(root):
    """`runcache.code_version(root)`, memoised for the process.

    It hashes four source files, and `_simulate` is called 27 times per fold.
    The memo is keyed by the root path only, so a test that edits a source file
    must call `clear_code_version()`; the test suite does.
    """
    from bybit_ai_exec.runcache import code_version

    key = str(root)
    cached = _CODE_VERSIONS.get(key)
    if cached is None:
        cached = code_version(root)
        _CODE_VERSIONS[key] = cached
    return cached


def clear_code_version():
    """Drop the memoised code version. Tests use it after editing a source file."""
    _CODE_VERSIONS.clear()


def _cacheable(values, *, long_series=False):
    """Whether a series is worth caching.

    Short series are the ones that repeat (a walk-forward window, a grid cell's
    slice). Long series are usually one-shot prefixes from the causality
    attacks, where the hash costs more than the recompute — unless the caller
    says it is reusing a full history, which is what the grid and the
    walk-forward do.
    """
    limit = CACHE_MAX_SERIES_LONG if long_series else CACHE_MAX_SERIES
    return len(values) <= limit


def cache_stats():
    """(hits, misses) since import. For tests and the timing report."""
    return _INDICATOR_CACHE_HITS[0], _INDICATOR_CACHE_MISSES[0]


def clear_cache():
    """Empty the indicator cache. Tests use this to measure a cold run."""
    _INDICATOR_CACHE.clear()
    _INDICATOR_CACHE_HITS[0] = 0
    _INDICATOR_CACHE_MISSES[0] = 0


def _ema_series(closes, period, *, long_series=False):
    """The EMA at every index, seeded with the first close.

    Precomputed once per cell instead of recomputed per bar. `scan` calls
    `ema()` over the whole history on every bar, which is O(n^2) per cell and
    made a 27-cell walk-forward take tens of minutes. The recurrence here is the
    same one `trend_following.ema` uses, so the values are identical; only the
    cost changes.
    """
    if not _cacheable(closes, long_series=long_series):
        _INDICATOR_CACHE_MISSES[0] += 1
        return _ema_series_uncached(closes, period)
    key = ("ema", _series_key(closes, period))
    cached = _INDICATOR_CACHE.get(key)
    if cached is not None:
        _INDICATOR_CACHE_HITS[0] += 1
        return cached
    _INDICATOR_CACHE_MISSES[0] += 1
    out = _ema_series_uncached(closes, period)
    _INDICATOR_CACHE[key] = out
    return out


def _ema_series_uncached(closes, period):
    """The EMA recurrence, with no cache. The single definition of the value."""
    alpha = Decimal(2) / (Decimal(period) + Decimal(1))
    out = []
    current = None
    for close in closes:
        current = close if current is None else alpha * close + (Decimal(1) - alpha) * current
        out.append(current)
    return out


def _donchian_series(highs, lows, lookback, *, long_series=False):
    """The (upper, lower) channel at every index, excluding that index's bar.

    Same definition as `trend_following.donchian`: the range *before* the bar
    being tested. Returns None where there is not yet enough history.

    Implemented with monotonic deques so the whole series is O(n) rather than
    O(n * lookback). The naive version made a 27-cell walk-forward take tens of
    minutes; the values are identical, which
    `tests/test_b1_walkforward.py` asserts against `trend_following.donchian`.
    """
    from collections import deque

    if not _cacheable(highs, long_series=long_series):
        _INDICATOR_CACHE_MISSES[0] += 1
        return _donchian_series_uncached(highs, lows, lookback)
    key = ("donchian", _series_key(highs, lookback),
           _series_key(lows, lookback))
    cached = _INDICATOR_CACHE.get(key)
    if cached is not None:
        _INDICATOR_CACHE_HITS[0] += 1
        return cached
    _INDICATOR_CACHE_MISSES[0] += 1
    out = _donchian_series_uncached(highs, lows, lookback)
    _INDICATOR_CACHE[key] = out
    return out


def _donchian_series_uncached(highs, lows, lookback):
    """The Donchian deque sweep, with no cache. The single definition."""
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
              with_index=False, cache=None, data_sha256=None,
              window_sha256=None, records=False, consumer="walkforward",
              scan_origin=None, final_bar_entry=True, on_evaluation=None,
              non_trial=None):
    """Trade one cell over `bars`, returning the per-trade R list.

    This mirrors `scripts/backtest_trend.py::backtest` exactly, including the
    conservative resolution of a bar that both stops out and closes beyond the
    exit channel: the stop wins. Keeping the two in step matters, because a
    walk-forward that scores a different rule than the backtest measured is not
    a walk-forward of that rule.

    `scan_origin` is the first bar index this call may enter on. It defaults to
    `WARMUP_BARS`, which is the walk-forward's fixed warm-up. `backtest_trend.
    backtest` starts at `max(entry_lookback, ema_period) + 10`, which equals
    `WARMUP_BARS` for every EMA 200 cell — all nine of them — and differs for
    the EMA 150 and 250 cells, so a caller that reproduces the reference engine
    for a non-default cell must pass that origin explicitly. The grid does; the
    walk-forward and the PBO keep the default. The resolved origin is part of
    the cache key, so two origins cannot share an entry.

    `final_bar_entry` says whether the last bar may be an entry. The reference
    engine's loop is `while index < len(bars) - 1`, so it never enters on the
    final bar; the walk-forward's loop is `while index < len(bars)`, so it does.
    The grid passes `False` to match the reference engine trade for trade. It is
    part of the cache key, because it changes the trade list.

    The indicators are precomputed as series rather than recomputed per bar.
    That is a performance change only: `_ema_series` and `_donchian_series`
    reproduce `trend_following.ema` and `trend_following.donchian` value for
    value, and `tests/test_b1_walkforward.py` asserts that against the originals.

    `window_sha256` is the digest of the bars in `bars` and is **required**
    whenever the cache is used. The caller computes it once per window; asking
    for it here would rehash a multi-thousand-bar slice 27 times per fold. A
    caller that forgets it gets an error rather than a key that collides across
    windows, which was the Checker's check 9 failure.

    `records=True` returns the canonical per-trade records instead of bare R
    values. It is an output projection, not a different simulation, so it is
    deliberately **not** part of the cache key: a value-only call and a records
    call for the same window, cell and cost are the same computation and share
    one entry (Checker check 8).
    """
    from bybit_ai_exec.accounting import require_accounting
    require_accounting("b1_walkforward._simulate", on_evaluation,
                       non_trial=non_trial)
    if on_evaluation is not None:
        on_evaluation(entry_lookback, exit_lookback, ema_period)

    # OD-3 seal (D39): B1 research never simulates on a sealed bar.
    from bybit_ai_exec.seal import refuse_sealed
    refuse_sealed(bars, context="B1 research simulation")
    key = None
    origin = WARMUP_BARS if scan_origin is None else int(scan_origin)
    last_entry = len(bars) - 1 if final_bar_entry else len(bars) - 2
    if cache is not None and data_sha256:
        from bybit_ai_exec.runcache import cache_key
        from pathlib import Path as _Path

        if not window_sha256:
            raise WalkForwardError(
                "the result cache requires window_sha256: the outer dataset "
                "hash cannot distinguish two windows of the same file")
        key = cache_key(
            data_sha256=data_sha256,
            window_sha256=window_sha256,
            code_sha256=_code_version(_Path(__file__).resolve().parents[2]),
            params={"entry_lookback": entry_lookback,
                    "exit_lookback": exit_lookback,
                    "ema_period": ema_period,
                    "rt_cost": str(rt_cost),
                    "warmup_bars": origin,
                    "final_bar_entry": final_bar_entry},
            cost_model_version="costs-v1")
        payload = cache.get(key, consumer=consumer)
        if payload is not None:
            from bybit_ai_exec.runcache import trades_from_json

            return _project(trades_from_json(payload["trades"]),
                            records=records, with_index=with_index)

    closes = [b.close for b in bars]
    highs = [b.high for b in bars]
    lows = [b.low for b in bars]
    # `long_series=True`: this is the workload that reuses a full history
    # across 27 cells and every fold, which is what the cache is for.
    ema_values = _ema_series(closes, ema_period, long_series=True)
    entry_channel = _donchian_series(highs, lows, entry_lookback,
                                     long_series=True)
    exit_channel = _donchian_series(highs, lows, exit_lookback,
                                    long_series=True)

    trades = []
    index = origin
    while index <= last_entry:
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
        gross_r = move / risk
        r = gross_r - cost_r
        # Always the canonical record, whatever the caller asked for. The
        # caller-visible shape is a projection of this, so one cache entry
        # serves every consumer (Checker check 8).
        #
        # `gross_r` and `cost_r` are both recorded so a cost stress (T-I8) can
        # recompute R at a multiplier without re-simulating or re-deriving the
        # cost basis. At multiplier 1.0 stressed_r == r exactly, so this is a
        # pure addition to the record, not a change of the result.
        trades.append({
            "side": side, "r": r, "stop_frac": risk / close,
            "bars_held": exit_index - index,
            "entry_utc": bars[index].open_utc,
            "exit_utc": bars[exit_index].open_utc,
            "entry_index": index, "exit_index": exit_index,
            "entry": close, "stop": stop, "exit_price": exit_price,
            "risk": risk, "cost_r": cost_r, "gross_r": gross_r,
        })
        index = exit_index + 1
    if key is not None:
        from bybit_ai_exec.runcache import trades_to_json

        # Canonical per-trade records, always. A value-only caller's result is a
        # projection of the same records, so a records caller for the same
        # window, cell and cost reuses this computation instead of repeating it
        # (Checker check 8: "summaries are derived from those records").
        cache.put(key, {"trades": trades_to_json(trades)}, consumer=consumer)
    return _project(trades, records=records, with_index=with_index)


def _project(trades, *, records=False, with_index=False):
    """Project canonical trade records into the shape the caller asked for.

    The records are the canonical form: dicts with Decimal R, prices and UTC
    stamps. `with_index=True` and the default value-only shape are views of the
    same records, which is what lets one cache entry serve the grid, the
    walk-forward, the PBO and the report.
    """
    if records:
        return trades
    if with_index:
        return [(row["entry_index"], row["r"]) for row in trades]
    return [row["r"] for row in trades]


def aligned_block_returns(bars, *, rt_cost, blocks=10, cache=None,
                          data_sha256=None, window_sha256=None,
                          on_pbo_evaluation=None):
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
    from bybit_ai_exec.accounting import require_accounting
    require_accounting("b1_walkforward.aligned_block_returns",
                       on_pbo_evaluation)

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
                          cache=cache, data_sha256=data_sha256,
                          window_sha256=window_sha256, consumer="pbo",
                          ema_period=ema, rt_cost=rt_cost, with_index=True,
                          on_evaluation=lambda *_args: None)
        buckets = [[] for _ in range(blocks)]
        for index, r in pairs:
            buckets[block_of(index)].append(r)
        block_means = tuple(
            (sum(chunk, Decimal("0")) / Decimal(len(chunk))) if chunk
            else Decimal("0")
            for chunk in buckets)
        cells.append(block_means)
        if on_pbo_evaluation is not None:
            # B-2: the PBO is a second full pass over the same 27 cells, so its
            # evaluations are trials too. The hook is reporting only; it is not
            # consulted and cannot change a block mean.
            # The row's `expectancy_r` must describe the recorded trade
            # population, not the block means: a block mean sets empty blocks to
            # zero and averages blocks equally, which is a different quantity.
            # The block statistics travel separately so neither is mislabelled.
            trade_rs = tuple(r for _index, r in pairs)
            on_pbo_evaluation(entry, exit_, ema, len(pairs), block_means,
                              trade_rs=trade_rs)
    return tuple(cells)


def stressed_r(trade, multiplier):
    """Per-trade R recomputed at `multiplier` times the round-trip cost.

    T-I8. The V2 gate is defined as "mean R above 0 at 1.5x costs, bootstrap
    lower bound above 0". The gate itself cannot apply the multiplier because
    it receives only the finished mean and bound; applying a multiplier to a
    mean is not the same as recomputing each trade and re-averaging, and only
    the second is what the gate means.

    The recomputation is exact and needs no re-simulation: the record carries
    `gross_r` and `cost_r`, so the stressed value is
    `gross_r - multiplier * cost_r`.

    At `multiplier == 1` this must return exactly the recorded `r`, so a caller
    that stresses at 1.0 cannot change a result. That identity is asserted by
    the test suite rather than assumed.
    """
    mult = Decimal(str(multiplier))
    if mult < 1:
        raise WalkForwardError("cost multiplier must be at least 1")
    missing = [k for k in ("gross_r", "cost_r", "r") if k not in trade]
    if missing:
        raise WalkForwardError(
            f"trade record cannot be cost-stressed: missing {missing}")
    return trade["gross_r"] - mult * trade["cost_r"]


def _mean(values):
    if not values:
        return Decimal("0")
    return sum(values, Decimal("0")) / Decimal(len(values))


def _choose_cell(train_bars, rt_cost, *, cache=None, data_sha256=None,
                 window_sha256=None, on_evaluation=None):
    """Pick the train window's best cell by a rule fixed before the run.

    Highest mean net R wins. Ties break on the smallest entry lookback, then the
    smallest exit lookback, then the smallest EMA period — deterministic, so two
    runs on the same data choose the same cell. A cell with no trades cannot win,
    because a mean over zero trades is not a result.

    `on_evaluation` (T-I7) is an accounting hook: called once per *tried* cell
    with the numbers the selection rule saw, before the comparison. It is
    reporting only and cannot influence the choice: it returns nothing, and the
    selection key is computed from `_simulate`'s output alone. With the default
    `None` the evaluation loop is unchanged, so a caller that omits the hook
    evaluates exactly the cells it evaluated before.
    """
    from bybit_ai_exec.accounting import require_accounting
    require_accounting("b1_walkforward._choose_cell", on_evaluation)

    best = None
    for entry, exit_, ema in itertools.product(ENTRY_GRID, EXIT_GRID, EMA_GRID):
        rs = _simulate(train_bars, entry_lookback=entry,
                       exit_lookback=exit_, ema_period=ema, rt_cost=rt_cost,
                       cache=cache, data_sha256=data_sha256,
                       window_sha256=window_sha256,
                       on_evaluation=(lambda *_args: None))
        if not rs:
            if on_evaluation is not None:
                on_evaluation(entry, exit_, ema, 0, None, series=())
            continue
        mean_r = _mean(rs)
        key = (mean_r, -entry, -exit_, -ema)
        if on_evaluation is not None:
            # `series` is the cell's own per-trade R, so a receiver that wants
            # to record a Sharpe can compute one instead of substituting the
            # mean. Passing it adds nothing to the selection key.
            on_evaluation(entry, exit_, ema, len(rs), mean_r, series=tuple(rs))
        if best is None or key > best[0]:
            best = (key, entry, exit_, ema, len(rs), mean_r)
    if best is None:
        return None
    _key, entry, exit_, ema, count, mean_r = best
    return entry, exit_, ema, count, mean_r


def _fold_hook(on_cell_evaluation, split, train_sha):
    """Bind a fold's identity into the cell-evaluation hook.

    The caller of `run` wants one record per (fold, cell). The hook it supplies
    knows only the cell numbers, so the fold's label, its train window and the
    train-window digest are bound here. Nothing about the evaluation changes;
    this is argument plumbing for the reporting record.
    """
    def hook(entry, exit_, ema, trades, mean_r, *, series=()):
        on_cell_evaluation(entry, exit_, ema, trades, mean_r, series=series,
                           fold_label=split.train.label,
                           train_start=split.train.start,
                           train_end=split.train.end,
                           train_window_sha256=train_sha)
    return hook


def cell_evaluation_row(*, entry, exit_, ema, trades, mean_r, series=(),
                         fold_label, train_start, train_end,
                         train_window_sha256, dataset_id, data_sha256,
                         symbol_label="BTCUSDT", spec_sha256=SPEC_SHA256,
                         cost_model_version="costs-v1",
                         rule="trend_following", sink=None):
    """One ledger row for one (fold, cell) evaluation.

    Shared by the walk-forward CLI (B-2, caller-selected ledger) and
    `scripts/propose_f5b.py` (B-6, proposal file) so the two emit *identical*
    rows for the same evaluation. If they differed, the proposal would not be a
    faithful preview of what the recording CLI writes.

    The Sharpe comes from the cell's own trade series or is null when the cell
    did not trade. Deriving it from the mean would be the category error the
    ledger docstring warns about: mean R and Sharpe differ by the return
    volatility, which varies across candidates.
    """
    from bybit_ai_exec.accounting import LedgerSink
    from bybit_ai_exec.report import trade_moments

    moments = trade_moments(list(series)) if series else None
    sharpe = None if moments is None else moments["sharpe"]
    sink = sink or LedgerSink(REAL_LEDGER)
    return sink.row(
        dataset_id=dataset_id,
        spec_sha256=spec_sha256,
        cost_model_version=cost_model_version,
        rule=rule,
        params=(
            ("ema_period", str(ema)),
            ("entry_lookback", str(entry)),
            ("exit_lookback", str(exit_)),
            ("fold", str(fold_label)),
        ),
        setups=int(trades),
        expectancy_r=(mean_r if mean_r is not None else Decimal("0")),
        sharpe_r=sharpe,
        data_sha256=data_sha256,
        note=(f"{symbol_label} cell evaluated on {fold_label} train window "
              f"{train_start:%Y-%m-%d}..{train_end:%Y-%m-%d}; train window "
              f"sha256 {train_window_sha256[:16]}; selector train-window "
              f"evaluation, not a test-window result"),
    )


def run(bars, *, rt_cost, test_days=180, min_train_days=365, step_days=None,
        cache=None, data_sha256=None, on_cell_evaluation=None):
    """Run the walk-forward and return `(folds, pooled_out_of_sample_rs)`.

    `test_days` defaults to 180 because the plan's floor is six months: a
    shorter test window on H4 holds too few trades for its total to mean
    anything. `min_train_days` defaults to a year for the same reason.

    Each fold's train and test slices get their **own** window digest, computed
    once and passed down to all 27 cells. That is the Checker's check 9 fix:
    with only the outer dataset hash in the key, the train window of fold 1 and
    the train window of fold 2 shared a key, and a cached run returned 180
    pooled trades where a fresh run returned 125.
    """
    from bybit_ai_exec.accounting import require_accounting
    require_accounting("b1_walkforward.run", on_cell_evaluation)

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
        train_sha = _window_digest(train_bars)
        test_sha = _window_digest(test_bars)
        chosen = _choose_cell(train_bars, rt_cost, cache=cache,
                              data_sha256=data_sha256,
                              window_sha256=train_sha,
                              on_evaluation=(None if on_cell_evaluation is None
                                             else _fold_hook(on_cell_evaluation,
                                                             split, train_sha)))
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
                            cache=cache, data_sha256=data_sha256,
                            window_sha256=test_sha,
                            exit_lookback=exit_, ema_period=ema,
                            rt_cost=rt_cost,
                            on_evaluation=lambda *_args: None)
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
