"""Walk-forward evaluation of a rule on real BTCUSDT bars.

Source: the vectorbt walk-forward discipline, applied to this project. The
question it answers is the one the in-sample calibration cannot: **does the
rule survive on data it was not fitted to?**

The design:

- Rolling train/test splits, no train window overlapping its own test window.
- The rule's parameters are chosen on the train window only.
- The chosen parameters are then scored on the test window, which the choice
  never saw.
- The holdout digest is recorded before scoring, so the out-of-sample claim is
  checkable afterwards.

Usage:
    python scripts/walk_forward.py --data data/BTCUSDT_240m_bars.csv
"""
from __future__ import annotations

import argparse
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.strategy.hourly_box_sweep import (  # noqa: E402
    build_setup,
    find_reclaim,
    has_space,
    previous_box,
)
from bybit_ai_exec.strategy.opening_range_fade import Setup, atr_series  # noqa: E402
from bybit_ai_exec.strategy.sweep_continuation import (  # noqa: E402
    build_setup as build_continuation,
    find_break,
    has_space as continuation_has_space,
)
from bybit_ai_exec.walkforward import (  # noqa: E402
    FoldResult,
    anchored_splits,
    holdout_digest,
    rolling_splits,
    summarise,
    verify_no_leakage,
)
from bybit_ai_exec.accounting import (  # noqa: E402
    LedgerSink,
    NonTrial,
    non_trial_header,
    cell_search_row,
    file_sha256,
    unrecorded_header,
)
from stop_distribution import load_bars  # noqa: E402

DEFAULT_DATA = ROOT / "data" / "BTCUSDT_240m_bars.csv"
ATR_PERIOD = 14
WARMUP_BARS = ATR_PERIOD * 4
MAX_HOLD_BARS = 12

# The parameter grid. Small on purpose: a large grid makes the in-sample winner
# a noise winner, which is the failure the reality check already demonstrated.
BOX_BARS = (1, 2, 3)
TARGETS = (Decimal("1"), Decimal("1.5"), Decimal("2"))

# The two rule families under test. They are mirror images: `fade` bets against
# a sweep, `continuation` bets with it. Running both through the same harness is
# the only way to compare them on equal terms.
#
# `flip` is the decisive control: it takes the fade's exact setup - same entry,
# same stop distance, same target distance - and inverts only the side. Any
# difference between `fade` and `flip` is the sign of the edge and nothing else,
# because every other input is identical. `continuation` cannot serve as that
# control: its stop sits at the box edge rather than beyond the wick, so its
# cost-in-R is mechanically larger and a worse result would prove nothing about
# the sign.
RULES = ("fade", "continuation", "flip", "reversal_zone")


def _signal(rule, context, box, atr_value, target_r):
    """Run one rule family and return (setup, reason) or (None, reason)."""
    if rule == "reversal_zone":
        # The reversal-zone rule is not box-based: it uses swing zones and its
        # own 2R target. It is dispatched here so every family is scored by the
        # same forward walk and the same cost arithmetic.
        from bybit_ai_exec.strategy.reversal_zone import scan as rz_scan
        result = rz_scan(context, atr_value=atr_value, min_rr=target_r)
        if result.setup is None:
            return None, result.detail
        return result.setup, "ok"
    if rule == "fade":
        reclaim = find_reclaim(context, box, atr_value)
        if reclaim is None:
            return None, "no reclaim"
        setup, why = build_setup(context, box, reclaim, atr_value, target_r)
        if setup is None:
            return None, why
        if not has_space(setup, box):
            return None, "no room"
        return setup, "ok"
    if rule == "flip":
        # The fade's setup with the side inverted and the stop mirrored around
        # the entry, so the risk distance is unchanged.
        reclaim = find_reclaim(context, box, atr_value)
        if reclaim is None:
            return None, "no reclaim"
        setup, why = build_setup(context, box, reclaim, atr_value, target_r)
        if setup is None:
            return None, why
        if not has_space(setup, box):
            return None, "no room"
        risk = setup.stop_distance
        if setup.side == "Buy":
            return Setup(side="Sell", entry=setup.entry,
                         stop=setup.entry + risk,
                         target=setup.entry - risk * target_r,
                         sweep_extreme=setup.sweep_extreme,
                         range_high=setup.range_high,
                         range_low=setup.range_low, bars_to_reversal=1), "ok"
        return Setup(side="Buy", entry=setup.entry,
                     stop=setup.entry - risk,
                     target=setup.entry + risk * target_r,
                     sweep_extreme=setup.sweep_extreme,
                     range_high=setup.range_high,
                     range_low=setup.range_low, bars_to_reversal=1), "ok"
    broken = find_break(context, box, atr_value)
    if broken is None:
        return None, "no break"
    setup, why = build_continuation(context, box, broken, atr_value, target_r)
    if setup is None:
        return None, why
    if not continuation_has_space(setup, box):
        return None, "no room"
    return setup, "ok"


