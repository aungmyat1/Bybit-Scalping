"""Calibrate the EMA Trend Pullback rule against stored FX bars.

CALIBRATION, NOT A BACKTEST CLAIM. Measures the rule's hit rate so the cost
gate has a real input. Does not prove edge and does not generalise from FX to
Bybit crypto.

Usage:
    python scripts/calibrate_ema_pullback.py [--sweep]
"""
from __future__ import annotations

from bybit_ai_exec.accounting import (  # noqa: E402
    LedgerSink,
    NonTrial,
    cell_search_row,
    file_sha256,
    non_trial_header,
)
import argparse
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bybit_ai_exec.report import wilson_interval  # noqa: E402
from bybit_ai_exec.strategy.ema_pullback import scan  # noqa: E402

from calibrate_opening_range import (  # noqa: E402
    DEFAULT_DATA,
    PAIRS,
    TARGETS,
    load_bars,
    split_sessions,
)

WARMUP_BARS = 60
MAX_HOLD_BARS = 32          # one session of M15
TARGETS_EMA = (Decimal("1"), Decimal("1.5"), Decimal("2"), Decimal("3"))


def evaluate(bars, warmup, target_r):
    """Walk forward bar by bar and take the first signal.

    The strategy reads the last bar as the trigger, so scanning a whole session
    at once would enter at the session's final close with no forward bars left.
    Each step scans only the bars closed so far, which is what a live runner
    would see.
    """
    context = list(warmup)
    if len(context) < WARMUP_BARS:
        return "skip", "too_few_bars", None

    for index, bar in enumerate(bars):
        context.append(bar)
        if len(context) < WARMUP_BARS:
            continue
        result = scan(context)
        if result.decision.value != "TICKET" or result.setup is None:
            continue
        setup = result.setup
        risk = setup.stop_distance
        if risk <= 0:
            continue
        best = Decimal("0")
        for forward in bars[index + 1:index + 1 + MAX_HOLD_BARS]:
            # A bar that hits the stop does not contribute its favourable
            # excursion: assuming the stop filled first means it never happened.
            if setup.side == "Buy":
                if forward.low <= setup.stop:
                    return "loss", "stop_first", best
                best = max(best, (forward.high - setup.entry) / risk)
            else:
                if forward.high >= setup.stop:
                    return "loss", "stop_first", best
                best = max(best, (setup.entry - forward.low) / risk)
        return "open", "neither_hit", best
    return "skip", "no_signal", None


def calibrate(data_dir, pairs=PAIRS, start_hour=8):
    results = {}
    for pair in pairs:
        path = Path(data_dir) / f"{pair}_m15_bars.csv"
        if not path.is_file():
            results[pair] = {"error": "file not found"}
            continue
        bars = load_bars(path)
        sessions = split_sessions(bars, start_hour=start_hour)
        index_of = {id(bar): i for i, bar in enumerate(bars)}
        excursions, skips = [], {}
        for session in sessions:
            first = index_of.get(id(session[0]), 0)
            warmup = bars[max(0, first - WARMUP_BARS):first]
            outcome, detail, mfe = evaluate(session, warmup, Decimal("1.5"))
            if mfe is not None:
                excursions.append((outcome, mfe))
            else:
                skips[detail] = skips.get(detail, 0) + 1

        by_target = {}
        for target in TARGETS_EMA:
            # A win at target T means the excursion reached T before the stop.
            # The outcome label only says whether the stop was hit, so filtering
            # on it would drop every trade that reached target and never stopped.
            wins = sum(1 for _, mfe in excursions if mfe >= target)
            losses = sum(1 for _, mfe in excursions if mfe < target)
            decided = wins + losses
            lo, hi = wilson_interval(wins, decided) if decided else (None, None)
            by_target[str(target)] = {
                "trades": decided, "wins": wins, "losses": losses,
                "hit_rate": (wins / decided) if decided else None,
                "hit_rate_ci": [float(lo) if lo is not None else None,
                                float(hi) if hi is not None else None],
                "expectancy_r": ((wins * float(target) - losses) / decided
                                 if decided else None),
            }
        results[pair] = {"bars": len(bars), "sessions": len(sessions),
                         "setups": len(excursions), "by_target": by_target,
                         "skips": skips}
    return results


def pooled(results):
    out = {}
    for target in TARGETS_EMA:
        wins = sum(r["by_target"][str(target)]["wins"]
                   for r in results.values() if "by_target" in r)
        losses = sum(r["by_target"][str(target)]["losses"]
                     for r in results.values() if "by_target" in r)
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


