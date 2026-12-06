"""Generic rule harness: test any deterministic rule against stored FX bars.

The two calibration scripts so far each hard-code one rule. This one takes a
rule function and runs the same measurement, so a new rule family costs one
function rather than one script.

A rule is a callable:

    rule(bars) -> Setup | None

where `bars` is the closed-bar history up to and including the trigger bar, and
`Setup` carries side, entry, stop and target. Everything else — walk-forward,
same-bar collision, MFE, target sweep, Wilson intervals, reality check — is
shared.

CALIBRATION, NOT A BACKTEST CLAIM. Gross of costs unless stated.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from bybit_ai_exec.report import (  # noqa: E402
    deflated_sharpe_ratio,
    expected_max_sharpe,
    wilson_interval,
)
from bybit_ai_exec.accounting import (  # noqa: E402
    NonTrial,
    LedgerSink,
    non_trial_header,
    population_sha256,
    sweep_rows,
)
from bybit_ai_exec.strategy.rule_harness_types import Setup  # noqa: E402
from calibrate_opening_range import (  # noqa: E402
    ATR_PERIOD,
    DEFAULT_DATA,
    PAIRS,
    load_bars,
    split_sessions,
)

TARGETS = (Decimal("1"), Decimal("1.5"), Decimal("2"), Decimal("3"))
# Must match the calibration script's warmup, or the two tools compute different
# ATRs and disagree about which sessions are tradeable. Wilder's ATR is
# recursive, so the seed window changes the value.
WARMUP_BARS = ATR_PERIOD * 4
MAX_HOLD_BARS = 32
MIN_CELL_SETUPS = 10


def collect_cells(data_dir, rule, pairs=PAIRS):
    """Per-cell MFE series, so the reality check and DSR have real inputs.

    Cells are (session start hour, opening-range length, target). The target
    does not change which setups exist, only how they score, so the series are
    built once per (hour, range) and re-scored per target.

    A rule that ignores `range_bars` declares `SWEEP_RANGES = (None,)` so the
    grid does not count the same cell three times. Duplicate cells would
    inflate the trial count and make the deflation too harsh.
    """
    ranges = getattr(rule, "SWEEP_RANGES", (1, 2, 4))
    cells = {}
    for hour in (7, 8, 9):
        for range_bars in ranges:
            for pair in pairs:
                path = Path(data_dir) / f"{pair}_m15_bars.csv"
                if not path.is_file():
                    continue
                bars = load_bars(path)
                sessions = split_sessions(bars, start_hour=hour)
                index_of = {id(b): i for i, b in enumerate(bars)}
                for session in sessions:
                    first = index_of.get(id(session[0]), 0)
                    warmup = bars[max(0, first - WARMUP_BARS):first]
                    mfe = walk_forward(session, warmup, rule,
                                       range_bars=range_bars)
                    for target in TARGETS:
                        # The pair is part of the cell: the sweep scores each
                        # pair separately, so merging pairs into one key would
                        # hide N evaluation units behind one row.
                        key = f"{pair}|h{hour:02d}|r{range_bars}|{target}"
                        # `setdefault` runs even when the rule found no setup:
                        # the cell was visited, so it is evaluated. Recording an
                        # empty series keeps the search visible; dropping it
                        # would hide cells the sweep still ranged over.
                        series = cells.setdefault(key, [])
                        if mfe is None:
                            continue
                        series.append(target if mfe >= target
                                      else Decimal("-1"))
    return cells


def walk_forward(bars, warmup, rule, max_hold=MAX_HOLD_BARS, range_bars=None):
    """Take the first signal in the session and measure its excursion.

    Each step scans only the bars closed so far, which is what a live runner
    would see. A bar that hits the stop contributes no favourable excursion:
    assuming the stop filled first means that excursion never happened.

    The rule receives `(context, session_start)` so it can tell warmup bars from
    session bars. A rule that anchors on the session's first bar — an opening
    range, for example — must not read a warmup bar as the anchor.
    """
    context = list(warmup)
    session_start = len(context)
    if len(context) < WARMUP_BARS:
        return None
    for index, bar in enumerate(bars):
        context.append(bar)
        if len(context) < WARMUP_BARS:
            continue
        setup = rule(context, session_start, range_bars=range_bars)
        if setup is None:
            continue
        risk = setup.stop_distance
        if risk <= 0:
            continue
        best = Decimal("0")
        for forward in bars[index + 1:index + 1 + max_hold]:
            if setup.side == "Buy":
                if forward.low <= setup.stop:
                    return best
                best = max(best, (forward.high - setup.entry) / risk)
            else:
                if forward.high >= setup.stop:
                    return best
                best = max(best, (setup.entry - forward.low) / risk)
        return best
    return None


def collect(data_dir, rule, pairs=PAIRS, start_hour=8):
    """Return the MFE in R for every session that produced a setup."""
    excursions = []
    for pair in pairs:
        path = Path(data_dir) / f"{pair}_m15_bars.csv"
        if not path.is_file():
            continue
        bars = load_bars(path)
        sessions = split_sessions(bars, start_hour=start_hour)
        index_of = {id(b): i for i, b in enumerate(bars)}
        for session in sessions:
            first = index_of.get(id(session[0]), 0)
            warmup = bars[max(0, first - WARMUP_BARS):first]
            mfe = walk_forward(session, warmup, rule)
            if mfe is not None:
                excursions.append(mfe)
    return excursions


def score(excursions):
    """Hit rate and expectancy per target, with Wilson intervals."""
    out = {}
    for target in TARGETS:
        wins = sum(1 for mfe in excursions if mfe >= target)
        losses = sum(1 for mfe in excursions if mfe < target)
        decided = wins + losses
        lo, hi = wilson_interval(wins, decided) if decided else (None, None)
        out[str(target)] = {
            "trades": decided, "wins": wins, "losses": losses,
            "hit_rate": (wins / decided) if decided else None,
            "hit_rate_ci": [float(lo) if lo is not None else None,
                            float(hi) if hi is not None else None],
            "expectancy_r": ((wins * float(target) - losses) / decided
                             if decided else None),
        }
    return out


def reality_check(series_by_cell, resamples=2000, seed=20261130):
    """Bootstrap the maximum mean across cells; compare to the observed max."""
    keys = [k for k, v in series_by_cell.items() if len(v) >= MIN_CELL_SETUPS]
    if not keys:
        return {"error": f"no cell has at least {MIN_CELL_SETUPS} setups"}
    observed = {k: sum(series_by_cell[k]) / len(series_by_cell[k]) for k in keys}
    best_key = max(observed, key=observed.get)
    best_value = observed[best_key]
    rng = random.Random(seed)
    exceed = 0
    maxima = []
    for _ in range(resamples):
        maxima.append(max(
            sum(rng.choice(series_by_cell[k]) for _ in series_by_cell[k])
            / len(series_by_cell[k])
            for k in keys
        ))
    for value in maxima:
        if value >= best_value:
            exceed += 1
    maxima.sort()
    out = {
        "cells": len(keys), "best_cell": best_key,
        "best_expectancy_r": round(best_value, 4),
        "best_setups": len(series_by_cell[best_key]),
        "p_value": round(exceed / resamples, 4),
        "null_max_median": round(maxima[len(maxima) // 2], 4),
        "null_max_p95": round(maxima[int(len(maxima) * 0.95)], 4),
        "resamples": resamples,
    }
    out.update(_deflate(series_by_cell, keys, best_key))
    return out


def _deflate(series_by_cell, keys, best_key):
    """Deflated Sharpe ratio for the best cell, over the cells searched.

    Bailey & Lopez de Prado (2014). The trial count is the number of cells
    actually evaluated, and the Sharpe dispersion is measured across those
    cells rather than assumed. Both inputs are therefore observed, not guessed.
    """
    sharpes = {}
    for key in keys:
        values = series_by_cell[key]
        mean = sum(values) / len(values)
        variance = (sum((v - mean) ** 2 for v in values) / (len(values) - 1)
                    if len(values) > 1 else Decimal("0"))
        if variance > 0:
            sharpes[key] = mean / variance.sqrt()
    if best_key not in sharpes or len(sharpes) < 2:
        return {"dsr": None, "dsr_reason": "insufficient dispersion across cells"}
    values = series_by_cell[best_key]
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
    observed_sr = mean / variance.sqrt()
    sr_variance = _variance(list(sharpes.values()))
    dsr = deflated_sharpe_ratio(observed_sr, len(keys), sr_variance, len(values))
    if dsr is None:
        return {"dsr": None, "dsr_reason": "inputs insufficient for deflation"}
    return {
        "dsr": round(float(dsr), 4),
        "observed_sr": round(float(observed_sr), 4),
        "sr0": round(float(expected_max_sharpe(len(keys), sr_variance)), 4),
        "trials": len(keys),
    }


def _variance(values):
    if len(values) < 2:
        return None
    mean = sum(values) / len(values)
    return sum((v - mean) ** 2 for v in values) / (len(values) - 1)


def render(name, excursions, by_target, check=None):
    lines = [
        f"# {name} - calibration",
        "",
        "CALIBRATION, NOT A BACKTEST CLAIM. Gross of costs.",
        "",
        f"Setups: {len(excursions)}",
        "",
        "| Target | Trades | Wins | Losses | Hit rate | 95% CI | Expectancy |",
        "|---|---|---|---|---|---|---|",
    ]
    for target in TARGETS:
        t = by_target.get(str(target))
        if t is None:
            continue
        rate = f"{t['hit_rate'] * 100:.1f}%" if t["hit_rate"] is not None else "n/a"
        lo, hi = t["hit_rate_ci"]
        ci = f"{lo * 100:.1f}% to {hi * 100:.1f}%" if lo is not None else "n/a"
        exp = f"{t['expectancy_r']:+.3f}R" if t["expectancy_r"] is not None else "n/a"
        lines.append(f"| {target}R | {t['trades']} | {t['wins']} | {t['losses']} | "
                     f"{rate} | {ci} | {exp} |")
    if check and "error" not in check:
        lines += [
            "",
            "## Reality check",
            "",
            "| Metric | Value |",
            "|---|---|",
            f"| Cells | {check['cells']} |",
            f"| Best cell | `{check['best_cell']}` |",
            f"| Best expectancy | {check['best_expectancy_r']:+.4f}R |",
            f"| Median null maximum | {check['null_max_median']:+.4f}R |",
            f"| p-value | {check['p_value']:.4f} |",
            "",
        ]
        if check.get("dsr") is not None:
            lines += [
                "| Deflated Sharpe | Value |",
                "|---|---|",
                f"| Trials (cells) | {check['trials']} |",
                f"| Observed Sharpe (per trade) | {check['observed_sr']:+.4f} |",
                f"| SR0 (noise bar) | {check['sr0']:+.4f} |",
                f"| DSR | {check['dsr'] * 100:.1f}% |",
                "",
            ]
        elif check.get("dsr_reason"):
            lines += [f"Deflated Sharpe: n/a ({check['dsr_reason']}).", ""]
        if check["p_value"] > 0.05:
            lines.append("**Not significant.** The best cell is within chance.")
        else:
            lines.append("**Significant at 5%.** Still needs out-of-sample confirmation.")
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rule", required=True,
                        help="module:function under src/bybit_ai_exec/strategy")
    parser.add_argument("--data", default=str(DEFAULT_DATA))
    parser.add_argument("--json", default="")
    parser.add_argument("--sweep", action="store_true",
                        help="run the cell grid, reality check and DSR")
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

    module_name, _, func_name = args.rule.partition(":")
    if not func_name:
        print("--rule must be module:function", file=sys.stderr)
        return 2
    import importlib
    module = importlib.import_module(f"bybit_ai_exec.strategy.{module_name}")
    rule = getattr(module, func_name)

    if args.sweep:
        cells = collect_cells(args.data, rule)
        check = reality_check(cells)
        written = 0
        if sink is None:
            print(non_trial_header(NonTrial(
                "--no-ledger: --sweep scores hour x range x pair x target cells "
                "and selects the maximum observed mean cell for the DSR, so it "
                "is a strategy calibration search; this run wrote no row")))
        else:
            series = {}
            for key, values in cells.items():
                pair, hour, range_bars, target = key.split("|")
                series[(( "pair", pair), ("hour", hour[1:]),
                        ("range_bars", range_bars[1:]),
                        ("target_r", target))] = values
            rows = sweep_rows(
                series, dataset_id=Path(args.data).name or "fx_m15",
                data_sha256=population_sha256(args.data),
                spec_sha256="rule-harness-sweep-v0",
                rule=f"{module_name}.{func_name}",
                note=("rule calibration cell: R per setup at one "
                      "hour/range/pair/target; feeds a bootstrap and DSR, not "
                      "a gate"))
            for row in rows:
                sink.append(row)
                written += 1
            print(f"RECORDED: {written} scanned cells appended to {args.ledger}")
        print()
        print(render(args.rule + " (sweep)", [], {}, check))
        if args.json:
            Path(args.json).write_text(json.dumps(check, indent=2),
                                       encoding="utf-8")
            print(f"wrote {args.json}")
        return 0

    excursions = collect(args.data, rule)
    by_target = score(excursions)
    written = 0
    if sink is None:
        print(non_trial_header(NonTrial(
            "--no-ledger: ordinary rule_harness evaluated pair/hour/range/"
            "target setup outcomes, but no temporary or caller ledger was "
            "supplied")))
    else:
        cells = collect_cells(args.data, rule)
        series = {}
        for key, values in cells.items():
            pair, hour, range_bars, target = key.split("|")
            series[(( "pair", pair), ("hour", hour[1:]),
                    ("range_bars", range_bars[1:]),
                    ("target_r", str(target)))] = values
        rows = sweep_rows(
            series, dataset_id=Path(args.data).name or "fx_m15",
            data_sha256=population_sha256(args.data),
            spec_sha256="rule-harness-sweep-v0",
            rule=f"{module_name}.{func_name}",
            note=("ordinary rule_harness evaluation: R per setup at each "
                  "pair/hour/range/target; a calibration search"))
        for row in rows:
            sink.append(row)
            written += 1
        print(f"RECORDED: {written} ordinary-harness cells appended to "
              f"{args.ledger}")
    print(render(args.rule, excursions, by_target))
    if args.json:
        Path(args.json).write_text(
            json.dumps({"setups": len(excursions), "by_target": by_target},
                       indent=2), encoding="utf-8")
        print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