def measure(bars, box_bars, target_r, rt_cost, rule="fade"):
    """Expectancy in R for one parameter set over one window of bars.

    Point-in-time throughout: the ATR is computed from the warmup plus the bars
    up to the decision bar, and the forward walk starts at the bar after the
    trigger. A bar that hits the stop contributes no favourable excursion.

    The rule is selected by `rule`, so the fade and the continuation are scored
    by identical code. Any difference in the result is the rule, not the
    harness.
    """
    if len(bars) <= WARMUP_BARS + box_bars + 2:
        return None, 0
    # The ATR is recursive, so it is computed once for the whole window rather
    # than recomputed per bar. Recomputing made the walk-forward O(n^2) and a
    # full M15 scan took minutes.
    atrs = atr_series(bars, ATR_PERIOD)
    results = []
    for index in range(WARMUP_BARS + box_bars, len(bars) - 1):
        context = bars[:index + 1]
        box = previous_box(context, box_bars)
        if box is None:
            continue
        atr_value = atrs[index]
        if atr_value is None or atr_value <= 0:
            continue
        setup, _why = _signal(rule, context, box, atr_value, target_r)
        if setup is None:
            continue
        risk = setup.stop_distance
        if risk <= 0:
            continue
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
        elif best >= target_r:
            results.append(target_r - cost_r)
        else:
            results.append(best - cost_r)
    if not results:
        return None, 0
    return sum(results) / len(results), len(results)


def best_params(bars, rt_cost, rule="fade", on_evaluation=None):
    """Pick the parameter set with the best in-sample expectancy.

    `on_evaluation` (B-2) is the accounting hook: called once per tried cell
    with the numbers the selection rule saw. It returns nothing and is not
    consulted when choosing, so a caller that omits it selects exactly the same
    cell as before.
    """
    best = None
    for box_bars in BOX_BARS:
        for target in TARGETS:
            expectancy, count = measure(bars, box_bars, target, rt_cost, rule)
            if on_evaluation is not None:
                on_evaluation(box_bars, target, count, expectancy)
            if expectancy is None or count < 5:
                continue
            if best is None or expectancy > best[0]:
                best = (expectancy, box_bars, target, count)
    return best


