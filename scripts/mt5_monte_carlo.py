"""Monte Carlo on MT5 Tester deals: drawdown and losing-streak distributions.

Gate V6 asks one question: is the modelled worst-case drawdown inside the
owner's tolerance? A single backtest answers it with one ordering of the same
trades, and the ordering is the one thing a backtest cannot know. This script
re-orders the trades many times and reports the distribution of the maximum
drawdown, so V6 is decided on a percentile rather than on luck.

Every result is in **R**, never in account currency and never in lots. R is the
trade's own risk: the distance from its entry to its own stop. A result in
currency would change with the account size and a result in lots with the
contract, and neither is a property of the rule.

Inputs (one of):

- `--trades B1_trades_<symbol>.csv` — the EA's own export. R comes straight
  from the prices and the trade's stop.
- `--report <Tester report .xml or .html>` — the Tester's deals table. The
  report carries money, not risk, so `--stops B1_trades_<symbol>.csv` must
  supply the stop distances; trades are paired by side in chronological order
  (the EA holds one position at a time). A count mismatch refuses rather than
  pairing the wrong stop with the wrong trade.

ENGINEERING_ONLY (D28, D29). VT BTCUSD failed D0, so nothing here is a trial,
a gate result or a ledger row. A drawdown distribution says how the rule
behaves on the history it was measured on; it says nothing about whether the
rule has an edge.

Usage:
    python scripts/mt5_monte_carlo.py --trades B1_trades_BTCUSD.csv
    python scripts/mt5_monte_carlo.py --report report.html \
        --stops B1_trades_BTCUSD.csv --tolerance-r 20
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import random
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

# The EA writes its exports with `FileOpen`, whose encoding depends on the
# terminal (FILE_ANSI is requested, FILE_UNICODE is the default). The parity
# script already owns the rule for reading them, so this imports it rather than
# writing a second, subtly different decoder.
from b1_mt5_parity import _open_csv  # noqa: E402
from bybit_ai_exec.gates import v6_drawdown  # noqa: E402
from bybit_ai_exec.mt5_backtest import (  # noqa: E402
    Mt5BacktestError,
    parse_report,
    reconstruct_trades,
    to_decimal,
)

DEFAULT_N = 2000
DEFAULT_SEED = 7
TRADE_COLUMNS = ["signal_time", "side", "reference_entry", "stop",
                 "exit_time", "exit_price", "exit_reason"]
LONG_SIDES = {"buy", "long"}
SHORT_SIDES = {"sell", "short"}


class MonteCarloError(RuntimeError):
    """An input that cannot be evaluated. Never degraded to a default."""


def sha256_file(path):
    """Content hash of the input, so a result can be tied to its file."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _side(text):
    side = str(text).strip().lower()
    if side in LONG_SIDES:
        return "long"
    if side in SHORT_SIDES:
        return "short"
    raise MonteCarloError(f"unknown side: {text!r}")


def read_trades(path):
    """The EA's trades as `{side, risk, r}`, R from each trade's own stop.

    `risk` is the price distance from the reference entry to the stop, which is
    the trade's own unit of risk. A non-positive risk is refused: it would make
    R undefined, and a zero stop is a rule defect, not a data quirk.
    """
    path = Path(path)
    if not path.is_file():
        raise MonteCarloError(f"trades file not found: {path}")
    out = []
    with _open_csv(path) as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != TRADE_COLUMNS:
            raise MonteCarloError(
                f"{path.name}: columns are {reader.fieldnames}, expected "
                f"{TRADE_COLUMNS}")
        for row in reader:
            side = _side(row["side"])
            entry = Decimal(row["reference_entry"])
            stop = Decimal(row["stop"])
            exit_price = Decimal(row["exit_price"])
            risk = abs(entry - stop)
            if risk <= 0:
                raise MonteCarloError(
                    f"{path.name}: {row['signal_time']} has a non-positive "
                    f"stop distance ({entry} to {stop})")
            move = (exit_price - entry) if side == "long" else (entry - exit_price)
            out.append({"side": side, "risk": risk, "r": move / risk})
    if not out:
        raise MonteCarloError(f"{path.name}: no trades")
    return out