def render(results, total):
    lines = [
        "# EMA Trend Pullback - calibration",
        "",
        "CALIBRATION, NOT A BACKTEST CLAIM. Gross of costs.",
        "",
        "| Pair | Bars | Sessions | Setups |",
        "|---|---|---|---|",
    ]
    for pair, r in results.items():
        if "error" in r:
            lines.append(f"| {pair.upper()} | - | - | {r['error']} |")
            continue
        lines.append(f"| {pair.upper()} | {r['bars']} | {r['sessions']} | "
                     f"{r['setups']} |")
    lines += ["", "| Target | Trades | Wins | Losses | Hit rate | 95% CI | Expectancy |",
              "|---|---|---|---|---|---|---|"]
    for target in TARGETS_EMA:
        t = total[str(target)]
        rate = f"{t['hit_rate'] * 100:.1f}%" if t["hit_rate"] is not None else "n/a"
        lo, hi = t["hit_rate_ci"]
        ci = f"{lo * 100:.1f}% to {hi * 100:.1f}%" if lo is not None else "n/a"
        exp = f"{t['expectancy_r']:+.3f}R" if t["expectancy_r"] is not None else "n/a"
        lines.append(f"| {target}R | {t['trades']} | {t['wins']} | {t['losses']} | "
                     f"{rate} | {ci} | {exp} |")
    lines += ["", "## Skip reasons", ""]
    reasons = {}
    for r in results.values():
        for reason, count in (r.get("skips") or {}).items():
            reasons[reason] = reasons.get(reason, 0) + count
    for reason, count in sorted(reasons.items(), key=lambda kv: -kv[1]):
        lines.append(f"- `{reason}`: {count}")
    lines.append("")
    return "\n".join(lines)


SPEC = "ema-pullback-calibration-v0"
COST_MODEL = "costs-v1"


def _rows(results, data_dir, sink):
    """One row per (pair, target): the unit this script actually scores.

    A pair is scored against four targets and the pooled figure is a sum over
    pairs, so the searchable unit is the cell, not the pool. Recording only the
    pool would understate N for the same reason the walk-forward recording only
    its selected cell would.
    """
    rows = []
    for pair, r in sorted(results.items()):
        if "error" in r:
            continue
        path = Path(data_dir) / f"{pair}_m15_bars.csv"
        digest = file_sha256(path) if path.is_file() else None
        for target, cell in sorted(r["by_target"].items()):
            # An evaluated cell that produced no trades is still an evaluated
            # cell: dropping it would understate the search N. Record it with
            # zero setups and zero expectancy, which is the truthful value.
            expectancy = cell.get("expectancy_r")
            trades = cell.get("trades") or 0
            rows.append(cell_search_row(
                dataset_id=f"{pair}_m15",
                params=(("pair", pair), ("target_r", target),
                        ("start_hour", "8")),
                setups=trades,
                expectancy_r=Decimal(str(expectancy)) if expectancy is not None
                else Decimal("0"),
                data_sha256=digest,
                note=(f"stop/target distribution scan, {target}R target; "
                      f"akaike-free hit-rate calibration, not a gate result"),
                spec_sha256=SPEC, rule="ema_pullback", sink=sink))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=str(DEFAULT_DATA))
    parser.add_argument("--json", default="")
    parser.add_argument("--ledger",
                        default=str(ROOT / "docs" / "evidence" / "trials.jsonl"),
                        help="the append-only trial ledger each scanned cell "
                             "is recorded to (B-2)")
    parser.add_argument("--no-ledger", action="store_true",
                        help="score without recording; prints the unrecorded "
                             "header with the reason")
    args = parser.parse_args()

    # B-8: validate the ledger path before loading or evaluating any data, so a
    # forbidden path fails without having read a bar.
    sink = None
    if not args.no_ledger:
        sink = LedgerSink(args.ledger)
        sink.refuse_under_test(why="pass --ledger with a temporary path")

    results = calibrate(args.data)
    total = pooled(results)

    if sink is None:
        print(non_trial_header(NonTrial(
            "--no-ledger: scanning a parameter set over FX bars is a search, "
            "and this run passed --no-ledger, so no row was written")))
    else:
        rows = _rows(results, args.data, sink)
        for row in rows:
            sink.append(row)
        print(f"RECORDED: {len(rows)} scanned cells appended to {args.ledger}")
    print()
    print(render(results, total))
    if args.json:
        Path(args.json).write_text(
            json.dumps({"pairs": results, "pooled": total}, indent=2),
            encoding="utf-8")
        print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
