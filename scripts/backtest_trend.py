"""Backtest B1: H4 trend following, judged by the plan's gates.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S2-3.

The plan's smoke baseline produced 30 trades on the H4 file with mean gross
+1.23% and net +0.92% per trade, and the plan is explicit that thirty trades in
one falling market cannot support any claim. This script runs the same rule
properly: every bar, the trailing Donchian exit, the maker round-trip charged
once per trade, and the gates applied in order.

Usage:
    python scripts/backtest_trend.py
    python scripts/backtest_trend.py --data data/BTCUSDT_240m_bars.csv

The output is a gate-by-gate verdict, not an equity curve. A curve is a picture;
a gate is a decision.
"""
from __future__ import annotations

import argparse
import os
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.ledger import Ledger, Trial  # noqa: E402
from bybit_ai_exec.report import (  # noqa: E402
    _stdev,
    deflated_sharpe_ratio,
    trade_moments,
    trial_sharpe_variance,
)
from bybit_ai_exec.gates import (  # noqa: E402
    GateResult,
    Verdict,
    V2_COST_MULTIPLIER,
    v0_feasibility,
    v1_sample,
    v2_net_expectancy,
    v3_plateau,
    v4_walk_forward,
    v5_concentration,
    evaluate_all,
)
from bybit_ai_exec.strategy.trend_following import (  # noqa: E402
    EMA_PERIOD,
    ENTRY_LOOKBACK,
    EXIT_LOOKBACK,
    donchian,
    scan,
)
from bybit_ai_exec.accounting import NonTrial, non_trial_header  # noqa: E402
from bybit_ai_exec.b1_walkforward import stressed_r  # noqa: E402
from stop_distribution import load_bars  # noqa: E402

DEFAULT_DATA = ROOT / "data" / "BTCUSDT_240m_bars.csv"
WARMUP_BARS = EMA_PERIOD + 10


def _backtest_reference(bars, *, rt_cost, require_filter=True,
             entry_lookback=ENTRY_LOOKBACK, exit_lookback=EXIT_LOOKBACK,
             ema_period=EMA_PERIOD):
    """SLOW REFERENCE, kept for tests only: do not call from production code.

    This is the original O(n^2) implementation of `backtest`, unchanged: it
    recomputes the EMA and Donchian channels over the full history on every
    bar (up to ~6700 s on a slow machine for a full BTC run). `backtest` is the
    fast equivalent; tests/test_backtest_trend_fast.py asserts they agree.

    Walk the bars, take every signal, exit on the trailing channel.

    One position at a time, which is the plan's portfolio rule for a single
    symbol. The exit is checked on each bar after entry: a close beyond the
    trailing channel ends the trade at that close, and a touch of the stop ends
    it at the stop. A bar that does both resolves to the stop, which is the
    conservative reading and the one the project already uses elsewhere.
    """
    trades = []
    index = max(entry_lookback, ema_period) + 10
    while index < len(bars) - 1:
        context = bars[:index + 1]
        setup, _reason = scan(context, require_filter=require_filter,
                              entry_lookback=entry_lookback,
                              exit_lookback=exit_lookback,
                              ema_period=ema_period)
        if setup is None:
            index += 1
            continue
        risk = setup.stop_distance
        if risk <= 0:
            index += 1
            continue
        cost_r = rt_cost / (risk / setup.entry)
        exit_index = None
        exit_price = None
        for forward in range(index + 1, len(bars)):
            bar = bars[forward]
            if setup.side == "Buy":
                if bar.low <= setup.stop:
                    exit_index, exit_price = forward, setup.stop
                    break
                channel = donchian(bars[:forward + 1], exit_lookback)
                if channel is not None and bar.close < channel[1]:
                    exit_index, exit_price = forward, bar.close
                    break
            else:
                if bar.high >= setup.stop:
                    exit_index, exit_price = forward, setup.stop
                    break
                channel = donchian(bars[:forward + 1], exit_lookback)
                if channel is not None and bar.close > channel[0]:
                    exit_index, exit_price = forward, bar.close
                    break
        if exit_index is None:
            # Still open at the end of the data. Excluding it would flatter the
            # result by dropping the trade that never resolved.
            exit_index = len(bars) - 1
            exit_price = bars[-1].close
        move = (exit_price - setup.entry) if setup.side == "Buy" else \
            (setup.entry - exit_price)
        gross_r = move / risk
        trades.append({
            "side": setup.side,
            "r": gross_r - cost_r,
            "gross_r": gross_r,
            "cost_r": cost_r,
            "stop_frac": risk / setup.entry,
            "bars_held": exit_index - index,
            "entry_utc": bars[index].open_utc,
        })
        index = exit_index + 1
    return trades