def run(data_path, train_days, test_days, rule="fade", restrict_to=None,
        anchored=False, min_train_days=None, on_evaluation=None):
    bars = load_bars(data_path)
    if restrict_to is not None:
        # D6: the three timeframe files cover different windows, so comparing
        # them without restricting is comparing different markets. The caller
        # passes the common window's start.
        from datetime import datetime, timezone
        cutoff = datetime.fromisoformat(str(restrict_to)).replace(
            tzinfo=timezone.utc)
        bars = [b for b in bars if b.open_utc >= cutoff]
        if not bars:
            raise SystemExit(f"no bars at or after {restrict_to}")
    rt_cost = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    if anchored:
        splits = anchored_splits(
            bars, test_days=test_days,
            min_train_days=min_train_days or train_days)
    else:
        splits = rolling_splits(bars, train_days=train_days,
                                test_days=test_days)
    verify_no_leakage(splits)

    folds = []
    for split in splits:
        train_bars = split.train.with_warmup(bars, WARMUP_BARS)
        test_bars = split.test.with_warmup(bars, WARMUP_BARS)
        # Pin the holdout before scoring it, so the claim is checkable.
        digest = holdout_digest(bars, split.test)

        def hook(box_bars, target, count, expectancy, _split=split):
            # Bind the fold here; the hook knows only the cell. Reporting
            # plumbing only, so the selection cannot see it.
            if on_evaluation is not None:
                on_evaluation(box_bars, target, count, expectancy,
                              fold_label=_split.train.label,
                              train_start=_split.train.start,
                              train_end=_split.train.end)

        chosen = best_params(train_bars, rt_cost, rule,
                             on_evaluation=None if on_evaluation is None
                             else hook)
        if chosen is None:
            folds.append(FoldResult(split, 0, None, 0, None))
            continue
        train_r, train_n, box_bars, target = (
            chosen[0], chosen[3], chosen[1], chosen[2])
        test_r, test_n = measure(test_bars, box_bars, target, rt_cost, rule)
        folds.append(FoldResult(split, train_n, train_r, test_n, test_r))
        print(f"{split.describe()}  {rule} box{box_bars}/{target}R  "
              f"train {train_r:+.3f}R ({train_n})  "
              f"test {test_r if test_r is None else f'{test_r:+.3f}R'} "
              f"({test_n})  holdout {digest[:12]}")
    return folds, summarise(folds)


def render(folds, summary, data_path, train_days, test_days, rule="fade"):
    lines = [
        "# Walk-forward result",
        "",
        f"Data: `{Path(data_path).name}`",
        f"Rule: **{rule}**",
        f"Splits: {train_days}-day train, {test_days}-day test, rolling",
        "",
        "The rule's parameters are chosen on the train window and scored on the",
        "test window, which the choice never saw. Costs are the maker",
        "round-trip, charged on every trade.",
        "",
        "| Fold | Train | Test | Params | Train R | Test R |",
        "|---|---|---|---|---|---|",
    ]
    for fold in folds:
        train_r = "n/a" if fold.train_expectancy_r is None else \
            f"{fold.train_expectancy_r:+.3f}R"
        test_r = "n/a" if fold.test_expectancy_r is None else \
            f"{fold.test_expectancy_r:+.3f}R"
        lines.append(
            f"| {fold.split.test.label} | {fold.train_setups} | "
            f"{fold.test_setups} | | {train_r} | {test_r} |")
    mean = summary["mean_test_r"]
    mean_text = "n/a" if mean is None else f"{mean:+.3f}R"
    lines += [
        "",
        "## Summary",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Folds | {summary['folds']} |",
        f"| Folds with out-of-sample results | {summary['tested']} |",
        f"| Mean out-of-sample R | {mean_text} |",
        f"| Positive out-of-sample folds | {summary['positive_folds']} |",
        f"| Degraded folds | {summary['degraded_folds']} |",
        "",
        f"**Verdict: {summary['verdict']}.**",
        "",
        "## What this means",
        "",
        "The rule was given every advantage the in-sample calibration could not",
        "give it: the parameters were re-chosen on each train window, the test",
        "window was never seen by that choice, and the holdout digest was pinned",
        "before scoring.",
        "",
        f"{summary['positive_folds']} of {summary['tested']} folds were positive",
        "out of sample.",
        "",
        "Two things this does **not** prove:",
        "",
        "- It does not prove the rule family is worthless. It proves this",
        "  parameter grid, on this timeframe, over this period, has no edge after",
        "  the maker round-trip. A different grid is a different hypothesis.",
        "- It does not measure the management rules. The partial and the",
        "  fee-buffered breakeven are implemented and unit-tested but not scored",
        "  here, so their effect on expectancy is unknown.",
        "",
        "See [SCALPING_REALITY.md](./SCALPING_REALITY.md) for the cost arithmetic",
        "and the sign test that together explain why every family measured so far",
        "is negative.",
        "",
    ]
    return "\n".join(lines)


SPEC = "walk-forward-rule-scan-v0"


