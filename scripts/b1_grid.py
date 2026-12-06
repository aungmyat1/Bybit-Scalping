"""B1 parameter grid: gives gate V3 a neighbourhood to inspect.

The grid is fixed here, before any result is seen: entry {40,55,70} x exit
{10,20,30} x EMA {150,200,250}. Every cell is recorded in the trial ledger so
the Deflated Sharpe counts all of them, not just the base cell.

Usage:
    python scripts/b1_grid.py --data data/BTCUSDT_240m_bars.csv
"""
from __future__ import annotations

import argparse
import itertools
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from bybit_ai_exec import b1_walkforward as W  # noqa: E402
from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.gates import v3_plateau  # noqa: E402
from bybit_ai_exec.ledger import Ledger, Trial  # noqa: E402
from bybit_ai_exec.runcache import (  # noqa: E402
    RunCache,
    cache_key,
    code_version,
    trades_from_json,
    window_digest,
)
from backtest_trend import summarise  # noqa: E402
from stop_distribution import load_bars  # noqa: E402
from bybit_ai_exec.edgelab.descriptive import describe  # noqa: E402
from bybit_ai_exec.edgelab.stage_config import load_config as stage_config  # noqa: E402

ENTRY = (40, 55, 70)
EXIT = (10, 20, 30)
EMA = (150, 200, 250)
BASE = (55, 20, 200)


def _sha256_file(path):
    """Content hash of the bars file, for the trial key (T-E1)."""
    import hashlib
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


# The cache stores JSON, so the Decimal fields of a `summarise()` result are
# written as strings and read back as Decimal. Round-tripping through float
# would change the last digit of a mean R, and a cached result that differs from
# a fresh one is not a cache, it is a second implementation.
_DECIMAL_FIELDS = ("mean_r", "stdev_r", "sharpe_r", "win_rate", "median_stop_frac",
                   "long_r", "short_r")


def _stats_to_json(stats):
    out = dict(stats)
    for name in _DECIMAL_FIELDS:
        if out.get(name) is not None:
            out[name] = str(out[name])
    return out


def _stats_from_json(stats):
    out = dict(stats)
    for name in _DECIMAL_FIELDS:
        if out.get(name) is not None:
            out[name] = Decimal(out[name])
    return out


def _summarise_records(records):
    """`backtest_trend.summarise` over canonical per-trade records.

    The grid caches the **records**, not the summary (Checker check 8), so a
    second consumer — the walk-forward, the PBO, the report — can reuse the same
    computation instead of re-simulating it. The summary is derived here, from
    the records, so there is exactly one definition of each statistic.
    """
    if not records:
        return None
    return summarise([{"r": row["r"], "side": row["side"],
                       "stop_frac": row["stop_frac"],
                       "bars_held": row["bars_held"],
                       "entry_utc": row["entry_utc"]} for row in records])


