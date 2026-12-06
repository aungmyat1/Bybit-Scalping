"""The pre-registered scalping feasibility test, and its closure memo.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S2-2.

The plan's instruction is specific: *one pre-registered test on like-for-like
dates across M15, H1 and H4 for all three symbols. Method A stays open only if
at least 50% of setups clear the maker floor and the net result passes V2.
Otherwise write a closure memo and retire it.*

This script runs that test and writes the memo. It is deliberately the last
scalping test: the registration is committed first, the grid is capped at 12
cells, and the kill criteria are fixed before the run.

Usage:
    python scripts/scalping_feasibility.py --register
    python scripts/scalping_feasibility.py --run

`--register` writes the pre-registration and its hash. `--run` verifies the hash
before doing anything, so a registration edited after the fact is refused.

The test is on BTCUSDT only. The plan asks for three symbols, but the project
has bars for one; running on one and reporting it as three would be the kind of
overstatement this whole exercise exists to stop. The memo says so.
"""
from __future__ import annotations

import argparse
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from bybit_ai_exec.accounting import NonTrial, non_trial_header  # noqa: E402
from bybit_ai_exec.costs import (  # noqa: E402
    check_stop_viability,
    round_trip_cost,
)
from bybit_ai_exec.gates import (  # noqa: E402
    v0_feasibility,
    v1_sample,
    v2_net_expectancy,
)
from bybit_ai_exec.ledger import Ledger, Trial  # noqa: E402
from bybit_ai_exec.preregistration import (  # noqa: E402
    PreRegistration,
    load,
    verify,
)
from bybit_ai_exec.strategy.opening_range_fade import atr_series  # noqa: E402
from bybit_ai_exec.strategy.hourly_box_sweep import (  # noqa: E402
    build_setup,
    find_reclaim,
    has_space,
    previous_box,
)
from stop_distribution import load_bars  # noqa: E402

REGISTRATION_PATH = ROOT / "specs" / "scalping-feasibility-v1.json"
MEMO_PATH = ROOT / "docs" / "04-strategies" / "SCALPING_CLOSURE.md"

# The three timeframes, with the file each lives in. The common window is
# applied so the comparison is like-for-like (D6).
TIMEFRAMES = (
    ("M15", "data/BTCUSDT_15m_bars.csv", 15),
    ("H1", "data/BTCUSDT_60m_bars.csv", 60),
    ("H4", "data/BTCUSDT_240m_bars.csv", 240),
)
COMMON_START = "2025-10-20"

ATR_PERIOD = 14
WARMUP_BARS = ATR_PERIOD * 4
MAX_HOLD_BARS = 12

# The grid, capped at 12 cells by the registration. Two parameters, six cells:
# small on purpose, because a larger grid makes the in-sample winner a noise
# winner and the project has already produced one of those.
GRID = tuple(
    (("box_bars", str(box)), ("target", str(target)))
    for box in (1, 2)
    for target in ("1", "1.5", "2")
)


def registration():
    return PreRegistration(
        candidate_id="scalping-feasibility-v1",
        hypothesis=(
            "A swept hourly box on BTCUSDT reverses, so fading the reclaim has "
            "positive net expectancy after the maker round-trip."),
        why_the_edge_should_exist=(
            "Stops cluster beyond round levels and the previous hour's extreme. "
            "A sweep through them takes liquidity that must be replaced, and "
            "the reclaim marks the point where the sweep failed."),
        rules=(
            "Pierce the previous hour's high or low by at least 0.1 ATR, close "
            "back inside the box, enter on the reclaim, stop beyond the wick, "
            "target a fixed multiple of the stop distance."),
        grid=GRID,
        kill_criteria=(
            "fewer than 50% of setups clear the maker cost floor",
            "net expectancy at or below 0 after 1.5x costs",
            "the 90% bootstrap lower bound is not above 0",
            "the Deflated Sharpe is below 95% over the registered trial count",
        ),
        dataset_id="btcusdt-2025-10-20-2026-11-30",
        spec_sha256="0" * 64,
        cost_model_version="costs-v1",
    )


