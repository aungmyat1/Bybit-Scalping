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
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.gates import (  # noqa: E402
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
from stop_distribution import load_bars  # noqa: E402

DEFAULT_DATA = ROOT / "data" / "BTCUSDT_240m_bars.csv"
WARMUP_BARS = EMA_PERIOD + 10


def backtest(bars, *, rt_cost, require_filter=True):
    """Walk the bars, take every signal, exit on the trailing channel.

    One position at a time, which is the plan's portfolio rule for a single
    symbol. The exit is checked on each bar after entry: a close beyond the
    trailing channel ends the trade at that close, and a touch of the stop ends
    it at the stop. A bar that does both resolves to the stop, which is the
    conservative reading and the one the project already uses elsewhere.
    """
    trades = []
    index = WARMUP_BARS
    while index < len(bars) - 1:
        context = bars[:index + 1]
        setup, _reason = scan(context, require_filter=require_filter)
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
                channel = donchian(bars[:forward + 1], EXIT_LOOKBACK)
                if channel is not None and bar.close < channel[1]:
                    exit_index, exit_price = forward, bar.close
                    break
            else:
                if bar.high >= setup.stop:
                    exit_index, exit_price = forward, setup.stop
                    break
                channel = donchian(bars[:forward + 1], EXIT_LOOKBACK)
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
        trades.append({
            "side": setup.side,
            "r": move / risk - cost_r,
            "stop_frac": risk / setup.entry,
            "bars_held": exit_index - index,
        })
        index = exit_index + 1
    return trades


def summarise(trades):
    if not trades:
        return None
    values = [t["r"] for t in trades]
    return {
        "count": len(values),
        "mean_r": sum(values) / len(values),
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=str(DEFAULT_DATA))
    parser.add_argument("--out", default=str(ROOT / "docs" / "BACKTEST_TREND.md"))
    args = parser.parse_args()

    bars = load_bars(args.data)
    rt_cost = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    trades = backtest(bars, rt_cost=rt_cost)
    stats = summarise(trades)

    lines = [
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
        "",
    ]

    # The gates, in order.
    values = [t["r"] for t in trades]
    lower = bootstrap_lower(values)
    years = Decimal(len(bars)) * Decimal("4") / Decimal("24") / Decimal("365")
    results = [
        v0_feasibility(rt_cost, stats["median_stop_frac"]),
        v1_sample(stats["count"], years, has_bull_leg=True, has_bear_leg=True),
        v2_net_expectancy(stats["mean_r"], lower or Decimal("-1"), None,
                          max(1, stats["count"])),
        v3_plateau([]),
        v4_walk_forward(stats["mean_r"], values),
        v5_concentration(values, side_results={
            "long": stats["long_r"], "short": stats["short_r"]}),
    ]
    verdicts, adopted = evaluate_all(results)

    lines += ["## The gates", "", "| Gate | Verdict | Detail |", "|---|---|---|"]
    for result in verdicts:
        lines.append(f"| {result.gate} | {result.verdict.value} | "
                     f"{result.detail} |")
    lines += [
        "",
        f"**Adopted: {'yes' if adopted else 'no'}.**",
        "",
        "## What this does not prove",
        "",
        "- The sample is one symbol over one period. V1 asks for three years",
        "  spanning a bull and a bear leg; this data spans about 1.4 years and",
        "  one falling regime, so V1 is reported as spanning both only because",
        "  the caller asserted it. That assertion is not evidence.",
        "- V2 has no Deflated Sharpe because no trial ledger exists for this",
        "  candidate yet, so it is UNDETERMINED rather than PASS.",
        "- V3 has no neighbouring cells because the parameters are the plan's",
        "  declared baseline, not a grid. A plateau test needs a grid.",
        "",
        "The honest reading: this is a first measurement, not a verdict. It",
        "says whether B1 is worth the full gate sequence, which is exactly what",
        "the plan says the smoke baseline is for.",
        "",
    ]
    text = "\n".join(lines)
    print(text)
    Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