def simulate_cell(bars, cell, rt, *, cache=None, data_sha256=None,
                  window_sha256=None, consumer="grid"):
    """Simulate one grid cell through the reference engine's scan origin.

    The grid must reproduce `backtest_trend.backtest` trade for trade, and that
    engine starts at `max(entry_lookback, ema_period) + 10` and never enters on
    the final bar. `_simulate`'s defaults are `WARMUP_BARS` = 210 and a final-bar
    entry, which is the walk-forward's behaviour, so both are passed explicitly
    here. Both are part of the cache key, so a cell simulated one way cannot be
    served to a caller asking for the other (Checker round 3, criterion 9).
    """
    entry, exit_, ema = cell
    return W._simulate(
        bars, entry_lookback=entry, exit_lookback=exit_, ema_period=ema,
        rt_cost=rt, records=True, consumer=consumer, cache=cache,
        data_sha256=data_sha256, window_sha256=window_sha256,
        scan_origin=W.reference_scan_origin(entry, ema),
        final_bar_entry=False,
        on_evaluation=lambda *_args: None)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=str(ROOT / "data" / "BTCUSDT_240m_bars.csv"))
    parser.add_argument("--out", default=str(ROOT / "docs" / "evidence" / "B1_GRID.md"))
    parser.add_argument("--ledger", default=str(ROOT / "docs" / "evidence" / "trials.jsonl"))
    parser.add_argument("--cache-dir", default=str(ROOT / "var" / "runcache"))
    parser.add_argument("--no-cache", action="store_true")
    args = parser.parse_args()

    bars = load_bars(args.data)
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    ledger = Ledger(args.ledger)
    stem = Path(args.data).stem
    # T-E1: the trial key carries the data content hash, not just the file
    # stem, so a refreshed CSV with the same name is a different trial.
    data_sha = _sha256_file(args.data)
    # T-E3: a cell already simulated for this data, code and cost model is
    # reused, and a cell already recorded is not appended again. The ledger is
    # append-only and the cache is a memo, so neither can rewrite the other.
    cache = RunCache(args.cache_dir, enabled=not args.no_cache)
    # The window digest identifies the bars this run will actually read. The
    # data hash alone identified the file, so a different slice of the same file
    # could collide (Checker check 9).
    window_sha = window_digest(bars)
    recorded = ledger.identities()
    rows, neighbours, described = [], [], []
    for entry, exit_, ema in itertools.product(ENTRY, EXIT, EMA):
        params = (("ema_period", str(ema)), ("entry_lookback", str(entry)),
                  ("exit_lookback", str(exit_)))
        # One simulation path for every consumer. `_simulate` owns the cache key
        # and stores canonical per-trade records, so the entry this writes is the
        # same one the walk-forward, the PBO and the report read (Checker
        # check 8). Building a second key here is how the two drifted apart.
        # `simulate_cell` supplies the reference engine's scan origin, which is
        # what makes the grid match HEAD trade for trade (criterion 9).
        records = simulate_cell(bars, (entry, exit_, ema), rt, cache=cache,
                                data_sha256=data_sha,
                                window_sha256=window_sha)
        stats = _summarise_records(records)
        if stats is None:
            continue
        trial = Trial(
            dataset_id=stem, spec_sha256="b1-trend-following-v1",
            cost_model_version="costs-v1", rule="trend_following",
            params=params, setups=stats["count"], expectancy_r=stats["mean_r"],
            sharpe_r=stats["sharpe_r"], data_sha256=data_sha,
            note="b1_grid")
        if ledger.identity_of(trial) not in recorded:
            ledger.append(trial)
            recorded.add(ledger.identity_of(trial))
        rows.append((entry, exit_, ema, stats))
        described.append((entry, exit_, ema, describe(
            stage_config(), [row["r"] for row in records])))
        if (entry, exit_, ema) != BASE:
            neighbours.append(stats["mean_r"])
        print(entry, exit_, ema, stats["count"], f"{stats['mean_r']:+.3f}", flush=True)

    verdict = v3_plateau(neighbours)
    lines = ["# B1 parameter grid", "",
             "Generated by `scripts/b1_grid.py`. Grid fixed before running.", "",
             f"Data: `{Path(args.data).name}`. Base cell: entry 55 / exit 20 / EMA 200.", "",
             "| Entry | Exit | EMA | Trades | Mean net R | Win rate |",
             "|---:|---:|---:|---:|---:|---:|"]
    for entry, exit_, ema, st in rows:
        mark = " (base)" if (entry, exit_, ema) == BASE else ""
        lines.append(f"| {entry}{mark} | {exit_} | {ema} | {st['count']} | "
                     f"{st['mean_r']:+.3f}R | {st['win_rate'] * 100:.1f}% |")
    lines += ["", f"**V3: {verdict.verdict.value}** - {verdict.detail}", ""]
    # OD-c (D39): descriptive metrics. They set no gate, label or rank.
    lines += ["## Descriptive metrics (D39, OD-c; not gates)", "",
              "| Entry | Exit | EMA | Profit factor | MC drawdown p95 (R) |",
              "|---:|---:|---:|---:|---:|"]
    for entry, exit_, ema, metrics in described:
        pf = metrics.get("profit_factor")
        dd = metrics.get("monte_carlo_drawdown")
        lines.append(f"| {entry} | {exit_} | {ema} | "
                     f"{'n/a' if pf is None else f'{pf:.2f}'} | "
                     f"{'n/a' if dd is None else f'{dd:.2f}'} |")
    lines += ["", "Walk-forward efficiency needs in- and out-of-sample splits; "
              "the grid has none, so it is reported by the walk-forward only.", ""]
    Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"V3: {verdict.verdict.value} - {verdict.detail}")
    # T-E3/AM-1: report the cache usage so a warm run is visibly a warm run, and
    # report the two counts apart. `accesses` is what this invocation asked the
    # cache for; `campaign trials` is the ledger's identity count, which is the
    # only number a deflation may use. A five-cell view of a 27-cell search asks
    # the cache about five keys and must still deflate against 27.
    stats = cache.stats()
    search = ledger.trial_count(rule="trend_following")
    print(f"cache: {stats['hits']} hit(s), {stats['misses']} miss(es) on "
          f"{stats['search_size']} cache access(es) in this invocation")
    print(f"search history: {search} distinct trend trials in the ledger "
          f"(declared grid {stats['declared_search_size']}). A deflation uses "
          "the ledger count, never the cache access count.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