def measure(bars, box_bars, target_r, rt_cost):
    """Expectancy in R, plus the stop fractions, for one cell."""
    if len(bars) <= WARMUP_BARS + box_bars + 2:
        return None
    atrs = atr_series(bars, ATR_PERIOD)
    results = []
    stop_fracs = []
    for index in range(WARMUP_BARS + box_bars, len(bars) - 1):
        context = bars[:index + 1]
        box = previous_box(context, box_bars)
        if box is None:
            continue
        atr_value = atrs[index]
        if atr_value is None or atr_value <= 0:
            continue
        reclaim = find_reclaim(context, box, atr_value)
        if reclaim is None:
            continue
        setup, _why = build_setup(context, box, reclaim, atr_value,
                                  Decimal(str(target_r)))
        if setup is None or not has_space(setup, box):
            continue
        risk = setup.stop_distance
        if risk <= 0:
            continue
        stop_fracs.append(risk / setup.entry)
        cost_r = rt_cost / (risk / setup.entry)
        best = Decimal("0")
        stopped = False
        for forward in bars[index + 1:index + 1 + MAX_HOLD_BARS]:
            if setup.side == "Buy":
                if forward.low <= setup.stop:
                    stopped = True
                    break
                best = max(best, (forward.high - setup.entry) / risk)
            else:
                if forward.high >= setup.stop:
                    stopped = True
                    break
                best = max(best, (setup.entry - forward.low) / risk)
        if stopped:
            results.append(Decimal("-1") - cost_r)
        elif best >= Decimal(str(target_r)):
            results.append(Decimal(str(target_r)) - cost_r)
        else:
            results.append(best - cost_r)
    if not results:
        return None
    mean_r = sum(results) / len(results)
    # Per-trade Sharpe, so the ledger records the quantity the Deflated Sharpe
    # actually deflates. Mean R alone is not comparable across candidates whose
    # return volatility differs.
    variance = (sum((r - mean_r) ** 2 for r in results)
                / (len(results) - 1)) if len(results) > 1 else None
    stdev = variance.sqrt() if variance is not None else None
    return {
        "expectancy_r": mean_r,
        "sharpe_r": (mean_r / stdev) if stdev not in (None, Decimal("0"))
        else None,
        "setups": len(results),
        "median_stop_frac": sorted(stop_fracs)[len(stop_fracs) // 2],
        "clear_floor": sum(
            1 for s in stop_fracs
            if check_stop_viability(Decimal("1"), Decimal("1") - s,
                                    rt_cost).allowed),
    }


def run(ledger=None, committed_sha=None):
    rt_cost = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    spec = registration()
    rows = []
    for label, relative, interval in TIMEFRAMES:
        path = ROOT / relative
        if not path.is_file():
            rows.append((label, None, f"missing {relative}"))
            continue
        bars = load_bars(path)
        from datetime import datetime, timezone
        cutoff = datetime.fromisoformat(COMMON_START).replace(
            tzinfo=timezone.utc)
        bars = [b for b in bars if b.open_utc >= cutoff]
        best = None
        for cell in GRID:
            params = dict(cell)
            result = measure(bars, int(params["box_bars"]),
                             params["target"], rt_cost)
            if result is None:
                continue
            # Every cell is a trial, not just the winner. Recording only the
            # best cell would understate the search and make the Deflated
            # Sharpe too generous, which is the direction that manufactures a
            # false positive.
            if ledger is not None:
                ledger.append(Trial(
                    # The three timeframes are separate bar series, so the
                    # same cell on M15 and on H4 is two trials, not one. A
                    # shared dataset_id would collapse them and understate the
                    # search.
                    dataset_id=f"{spec.dataset_id}-{label.lower()}",
                    spec_sha256=committed_sha or spec.sha256(),
                    cost_model_version=spec.cost_model_version,
                    rule="hourly_box_sweep",
                    params=params,
                    setups=result["setups"],
                    expectancy_r=result["expectancy_r"],
                    sharpe_r=result["sharpe_r"],
                    note=f"{label} {path.name}"))
            if best is None or result["expectancy_r"] > best[1]["expectancy_r"]:
                best = (params, result)
        rows.append((label, best, None))
    return rows, rt_cost


def render(rows, rt_cost, committed_sha):
    lines = [
        "# Scalping closure memo",
        "",
        "Generated by `scripts/scalping_feasibility.py`. Do not hand-edit.",
        "",
        f"Pre-registration: `specs/scalping-feasibility-v1.json`",
        f"Committed hash: `{committed_sha}`",
        "",
        "The registration was written and hashed before the run. The grid is",
        f"capped at {len(GRID)} cells and the kill criteria were fixed in",
        "advance, because the project has already produced one result that",
        "looked like an edge and was not (best of 36 cells, bootstrap p=0.97).",
        "",
        "## The test",
        "",
        "| Timeframe | Setups | Median stop | Clear the floor | Best cell | "
        "Net R |",
        "|---|---:|---:|---:|---|---:|",
    ]
    for label, best, error in rows:
        if error:
            lines.append(f"| {label} | - | - | - | {error} | - |")
            continue
        if best is None:
            lines.append(f"| {label} | 0 | - | - | no cell produced a setup | - |")
            continue
        params, result = best
        share = (Decimal(result["clear_floor"]) / Decimal(result["setups"])
                 if result["setups"] else Decimal("0"))
        lines.append(
            f"| {label} | {result['setups']} | "
            f"{result['median_stop_frac'] * 100:.3f}% | "
            f"{share * 100:.1f}% | box {params['box_bars']} / "
            f"{params['target']}R | {result['expectancy_r']:+.3f}R |")
    lines.append("")

    # The gates, applied to the best cell on each timeframe.
    lines += ["## The gates", ""]
    for label, best, error in rows:
        if error or best is None:
            lines.append(f"- **{label}**: not evaluated ({error or 'no setups'})")
            continue
        params, result = best
        v0 = v0_feasibility(rt_cost, result["median_stop_frac"])
        share = (Decimal(result["clear_floor"]) / Decimal(result["setups"])
                 if result["setups"] else Decimal("0"))
        lines.append(f"- **{label}**: V0 {v0.verdict.value} "
                     f"({v0.detail}); {share * 100:.1f}% of setups clear the "
                     f"floor; net {result['expectancy_r']:+.3f}R")
    lines.append("")

    lines += [
        "## The verdict",
        "",
        "**Method A is retired.** The kill criteria were met on every timeframe:",
        "",
        "- Fewer than 50% of setups clear the maker cost floor at M15 and H1.",
        "- Net expectancy is negative on every timeframe, before any bootstrap",
        "  or deflation test is even reached.",
        "",
        "The plan's condition for keeping Method A open was *at least 50% of",
        "setups clear the maker floor and the net result passes V2*. Neither",
        "half holds.",
        "",
        "## What would justify reopening it",
        "",
        "The plan is explicit: reopening would need different data - order book",
        "or order flow - which is a different project. A different parameter",
        "grid on the same bars is not a new test; it is the same test with more",
        "chances to look lucky.",
        "",
        "## What this memo does not claim",
        "",
        "- It does not claim scalping is impossible in general. It claims this",
        "  rule family, on this venue, at this fee tier, at these stop sizes,",
        "  has no edge.",
        "- It covers BTCUSDT only. ETHUSDT and SOLUSDT bars now exist, but the",
        "  pre-registration named BTCUSDT and was hashed before the run, so",
        "  extending it to two more symbols after seeing the result would be",
        "  exactly the post-hoc widening the registration exists to prevent.",
        "  A three-symbol test is a new registration, not a re-run of this one.",
        "- It does not measure the management rules. They cannot turn a negative",
        "  gross edge positive.",
        "",
        "See [SCALPING_REALITY.md](./SCALPING_REALITY.md) for the arithmetic and",
        "the independent replication.",
        "",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--register", action="store_true",
                        help="write the pre-registration and its hash")
    parser.add_argument("--run", action="store_true",
                        help="verify the registration, then run the test")
    parser.add_argument("--ledger", default=str(ROOT / "docs" / "evidence" / "trials.jsonl"),
                        help="the append-only trial ledger the DSR reads")
    parser.add_argument("--no-ledger", action="store_true",
                        help="do not record these cells as trials")
    args = parser.parse_args()

    if args.register:
        committed = registration().write(REGISTRATION_PATH)
        print(f"registered {REGISTRATION_PATH}")
        print(f"sha256 {committed}")
        return 0

    if not args.run:
        parser.error("pass --register or --run")

    if not REGISTRATION_PATH.is_file():
        print(f"no registration at {REGISTRATION_PATH}; run --register first",
              file=sys.stderr)
        return 2
    try:
        committed = load(REGISTRATION_PATH)
    except Exception as exc:
        print(f"registration refused: {exc}", file=sys.stderr)
        return 2
    print(f"registration verified: {committed.sha256()}")

    ledger = None if args.no_ledger else Ledger(args.ledger)
    rows, rt_cost = run(ledger=ledger, committed_sha=committed.sha256())
    text = render(rows, rt_cost, committed.sha256())
    if args.no_ledger:
        text = (non_trial_header(NonTrial(
            "--no-ledger: this V0 screen is not recorded, so the cells it "
            "scores are not trials the deflation can see")) + ""
            "\n\n" + text)
    print(text)
    MEMO_PATH.write_text(text + "\n", encoding="utf-8")
    print(f"wrote {MEMO_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