def _entry_exit_prices(trade, by_id):
    """The first entry deal's price and the last exit deal's price."""
    ins = [by_id[d["deal"]] for d in trade.deals if d["direction"] == "in"]
    outs = [by_id[d["deal"]] for d in trade.deals if d["direction"] != "in"]
    if not ins or not outs:
        raise MonteCarloError(
            f"trade at {trade.open_time}: no entry or no exit deal")
    return to_decimal(ins[0]["Price"]), to_decimal(outs[-1]["Price"])


def read_report(path, *, stops, symbol=None):
    """R per trade from a Tester report, using the paired stop distances.

    Returns `(values, header)`. The report supplies the prices; `stops` (the
    EA's trades export) supplies each trade's own risk. Pairing is by side in
    chronological order, which is exact while the EA holds one position at a
    time; a shortfall refuses instead of guessing.
    """
    try:
        report = parse_report(path)
        deals = report["deals"]
        if symbol:
            deals = [d for d in deals if d["Symbol"].upper() == symbol.upper()]
        trades, still_open, _other = reconstruct_trades(deals)
    except Mt5BacktestError as exc:
        raise MonteCarloError(str(exc)) from exc
    if still_open:
        raise MonteCarloError(
            f"{len(still_open)} position(s) still open at report end; refusing")
    if not trades:
        raise MonteCarloError(f"{Path(path).name}: no trades")

    by_id = {d["Deal"]: d for d in deals}
    pool = {"long": [], "short": []}
    for row in read_trades(stops):
        pool[row["side"]].append(row["risk"])

    values = []
    for trade in trades:
        entry, exit_price = _entry_exit_prices(trade, by_id)
        if not pool[trade.side]:
            raise MonteCarloError(
                f"no stop distance left for the {trade.side} trade at "
                f"{trade.open_time}; the stops export does not cover the report")
        risk = pool[trade.side].pop(0)
        move = (exit_price - entry) if trade.side == "long" else (entry - exit_price)
        values.append(move / risk)
    return values, report["header"]


def max_drawdown_r(values):
    """Worst peak-to-trough decline of the cumulative R curve, in R."""
    peak, worst, run = Decimal(0), Decimal(0), Decimal(0)
    for value in values:
        run += value
        if run > peak:
            peak = run
        if peak - run > worst:
            worst = peak - run
    return worst


def longest_losing_streak(values):
    """The longest run of consecutive losing trades."""
    best = run = 0
    for value in values:
        run = run + 1 if value < 0 else 0
        if run > best:
            best = run
    return best


def _percentile(values, pct):
    """Nearest-rank percentile, the same convention as `bootstrap_lower`."""
    if not values:
        return None
    return values[int(Decimal(pct) * Decimal(len(values) - 1))]


def simulate(values, *, n=DEFAULT_N, seed=DEFAULT_SEED,
             slippage_noise_r=Decimal("0")):
    """Shuffle the trade order `n` times and describe the drawdown distribution.

    `slippage_noise_r` adds uniform noise in `[-x, +x]` R to every trade on
    every shuffle, which is how a fill worse than modelled is stress-tested.
    It defaults to 0 and is never guessed: the caller passes it.
    """
    if not values:
        raise MonteCarloError("no trades to shuffle")
    if n < 1:
        raise MonteCarloError(f"n must be at least 1, got {n}")
    noise = Decimal(str(slippage_noise_r))
    if noise < 0:
        raise MonteCarloError(f"slippage noise must be >= 0, got {noise}")

    rng = random.Random(seed)
    drawdowns, streaks = [], []
    for _ in range(n):
        order = list(values)
        rng.shuffle(order)
        if noise > 0:
            bound = float(noise)
            order = [v + Decimal(str(rng.uniform(-bound, bound))) for v in order]
        drawdowns.append(max_drawdown_r(order))
        streaks.append(longest_losing_streak(order))
    drawdowns.sort()
    streaks.sort()
    return {
        "n": n, "seed": seed, "trades": len(values),
        "slippage_noise_r": noise,
        "p50_max_drawdown_r": _percentile(drawdowns, "0.50"),
        "p95_max_drawdown_r": _percentile(drawdowns, "0.95"),
        "p99_max_drawdown_r": _percentile(drawdowns, "0.99"),
        "worst_max_drawdown_r": drawdowns[-1],
        "longest_losing_streak": streaks[-1],
        "p95_longest_losing_streak": _percentile(streaks, "0.95"),
        "median_longest_losing_streak": _percentile(streaks, "0.50"),
    }


