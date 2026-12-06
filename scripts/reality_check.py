"""Multiple-testing correction for a variant sweep.

A 27-cell sweep will always produce a positive best cell, even when every cell
has zero true edge. This script answers the question the sweep cannot: is the
best cell better than what chance produces from 27 tries?

Method: White's Reality Check via bootstrap. Resample the per-trade R series
with replacement, recompute every cell's mean, and record the maximum. The
p-value is the share of resamples whose maximum exceeds the observed maximum.

This is a permutation-style test, not a full White's Reality Check with
studentisation, and it is stated as such. It is enough to answer "is the best
cell distinguishable from luck".
"""
from __future__ import annotations

from bybit_ai_exec.accounting import (  # noqa: E402
    NonTrial,
    LedgerSink,
    non_trial_header,
    population_sha256,
    sweep_rows,
)
import argparse
import json
import random
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from calibrate_opening_range import (  # noqa: E402
    DEFAULT_DATA,
    PAIRS,
    TARGETS,
    load_bars,
    split_sessions,
)
from calibrate_opening_range import evaluate_session  # noqa: E402

WINDOWS = {"asian_00": 0, "london_08": 8, "ny_overlap_13": 13}
RANGES = (1, 2, 4)
ATR_PERIOD = 14
RESAMPLES = 2000


def collect(data_dir, pairs=PAIRS):
    """Return {cell_key: [R per setup]} for every window/range/target cell."""
    cells = {}
    for window_name, hour in WINDOWS.items():
        for range_bars in RANGES:
            per_target = {str(t): [] for t in TARGETS}
            for pair in pairs:
                path = Path(data_dir) / f"{pair}_m15_bars.csv"
                if not path.is_file():
                    continue
                bars = load_bars(path)
                sessions = split_sessions(bars, start_hour=hour)
                index_of = {id(b): i for i, b in enumerate(bars)}
                for session in sessions:
                    first = index_of.get(id(session[0]), 0)
                    warmup = bars[max(0, first - ATR_PERIOD * 4):first]
                    outcome, detail, mfe = evaluate_session(
                        session, warmup, range_bars=range_bars)
                    if mfe is None:
                        continue
                    for target in TARGETS:
                        # R for this target: +target if reached, else -1.
                        per_target[str(target)].append(
                            float(target) if mfe >= target else -1.0)
            for target, values in per_target.items():
                cells[f"{window_name}|{range_bars}|{target}"] = values
    return cells


def reality_check(cells, resamples=RESAMPLES, seed=20261130):
    """Bootstrap the maximum mean across cells and compare to the observed max."""
    keys = [k for k, v in cells.items() if len(v) >= 10]
    if not keys:
        return {"error": "no cell has at least 10 setups"}
    observed = {k: sum(cells[k]) / len(cells[k]) for k in keys}
    best_key = max(observed, key=observed.get)
    best_value = observed[best_key]

    rng = random.Random(seed)
    exceed = 0
    maxima = []
    for _ in range(resamples):
        maxima.append(max(
            sum(rng.choice(cells[k]) for _ in cells[k]) / len(cells[k])
            for k in keys
        ))
    for value in maxima:
        if value >= best_value:
            exceed += 1
    maxima.sort()
    return {
        "cells": len(keys),
        "best_cell": best_key,
        "best_expectancy_r": round(best_value, 4),
        "best_setups": len(cells[best_key]),
        "p_value": round(exceed / resamples, 4),
        "null_max_median": round(maxima[len(maxima) // 2], 4),
        "null_max_p95": round(maxima[int(len(maxima) * 0.95)], 4),
        "resamples": resamples,
    }


def render(result):
    if "error" in result:
        return f"# Reality check\n\n{result['error']}\n"
    lines = [
        "# Reality check on the variant sweep",
        "",
        "A 27-cell sweep always produces a positive best cell. This asks whether",
        "the best cell beats what chance produces from the same number of tries.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Cells tested | {result['cells']} |",
        f"| Best cell | `{result['best_cell']}` |",
        f"| Best expectancy | {result['best_expectancy_r']:+.4f}R |",
        f"| Setups in best cell | {result['best_setups']} |",
        f"| Bootstrap resamples | {result['resamples']} |",
        f"| Median null maximum | {result['null_max_median']:+.4f}R |",
        f"| 95th pct null maximum | {result['null_max_p95']:+.4f}R |",
        f"| **p-value** | **{result['p_value']:.4f}** |",
        "",
    ]
    if result["p_value"] > 0.05:
        lines += [
            "**Not significant.** The best cell is within what chance produces",
            "from this many tries. It is not evidence of an edge.",
        ]
    else:
        lines += [
            "**Significant at 5%.** The best cell exceeds the chance maximum.",
            "That is necessary but not sufficient: it still needs out-of-sample",
            "confirmation on data not used for the sweep.",
        ]
    lines += [
        "",
        "## Method and limits",
        "",
        "- Bootstrap resampling of per-trade R with replacement, 2000 draws.",
        "- The statistic is the maximum mean across cells, compared to the",
        "  observed maximum. This is a permutation-style Reality Check, not a",
        "  studentised White's Reality Check.",
        "- Cells with fewer than 10 setups are excluded.",
        "- Gross of costs. Net results would be lower.",
        "- The resample assumes trades are independent, which they are not",
        "  within a session; the p-value is therefore optimistic.",
        "",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=str(DEFAULT_DATA))
    parser.add_argument("--json", default="")
    parser.add_argument("--resamples", type=int, default=RESAMPLES)
    parser.add_argument("--ledger",
                        default=str(ROOT / "docs" / "evidence" / "trials.jsonl"),
                        help="the append-only trial ledger each scanned cell is "
                             "recorded to (B-2)")
    parser.add_argument("--no-ledger", action="store_true",
                        help="score without recording; prints NON_TRIAL with "
                             "the reason")
    args = parser.parse_args()

    # B-8: validate the output path before loading or evaluating any data.
    sink = None
    if not args.no_ledger:
        sink = LedgerSink(args.ledger)
        sink.refuse_under_test(why="pass --ledger with a temporary path")

    cells = collect(args.data)
    result = reality_check(cells, args.resamples)

    written = 0
    if sink is None:
        header = non_trial_header(NonTrial(
            "--no-ledger: `collect` sweeps window x range x target cells and "
            "`reality_check` selects the maximum observed expectancy, so this "
            "is a search; the run passed --no-ledger and no row was written"))
    else:
        # Every visited cell is recorded, including empty ones: the selection
        # took the maximum over these cells, so all of them were in the search.
        series = {}
        for window_name, hour in WINDOWS.items():
            for range_bars in RANGES:
                for target in TARGETS:
                    key = f"{window_name}|{range_bars}|{target}"
                    series[(("window", window_name), ("start_hour", str(hour)),
                            ("range_bars", str(range_bars)),
                            ("target_r", str(target)))] = cells.get(key, [])
        rows = sweep_rows(
            series, dataset_id=Path(args.data).name or "fx_m15",
            data_sha256=population_sha256(args.data),
            spec_sha256="reality-check-sweep-v0",
            rule="opening_range_fade",
            note=("real-vs-synthetic cell scan: R per setup at each "
                  "window/range/target; feeds a bootstrap, not a gate"))
        for row in rows:
            sink.append(row)
            written += 1
        header = f"RECORDED: {written} scanned cells appended to {args.ledger}"
    print(header)
    print()
    print(render(result))
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