def _rows(captured, data_dir, rule, sink):
    """One row per evaluated (fold, box, target) cell.

    B-2: every cell the hook saw is recorded, including cells with no trades and
    cells below the selection floor. The `count < 5` rule in `best_params` is a
    *sample-eligibility* rule -- it decides what may be selected -- and it is not
    an accounting rule. Dropping those cells from the ledger erased 45 evaluated
    cells from the search while the selection still chose among them.

    Eligibility is recorded rather than applied: the note states whether the
    cell cleared the floor, so a reader can filter without the ledger losing it.
    """
    rows = []
    digest = None
    path = Path(data_dir)
    if path.is_file():
        digest = file_sha256(path)
    for record in captured:
        expectancy = record["expectancy"]
        count = record["count"]
        eligible = expectancy is not None and count >= 5
        rows.append(cell_search_row(
            dataset_id=Path(data_dir).stem,
            params=(("rule", rule), ("box_bars", str(record["box"])),
                    ("target_r", str(record["target"])),
                    ("fold", str(record["fold_label"]))),
            setups=count,
            expectancy_r=(Decimal(str(expectancy))
                          if expectancy is not None else Decimal("0")),
            data_sha256=digest,
            note=(f"{rule} rule, {record['fold_label']}: "
                  f"{'eligible' if eligible else 'below the 5-trade selection '
                  'floor'} for selection; rolling split evaluation, not a gate "
                  f"result"),
            spec_sha256=SPEC, rule=rule, sink=sink))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=str(DEFAULT_DATA))
    parser.add_argument("--train-days", type=int, default=60)
    parser.add_argument("--test-days", type=int, default=30)
    parser.add_argument("--rule", choices=RULES, default="fade",
                        help="which rule family to score")
    parser.add_argument("--out",
                        default=str(ROOT / "docs" / "evidence" / "walk-forward" / "WALK_FORWARD.md"))
    parser.add_argument("--anchored", action="store_true",
                        help="expanding train window instead of a sliding one")
    parser.add_argument("--min-train-days", type=int, default=None,
                        help="with --anchored, the shortest train window to "
                             "emit; defaults to --train-days")
    parser.add_argument("--restrict-to", default=None,
                        help="restrict the bars to this ISO date or later, so "
                             "a timeframe comparison is like-for-like (D6)")
    parser.add_argument("--ledger",
                        default=str(ROOT / "docs" / "evidence" / "trials.jsonl"),
                        help="the append-only trial ledger each selected cell "
                             "is recorded to (B-2)")
    parser.add_argument("--no-ledger", action="store_true",
                        help="score without recording; prints the unrecorded "
                             "header with the reason")
    args = parser.parse_args()

    sink = None
    if not args.no_ledger:
        sink = LedgerSink(args.ledger)
        sink.refuse_under_test(why="pass --ledger with a temporary path")
    captured = []

    def on_eval(box_bars, target, count, expectancy, *, fold_label,
                train_start, train_end):
        captured.append({"box": box_bars, "target": target, "count": count,
                         "expectancy": expectancy, "fold_label": fold_label,
                         "train_start": train_start, "train_end": train_end})

    folds, summary = run(args.data, args.train_days, args.test_days, args.rule,
                         anchored=args.anchored,
                         min_train_days=args.min_train_days,
                         restrict_to=args.restrict_to,
                         on_evaluation=None if sink is None else on_eval)
    text = render(folds, summary, args.data, args.train_days, args.test_days,
                  args.rule)

    written = 0
    if sink is not None:
        for row in _rows(captured, args.data, args.rule, sink):
            sink.append(row)
            written += 1
    print()
    if sink is None:
        header = non_trial_header(NonTrial(
            "--no-ledger: rolling-split selection over M15 bars is a search, "
            "and this run passed --no-ledger, so no row was written"))
    elif written:
        header = (f"RECORDED: {written} parameter cells appended to "
                  f"{args.ledger} (one row per fold x box x target)")
    else:
        # Every evaluated cell is recorded, so this is a genuine zero.
        assert not captured, (
            "cells reached the hook but were not recorded; the accounting gap "
            "is reopened")
        header = f"0 cells were evaluated, so nothing was appended to {args.ledger}"
    print(header)
    print()
    print(text)
    # The header goes into the saved report too, so the artifact records whether
    # the run was counted (B-2).
    Path(args.out).write_text(header + "\n\n" + text + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