def source_label(header=None, *, explicit=None):
    """`(label, reason)` for the ENGINEERING_ONLY banner.

    Fail closed: only a source that is positively identified as *not* VT would
    lift the label, and this script cannot prove D0 cleanliness, so every input
    is labelled ENGINEERING_ONLY. The reason names what was found.
    """
    if explicit:
        return "ENGINEERING_ONLY", f"source declared as {explicit}"
    header = header or {}
    company = (header.get("company") or "").strip()
    server = (header.get("server") or "").strip()
    found = ", ".join(part for part in (company, server) if part)
    if found:
        return "ENGINEERING_ONLY", f"source {found}"
    return "ENGINEERING_ONLY", "source not identified in the input"


def render(result, *, source, digest, label, reason, verdict=None):
    """The report text. Every number is R; the label is never omitted."""
    L = []
    a = L.append
    a("# MT5 Monte Carlo (ENGINEERING_ONLY)")
    a("")
    a(f"- Input: `{source}` sha256 `{digest}`")
    a(f"- Trades: {result['trades']}; shuffles N={result['n']}, "
      f"seed {result['seed']}")
    a(f"- Slippage noise: {result['slippage_noise_r']}R per trade")
    a(f"- Label: **{label}** ({reason})")
    a("")
    a("| statistic | R |")
    a("|---|---:|")
    a(f"| p50 max drawdown | {result['p50_max_drawdown_r']:.3f} |")
    a(f"| p95 max drawdown | {result['p95_max_drawdown_r']:.3f} |")
    a(f"| p99 max drawdown | {result['p99_max_drawdown_r']:.3f} |")
    a(f"| worst max drawdown | {result['worst_max_drawdown_r']:.3f} |")
    a("")
    a(f"Longest losing streak: {result['longest_losing_streak']} "
      f"(p95 {result['p95_longest_losing_streak']}, "
      f"median {result['median_longest_losing_streak']}).")
    a("")
    if verdict is None:
        a("V6 not evaluated (no owner tolerance).")
    else:
        a(verdict.line())
    a("")
    a("A drawdown distribution describes the ordering risk of the trades that "
      "were measured. It is not an edge claim and it is not a gate result.")
    return "\n".join(L) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--trades", help="the EA's B1_trades_<symbol>.csv")
    source.add_argument("--report", help="an MT5 Tester report (.xml or .html)")
    parser.add_argument("--stops", help="B1_trades_<symbol>.csv, required with "
                                        "--report (supplies each trade's stop)")
    parser.add_argument("--symbol", help="only this symbol, for --report")
    parser.add_argument("--n", type=int, default=DEFAULT_N)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--slippage-noise-r", default="0",
                        help="uniform noise in +/- this many R per trade")
    parser.add_argument("--tolerance-r",
                        help="the owner's V6 drawdown tolerance, in R")
    parser.add_argument("--source-label",
                        help="what the input is, when the file cannot say")
    parser.add_argument("--out", help="write the report here as well")
    args = parser.parse_args()

    try:
        if args.report:
            if not args.stops:
                raise MonteCarloError(
                    "--report needs --stops: the Tester report carries money, "
                    "not risk, and R needs the trade's own stop distance")
            values, header = read_report(args.report, stops=args.stops,
                                         symbol=args.symbol)
            path = args.report
        else:
            values = [row["r"] for row in read_trades(args.trades)]
            header = None
            path = args.trades
        result = simulate(values, n=args.n, seed=args.seed,
                          slippage_noise_r=args.slippage_noise_r)
    except MonteCarloError as exc:
        print(f"mt5_monte_carlo: {exc}", file=sys.stderr)
        return 2

    verdict = None
    if args.tolerance_r is not None:
        verdict = v6_drawdown(result["p95_max_drawdown_r"], args.tolerance_r)
    label, reason = source_label(header, explicit=args.source_label)
    text = render(result, source=path, digest=sha256_file(path), label=label,
                  reason=reason, verdict=verdict)
    print(text, end="")
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