def backtest(bars, *, rt_cost, require_filter=True,
             entry_lookback=ENTRY_LOOKBACK, exit_lookback=EXIT_LOOKBACK,
             ema_period=EMA_PERIOD):
    """Walk the bars, take every signal, exit on the trailing channel.

    One position at a time, which is the plan's portfolio rule for a single
    symbol. The exit is checked on each bar after entry: a close beyond the
    trailing channel ends the trade at that close, and a touch of the stop ends
    it at the stop. A bar that does both resolves to the stop, which is the
    conservative reading and the one the project already uses elsewhere.

    Fast version: the EMA and the Donchian channels are precomputed once as
    series (`b1_walkforward._ema_series`, `_donchian_series`) instead of being
    recomputed over the whole history on every bar, so a run is O(n). Results
    are identical, Decimal for Decimal, to `_backtest_reference` (the original
    O(n^2) implementation); tests/test_backtest_trend_fast.py asserts that. As
    before, the last bar is never an entry, and a trade still open at the end
    is closed at the last close.
    """
    from bybit_ai_exec.seal import refuse_sealed
    refuse_sealed(bars, context="B1 backtest")   # OD-3 seal (D39)
    from bybit_ai_exec.b1_walkforward import _donchian_series, _ema_series

    closes = [b.close for b in bars]
    highs = [b.high for b in bars]
    lows = [b.low for b in bars]
    ema_values = _ema_series(closes, ema_period)
    entry_channel = _donchian_series(highs, lows, entry_lookback)
    exit_channel = _donchian_series(highs, lows, exit_lookback)

    trades = []
    index = max(entry_lookback, ema_period) + 10
    while index < len(bars) - 1:
        channel = entry_channel[index]
        if channel is None:
            index += 1
            continue
        upper, lower = channel
        entry = closes[index]
        if entry > upper:
            side, stop = "Buy", lower
        elif entry < lower:
            side, stop = "Sell", upper
        else:
            index += 1
            continue
        ema_value = ema_values[index]
        filtered = (entry > ema_value) if side == "Buy" else (entry < ema_value)
        if require_filter and not filtered:
            index += 1
            continue
        risk = abs(entry - stop)
        if risk <= 0:
            index += 1
            continue
        cost_r = rt_cost / (risk / entry)
        exit_index = None
        exit_price = None
        for forward in range(index + 1, len(bars)):
            bar = bars[forward]
            channel_out = exit_channel[forward]
            if side == "Buy":
                if bar.low <= stop:
                    exit_index, exit_price = forward, stop
                    break
                if channel_out is not None and bar.close < channel_out[1]:
                    exit_index, exit_price = forward, bar.close
                    break
            else:
                if bar.high >= stop:
                    exit_index, exit_price = forward, stop
                    break
                if channel_out is not None and bar.close > channel_out[0]:
                    exit_index, exit_price = forward, bar.close
                    break
        if exit_index is None:
            # Still open at the end of the data. Excluding it would flatter the
            # result by dropping the trade that never resolved.
            exit_index = len(bars) - 1
            exit_price = bars[-1].close
        move = (exit_price - entry) if side == "Buy" else (entry - exit_price)
        gross_r = move / risk
        trades.append({
            "side": side,
            "r": gross_r - cost_r,
            # T-I8: the gross move and the cost in R are kept so a caller can
            # recompute R at a cost multiplier without re-deriving either.
            "gross_r": gross_r,
            "cost_r": cost_r,
            "stop_frac": risk / entry,
            "bars_held": exit_index - index,
            "entry_utc": bars[index].open_utc,
        })
        index = exit_index + 1
    return trades


def half_year_folds(trades, *, months=6):
    """Group trades into consecutive calendar blocks and total each block.

    V4 asks whether the result survives out of sample. Feeding it individual
    trades answers a different question: whether most trades win, which is not
    the same thing and is not what a walk-forward measures. A fold is a period,
    so the trades are bucketed by entry month and each bucket is one fold.

    Six months is the plan's floor. A shorter block on H4 holds too few trades
    for its total to mean anything, which is the defect this replaces.
    """
    if not trades:
        return []
    buckets = {}
    for trade in trades:
        stamp = trade["entry_utc"]
        key = (stamp.year, (stamp.month - 1) // months)
        buckets.setdefault(key, []).append(trade["r"])
    return [sum(values, Decimal("0")) for _key, values in sorted(buckets.items())]


def stressed_inputs(trades, multiplier, *, trials, spread,
                    draws=2000, seed=7):
    """Everything `gates.v2_net_expectancy` receives, recomputed at a multiplier.

    T-I8. The gate is defined over per-trade R at stressed cost, so the mean and
    the bootstrap lower bound are both recomputed from the stressed series.
    Scaling a finished mean by the multiplier would be a different number: only
    a per-trade recomputation is what the gate means.

    **None is handled explicitly, never substituted.** Three cases:

    - `dsr` is None when the stressed series cannot support a Sharpe (a
      constant series) or when the ledger has too few trials to deflate.
      Returning None makes the gate UNDETERMINED, which is the honest verdict.
      The previous version wrote `... or dsr`, which silently fell back to the
      *unstressed* Deflated Sharpe — including when the stressed DSR was
      exactly zero, because `Decimal("0")` is falsy. That is the defect this
      function exists to prevent.
    - `lower_r` is None when the sample is too small for a bootstrap.
    - `mean_r` is None only when there are no trades at all.

    Returns a dict with `series`, `mean_r`, `lower_r`, `dsr` and `moments`, so
    a caller can render the inputs it passed rather than recomputing them.
    """
    stressed = [stressed_r(t, multiplier) for t in trades]
    if not stressed:
        return {"series": (), "mean_r": None, "lower_r": None, "dsr": None,
                "moments": None}
    mean_r = sum(stressed, Decimal("0")) / Decimal(len(stressed))
    lower_r = bootstrap_lower(stressed, draws=draws, seed=seed)
    moments = trade_moments(stressed)
    dsr = None
    if spread is not None and trials >= 2 and moments is not None \
            and moments["sharpe"] is not None:
        dsr = deflated_sharpe_ratio(
            moments["sharpe"], trials, spread, moments["count"],
            skew=moments["skew"], kurtosis=moments["kurtosis"])
    return {"series": tuple(stressed), "mean_r": mean_r, "lower_r": lower_r,
            "dsr": dsr, "moments": moments}


def summarise(trades):
    if not trades:
        return None
    values = [t["r"] for t in trades]
    mean_r = sum(values) / len(values)
    sd_r = _stdev(values)
    return {
        "count": len(values),
        "mean_r": mean_r,
        "stdev_r": sd_r,
        # Per-trade Sharpe. This, not mean R, is what the Deflated Sharpe
        # deflates: two candidates with the same mean R and different
        # volatility are not the same result.
        "sharpe_r": (mean_r / sd_r) if sd_r not in (None, Decimal("0"))
        else None,
        "win_rate": Decimal(sum(1 for v in values if v > 0)) / Decimal(len(values)),
        "median_stop_frac": sorted(t["stop_frac"] for t in trades)[len(trades) // 2],
        "median_bars": sorted(t["bars_held"] for t in trades)[len(trades) // 2],
        "long_r": sum((t["r"] for t in trades if t["side"] == "Buy"),
                      Decimal("0")),
        "short_r": sum((t["r"] for t in trades if t["side"] == "Sell"),
                       Decimal("0")),
    }


def bootstrap_lower(values, *, draws=2000, seed=7):
    """The 5th percentile of the mean, by resampling with replacement.

    A fixed seed so the report is reproducible: a bootstrap that changes every
    run cannot be cited.
    """
    import random

    if len(values) < 2:
        return None
    rng = random.Random(seed)
    means = []
    for _ in range(draws):
        sample = [values[rng.randrange(len(values))] for _ in values]
        means.append(sum(sample) / len(sample))
    means.sort()
    return means[int(Decimal("0.05") * Decimal(len(means) - 1))]


def _sha256_file(path):
    """Content hash of the bars file, for the trial key (T-E1)."""
    import hashlib
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=str(DEFAULT_DATA))
    parser.add_argument("--out", default=str(ROOT / "docs" / "evidence" / "BACKTEST_TREND.md"))
    parser.add_argument("--ledger", default=str(ROOT / "docs" / "evidence" / "trials.jsonl"),
                        help="the append-only trial ledger the DSR reads")
    parser.add_argument("--no-ledger", action="store_true",
                        help="do not record this run as a trial")
    args = parser.parse_args()

    bars = load_bars(args.data)
    rt_cost = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    trades = backtest(bars, rt_cost=rt_cost)
    stats = summarise(trades)

    # Record the trial before deflating it. The Deflated Sharpe needs the true
    # number of trials ever run, not this script's own loop, and a ledger that
    # is written after the DSR is computed cannot supply that.
    ledger = Ledger(args.ledger)
    # Guard: a test run may never append to the tracked ledger. The Maker's own
    # smoke run of this script did exactly that during the D41 Card B rework and
    # was restored by hash, which is a recovery, not a design. An evaluation
    # command whose default appends is one argument away from writing evidence
    # nobody reviewed, so the refusal is explicit and fail-closed rather than a
    # convention the caller has to remember.
    _in_test = bool(os.environ.get("PYTEST_CURRENT_TEST"))
    if _in_test and not args.no_ledger and ledger.path.resolve() == (
            ROOT / "docs" / "evidence" / "trials.jsonl").resolve():
        raise SystemExit(
            "refused: a test run must pass --no-ledger or a scratch --ledger; "
            "appending to the tracked ledger from a test is not permitted")
    if not args.no_ledger:
        ledger.append(Trial(
            dataset_id=Path(args.data).stem,
            spec_sha256="b1-trend-following-v1",
            cost_model_version="costs-v1",
            rule="trend_following",
            params=(("entry_lookback", str(ENTRY_LOOKBACK)),
                    ("exit_lookback", str(EXIT_LOOKBACK)),
                    ("ema_period", str(EMA_PERIOD))),
            setups=stats["count"],
            expectancy_r=stats["mean_r"],
            sharpe_r=stats["sharpe_r"],
            data_sha256=_sha256_file(args.data),
            note=f"{Path(args.data).name}"))

    trials = ledger.trial_count(rule="trend_following")
    # The Deflated Sharpe needs the dispersion of the *Sharpes* of the trials
    # that were searched. Feeding it the variance of mean R was a category
    # error: mean R and Sharpe differ by the return volatility, which varies
    # across candidates, so the two are not interchangeable.
    spread = trial_sharpe_variance(ledger.sharpes(rule="trend_following"))
    # Skew and kurtosis are measured on this candidate's own trade returns,
    # which is what the paper's variance-of-the-Sharpe-estimator term needs.
    # Passing the normal defaults would understate the estimator variance for
    # the fat-tailed, negatively-skewed distribution a trend follower produces.
    moments = trade_moments([t["r"] for t in trades])
    dsr = (deflated_sharpe_ratio(moments["sharpe"], trials, spread,
                                 moments["count"], skew=moments["skew"],
                                 kurtosis=moments["kurtosis"])
           if spread is not None and trials >= 2
           and moments["sharpe"] is not None else None)
    # V3 asks whether the chosen cell sits on a plateau. A neighbour is a
    # different parameter cell on the *same* data, so the filter is by dataset:
    # the same parameters on another symbol are a different test, not a
    # neighbouring cell, and counting them would let V3 pass on breadth of
    # symbols while saying nothing about parameter sensitivity.
    # The cell itself is not its own neighbour: including it would let V3 pass
    # on a single-cell family by counting that cell as evidence for itself.
    current = (("ema_period", str(EMA_PERIOD)),
               ("entry_lookback", str(ENTRY_LOOKBACK)),
               ("exit_lookback", str(EXIT_LOOKBACK)))
    neighbours = tuple(
        entry.expectancy_r for entry in ledger.entries()
        if entry.rule == "trend_following"
        and entry.dataset_id == Path(args.data).stem
        and entry.params != current)

    # The accounting header goes into the saved report, not only the console, so
    # a reader of the artifact can tell whether the run was recorded (B-2).
    # `--no-ledger` uses the exact required `NON_TRIAL: not counted` form.
    if args.no_ledger:
        audit = non_trial_header(NonTrial(
            "--no-ledger: this run is not recorded, so the Deflated Sharpe "
            "below does not deflate against it"))
    else:
        audit = (f"RECORDED: 1 B1 baseline trial appended to {args.ledger}")
    header = [audit, ""]
    lines = header + [
        "# B1 backtest: H4 trend following",
        "",
        "Generated by `scripts/backtest_trend.py`. Do not hand-edit.",
        "",
        f"Data: `{Path(args.data).name}`, {len(bars)} bars",
        f"Rule: {ENTRY_LOOKBACK}-bar Donchian entry, {EXIT_LOOKBACK}-bar "
        f"trailing exit, {EMA_PERIOD}-EMA filter",
        f"Cost: maker round-trip {rt_cost * 100:.3f}% of notional, charged once "
        f"per trade",
        "",
    ]

    if stats is None:
        lines += ["No trades. The rule never fired on this data.", ""]
        text = "\n".join(lines)
        print(text)
        Path(args.out).write_text(text + "\n", encoding="utf-8")
        return 1

    lines += [
        "## Result",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Trades | {stats['count']} |",
        f"| Mean net R | {stats['mean_r']:+.3f}R |",
        f"| Win rate | {stats['win_rate'] * 100:.1f}% |",
        f"| Median stop | {stats['median_stop_frac'] * 100:.3f}% of price |",
        f"| Median hold | {stats['median_bars']} bars |",
        f"| Long side total | {stats['long_r']:+.3f}R |",
        f"| Short side total | {stats['short_r']:+.3f}R |",
        f"| Trials in the ledger | {trials} |",
        f"| Deflated Sharpe | "
        f"{'n/a' if dsr is None else f'{dsr * 100:.1f}%'} |",
        "",
    ]

    # The gates, in order.
    values = [t["r"] for t in trades]

    # T-I8: V2 is defined as "mean R above 0 at 1.5x costs, bootstrap lower
    # bound above 0". Everything V2 needs is computed HERE, before any line
    # that renders it, so the report cannot read a value that was never
    # assigned. (The first version formatted the stressed mean in the result
    # table above this block and raised UnboundLocalError on every run with
    # trades; the caller regression in the tests now reaches this code path.)
    stressed = stressed_inputs(trades, V2_COST_MULTIPLIER, trials=trials,
                              spread=spread)
    stressed_mean = stressed["mean_r"]
    stressed_lower = stressed["lower_r"]
    stressed_dsr = stressed["dsr"]
    years = Decimal(len(bars)) * Decimal("4") / Decimal("24") / Decimal("365")

    # The stressed numbers are rendered only now, after they are computed, and
    # they are shown next to the verdict so a reader can see what V2 judged.
    lines += [
        f"| Mean net R at {V2_COST_MULTIPLIER}x cost | "
        f"{'n/a' if stressed_mean is None else f'{stressed_mean:+.3f}R'} |",
        f"| Bootstrap lower bound at {V2_COST_MULTIPLIER}x cost | "
        f"{'n/a' if stressed_lower is None else f'{stressed_lower:+.3f}R'} |",
        f"| Deflated Sharpe at {V2_COST_MULTIPLIER}x cost | "
        f"{'n/a' if stressed_dsr is None else f'{stressed_dsr * 100:.1f}%'} |",
        "",
    ]

    if stressed_mean is None or stressed_lower is None:
        # A missing stressed mean or bound is NO MEASUREMENT, not a negative
        # one. Substituting -1 (the old behaviour) manufactured a FAIL from
        # absence. The gate cannot express this itself: it takes `dsr` as
        # optional but parses mean and bound eagerly, so the caller states the
        # outcome rather than inventing inputs. No unstressed value is
        # substituted anywhere on this path.
        v2_result = GateResult(
            "V2", Verdict.UNDETERMINED,
            "no stressed measurement: the stressed mean or bootstrap lower "
            "bound is unavailable, so V2 cannot be judged", Decimal("0"),
            Decimal("0"))
    else:
        v2_result = v2_net_expectancy(stressed_mean, stressed_lower,
                                      stressed_dsr, trials)

    results = [
        v0_feasibility(rt_cost, stats["median_stop_frac"]),
        v1_sample(stats["count"], years, has_bull_leg=True, has_bear_leg=True),
        v2_result,
        v3_plateau(neighbours),
        # Calendar buckets are NOT a walk-forward: no parameter is fitted on a
        # train window and frozen before a test window. Passing them here would
        # report a V4 verdict the evidence does not support, so V4 is left
        # undetermined until scripts/walk_forward.py runs on this rule.
        v4_walk_forward(stats["mean_r"], ()),
        v5_concentration(values, side_results={
            "long": stats["long_r"], "short": stats["short_r"]}),
    ]
    verdicts, adopted = evaluate_all(results)

    lines += ["## The gates", "", "| Gate | Verdict | Detail |", "|---|---|---|"]
    for result in verdicts:
        lines.append(f"| {result.gate} | {result.verdict.value} | "
                     f"{result.detail} |")
    lines += ["", f"**Adopted: {'yes' if adopted else 'no'}.**", ""]
    # The sequence stops at the first gate that is not a pass, so a missing row
    # is a gate that was never reached. Saying that is the difference between a
    # reader knowing V4 was skipped and a reader assuming it was not run.
    if len(verdicts) < len(results):
        stopped = verdicts[-1]
        skipped = ", ".join(r.gate for r in results[len(verdicts):])
        lines += [
            f"The sequence stopped at {stopped.gate} ({stopped.verdict.value}), "
            f"so {skipped} were not evaluated. A gate after a non-pass would be "
            f"a verdict about a candidate that has already been rejected.",
            "",
        ]
    lines += [
        "## What this does not prove",
        "",
        "- **Funding is not included.** B1 holds across funding settlements and",
        "  this backtest charges fees and slippage only. The signed-funding",
        "  definition (T-V6) and the fill-reconstruction record (T-V7) are not",
        "  built, so a multi-day hold's funding cost is absent from every number",
        "  above, and the omission understates cost for a trend follower.",
        f"- The sample is one symbol over {years:.2f} years. V1 asks for three",
        "  years spanning a bull and a bear leg. Whether this data spans both is",
        "  asserted by the caller, not measured here, so treat the regime claim",
        "  as an assumption rather than as evidence.",
        f"- The Deflated Sharpe is computed over {trials} trial(s) in",
        "  `docs/evidence/trials.jsonl`. That count is only as honest as the ledger: a",
        "  grid cell that was run and never recorded is a trial the deflation",
        "  does not see, and the DSR would then be too generous.",
        "- V3 reads neighbour cells from the trial ledger. Run",
        "  `scripts/b1_grid.py` first; with no grid recorded for this dataset",
        "  V3 is undetermined.",
        "- V6 (drawdown) and V7 (forward demo) are not implemented here. A",
        "  positive expectancy says nothing about the worst run it contains.",
        "",
        "The honest reading: this is a measurement, not a verdict. It says",
        "whether B1 is worth the full gate sequence, which is exactly what the",
        "plan says the smoke baseline is for.",
        "",
    ]
    text = "\n".join(lines)
    print(text)
    Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
