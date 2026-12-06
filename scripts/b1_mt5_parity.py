"""Compare the B1 MQL5 EA's trades with the Python backtest, trade for trade.

The EA (`mt5/strategies/B1/B1_Trend_EA.mq5`) exports two CSVs on deinit:

- `B1_bars_<symbol>.csv` — every closed bar it used, in the project's format;
- `B1_trades_<symbol>.csv` — one row per trade it took.

This script reads both, runs `scripts/backtest_trend.py::backtest` on the
**exported** bars, and compares the two trade lists. Running the Python rule on
the EA's own bars is what makes the comparison meaningful: it removes the data
as a source of difference, so any remaining difference is a rule difference.

What is compared, and why each field:

| Field | Why it must match |
|---|---|
| signal time | the same bar produced the signal |
| side | the same direction |
| exit time | the same bar ended the trade |
| exit reason | STOP vs TRAIL vs END is a rule branch, not a detail |
| reference entry, stop, exit price | within one point, because the EA logs `_Digits`-rounded prices and the Python side carries full precision |

The exit *reason* is the field that catches the subtle defects. A trade that
exits at the same price on the same bar for a different reason means the two
implementations disagree about which branch fired — for example the stop and the
trailing channel both triggering, where the rule says the stop wins.

ENGINEERING_ONLY (D28): a pass here says the two implementations agree. It says
nothing about whether B1 is profitable, and it never feeds a gate or the ledger.

Usage:
    python scripts/b1_mt5_parity.py --bars B1_bars_BTCUSD.csv \
                                     --trades B1_trades_BTCUSD.csv
    python scripts/b1_mt5_parity.py --bars ... --trades ... --server-offset 0
"""
from __future__ import annotations

from bybit_ai_exec.accounting import NonTrial, non_trial_header  # noqa: E402
import argparse
import csv
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from backtest_trend import backtest  # noqa: E402
from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.edgelab import funnel  # noqa: E402
from bybit_ai_exec.strategy.opening_range_fade import Bar  # noqa: E402

# Tolerance on prices, in *points*, not in price units. A point is the broker's
# smallest price increment (`SYMBOL_POINT`), which for BTCUSD is not 1: a
# five-digit or three-digit quote has a point of 0.01 or 0.001. A hard-coded
# tolerance of 1 would pass a difference of a whole dollar on a three-digit
# symbol, which is far larger than any rounding the EA can introduce.
#
# The EA writes `_Digits`-rounded values and the Python side carries full
# precision, so the expected difference is at most half a point per price. Two
# points is the allowance; anything larger is a real difference.
DEFAULT_TOLERANCE_POINTS = Decimal("2")


def tolerance_for(point, *, points=DEFAULT_TOLERANCE_POINTS):
    """The price tolerance for a broker whose smallest increment is `point`."""
    point = Decimal(str(point))
    if point <= 0:
        raise ParityError(f"point size must be positive, got {point}")
    return point * points

# The columns the EA writes, in order. A file with different columns is not an
# export from this EA, and guessing would hide that.
BAR_COLUMNS = ["bar_open_utc", "open", "high", "low", "close", "volume",
               "turnover"]
TRADE_COLUMNS = ["signal_time", "side", "reference_entry", "stop",
                 "exit_time", "exit_price", "exit_reason"]
FUNNEL_COLUMNS = ["bar_time", "phase_reached", "reject_rule"]

# The EA's default cell (D29). A non-default cell must be passed explicitly on
# both sides, so a parity run can never compare two different cells by accident.
DEFAULT_ENTRY = 55
DEFAULT_EXIT = 20
DEFAULT_EMA = 200


class ParityError(RuntimeError):
    """The comparison cannot be made, as opposed to having failed."""


def _parse_time(text, *, offset_hours=0):
    """Parse an EA timestamp and shift it to UTC.

    The EA writes server time. `offset_hours` is the broker server's offset from
    UTC, which the owner supplies; it is not guessed, because a wrong offset
    would shift every trade and look like a rule difference.
    """
    text = text.strip().replace(" ", "T")
    for fmt in ("%Y.%m.%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y.%m.%dT%H:%M",
                "%Y-%m-%dT%H:%M"):
        try:
            naive = datetime.strptime(text, fmt)
            break
        except ValueError:
            continue
    else:
        raise ParityError(f"unparseable timestamp: {text!r}")
    return (naive - timedelta(hours=offset_hours)).replace(tzinfo=timezone.utc)


def _open_csv(path):
    """Open an EA export whatever encoding the terminal wrote.

    `FileOpen` defaults to FILE_UNICODE, which is UTF-16LE with a BOM. The EA
    asks for FILE_ANSI, but a terminal that ignores the flag, or a file copied
    through a tool that re-encodes it, must not turn into a wall of NUL bytes
    and a confusing parse error. The BOM decides; a file with no BOM is read as
    UTF-8.
    """
    raw = Path(path).read_bytes()
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return open(path, newline="", encoding="utf-16")
    if raw.startswith(b"\xef\xbb\xbf"):
        return open(path, newline="", encoding="utf-8-sig")
    # A UTF-16 file without a BOM shows up as NUL bytes in the first line.
    if b"\x00" in raw[:200]:
        return open(path, newline="", encoding="utf-16-le")
    return open(path, newline="", encoding="utf-8")


def read_bars(path, *, offset_hours=0):
    """The EA's exported bars, oldest first, as `Bar` objects."""
    path = Path(path)
    if not path.is_file():
        raise ParityError(f"bars file not found: {path}")
    with _open_csv(path) as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != BAR_COLUMNS:
            raise ParityError(
                f"{path.name}: columns are {reader.fieldnames}, expected "
                f"{BAR_COLUMNS}")
        bars = []
        for row in reader:
            bars.append(Bar(
                _parse_time(row["bar_open_utc"], offset_hours=offset_hours),
                Decimal(row["open"]), Decimal(row["high"]),
                Decimal(row["low"]), Decimal(row["close"])))
    if not bars:
        raise ParityError(f"{path.name}: no bars")
    bars.sort(key=lambda b: b.open_utc)
    return bars


def read_trades(path, *, offset_hours=0):
    """The EA's trades, in the order it wrote them."""
    path = Path(path)
    if not path.is_file():
        raise ParityError(f"trades file not found: {path}")
    with _open_csv(path) as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != TRADE_COLUMNS:
            raise ParityError(
                f"{path.name}: columns are {reader.fieldnames}, expected "
                f"{TRADE_COLUMNS}")
        trades = []
        for row in reader:
            trades.append({
                "signal_time": _parse_time(row["signal_time"],
                                           offset_hours=offset_hours),
                "side": row["side"].strip(),
                "reference_entry": Decimal(row["reference_entry"]),
                "stop": Decimal(row["stop"]),
                "exit_time": _parse_time(row["exit_time"],
                                         offset_hours=offset_hours),
                "exit_price": Decimal(row["exit_price"]),
                "exit_reason": row["exit_reason"].strip().upper(),
            })
    return trades


def read_funnel(path, *, offset_hours=0):
    """The EA's funnel export: `{bar_open_utc: rule_id}` for every scanned bar.

    The value is the first-reject rule id (or PASS). A bar that appears twice,
    or with an unknown id, is refused rather than silently coalesced: a funnel
    with a hole in it cannot be compared to the Python funnel without inventing
    the missing rows.
    """
    path = Path(path)
    if not path.is_file():
        raise ParityError(f"funnel file not found: {path}")
    known = set(funnel.RULE_IDS.values()) | {funnel.PASS_ID,
                                             funnel.EXECUTION_ID}
    out = {}
    with _open_csv(path) as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != FUNNEL_COLUMNS:
            raise ParityError(
                f"{path.name}: columns are {reader.fieldnames}, expected "
                f"{FUNNEL_COLUMNS}")
        for row in reader:
            when = _parse_time(row["bar_time"], offset_hours=offset_hours)
            rule = row["reject_rule"].strip()
            if rule not in known:
                raise ParityError(f"{path.name}: unknown rule id {rule!r}")
            if when in out:
                raise ParityError(
                    f"{path.name}: {when} logged twice (parity requires one "
                    f"row per scanned bar)")
            out[when] = rule
    if not out:
        raise ParityError(f"{path.name}: no funnel rows")
    return out


def python_funnel(bars, *, rt_cost=None, entry_lookback=DEFAULT_ENTRY,
                  exit_lookback=DEFAULT_EXIT, ema_period=DEFAULT_EMA):
    """The Python funnel's first-reject rule id per scanned bar, as the EA logs.

    Returns `{bar_open_utc: rule_id}` over exactly the bars `run_funnel` scans
    (its candidate list), which is the range the EA's `firstScanIndex` covers.
    A trade row is `PASS`; every reject is the rule id for its phase. This is
    the Python side of the per-bar funnel parity, not a summary of it.
    """
    rt_cost = rt_cost if rt_cost is not None else round_trip_cost(
        entry_is_maker=True, exit_is_maker=True)
    candidates, _trades = funnel.run_funnel(
        bars, rt_cost=rt_cost, entry_lookback=entry_lookback,
        exit_lookback=exit_lookback, ema_period=ema_period)
    out = {}
    for cand in candidates:
        when = bars[cand.index].open_utc
        out[when] = funnel.PASS_ID if not cand.rejected \
            else funnel.RULE_IDS[cand.reason]
    return out


def compare_funnel(ea_funnel, py_funnel):
    """Per-bar and per-phase differences between the two funnels.

    Trade-level parity can pass while the two implementations disagree about
    *why* the quiet bars were quiet — which is precisely the defect the funnel
    export exists to catch. This compares the rule id on every scanned bar and
    then the per-phase counts, so a single wrong reject id is a FAIL.
    """
    problems = []
    only_ea = sorted(set(ea_funnel) - set(py_funnel))
    only_py = sorted(set(py_funnel) - set(ea_funnel))
    if only_ea or only_py:
        problems.append(
            f"scanned-bar set differs: {len(only_ea)} only in the EA, "
            f"{len(only_py)} only in Python")
        for when in only_ea[:3]:
            problems.append(f"  EA scanned {when} ({ea_funnel[when]}), "
                            f"Python did not")
        for when in only_py[:3]:
            problems.append(f"  Python scanned {when} ({py_funnel[when]}), "
                            f"the EA did not")
    for when in sorted(set(ea_funnel) & set(py_funnel)):
        if ea_funnel[when] != py_funnel[when]:
            problems.append(
                f"{when}: reject rule {ea_funnel[when]} vs {py_funnel[when]}")
    ea_counts = _phase_counts(ea_funnel)
    py_counts = _phase_counts(py_funnel)
    for phase in sorted(set(ea_counts) | set(py_counts)):
        if ea_counts.get(phase, 0) != py_counts.get(phase, 0):
            problems.append(
                f"phase {phase} count differs: EA {ea_counts.get(phase, 0)}, "
                f"Python {py_counts.get(phase, 0)}")
    return problems


_PHASE_OF_RULE = {
    "FLAT_V1": "CONTEXT",
    "HISTORY_READY_V1": "CONTEXT",
    "DONCHIAN55_BREAKOUT_V1": "LOCATION",
    "EMA200_ALIGNED_V1": "TRIGGER",
    "STOP_POSITIVE_V1": "RISK",
    "FILL_AT_SIGNAL_CLOSE_V1": "EXECUTION",
    "PASS": "OUTCOME",
}


def _phase_counts(funnel_map):
    counts = {}
    for rule in funnel_map.values():
        phase = _PHASE_OF_RULE.get(rule, "UNKNOWN")
        counts[phase] = counts.get(phase, 0) + 1
    return counts


def python_trades(bars, *, rt_cost=None, entry_lookback=DEFAULT_ENTRY,
                  exit_lookback=DEFAULT_EXIT, ema_period=DEFAULT_EMA):
    """The Python rule's trades on the same bars, in the EA's record shape.

    The exit reason is derived here rather than read from the Python trade dict,
    which does not carry one. The derivation mirrors `backtest`: a trade whose
    exit price equals the stop exited on the stop; a trade that ended on the
    last bar without touching the stop is END; anything else is the trailing
    channel.

    `entry_lookback`, `exit_lookback` and `ema_period` are the D29 cell. They
    default to the frozen 55/20/200, so a caller that passes nothing compares
    the frozen rule.
    """
    rt_cost = rt_cost if rt_cost is not None else round_trip_cost(
        entry_is_maker=True, exit_is_maker=True)
    raw = backtest(bars, rt_cost=rt_cost, entry_lookback=entry_lookback,
                   exit_lookback=exit_lookback, ema_period=ema_period)
    out = []
    for trade in raw:
        entry_index = next(i for i, b in enumerate(bars)
                           if b.open_utc == trade["entry_utc"])
        exit_index = entry_index + trade["bars_held"]
        exit_bar = bars[exit_index]
        side = trade["side"]
        # Recover the stop from the entry bar's channel, the same way the rule
        # set it. `stop_frac` is risk/entry, so the stop is recoverable exactly.
        entry_price = bars[entry_index].close
        risk = trade["stop_frac"] * entry_price
        stop = entry_price - risk if side == "Buy" else entry_price + risk
        # The order of these branches is the rule, not a convenience. A bar
        # that both touches the stop and closes beyond the channel resolves to
        # the stop, so the stop test must come first. A trade that ran to the
        # last bar without touching the stop is END, whatever the channel says:
        # `backtest` marks it at the last close and never evaluates an exit on
        # that bar.
        # The classification, in the order the rule applies it.
        #
        # `backtest` never scans for an exit on the last bar: its loop is
        # `for forward in range(index + 1, len(bars))`, so the last bar *is*
        # scanned, but a trade that reaches the end without an exit is then
        # marked at `bars[-1].close`. The two cases are therefore:
        #
        #   - the stop was touched on the exit bar            -> STOP
        #   - the exit bar is the last bar and the close was
        #     beyond the channel                              -> TRAIL
        #   - the exit bar is the last bar and the close was
        #     not beyond the channel                          -> END
        #
        # The earlier version tested `exit_index == len(bars) - 1` before the
        # channel, so a trade that genuinely trailed out on the final bar was
        # labelled END. The Checker caught that. The channel test must come
        # before the END fallback, and the stop test before both.
        if _touched(exit_bar, side, stop):
            reason, price = "STOP", stop
        elif _beyond_channel(bars, exit_index, side, lookback=exit_lookback):
            reason, price = "TRAIL", exit_bar.close
        elif exit_index == len(bars) - 1:
            reason, price = "END", bars[-1].close
        else:
            # Unreachable for a trade `backtest` produced: a non-final exit bar
            # that neither stopped nor breached the channel would mean the
            # backtest exited without a rule firing. Raising is better than
            # inventing a label.
            raise ParityError(
                f"trade at {trade['entry_utc']} exited on "
                f"{exit_bar.open_utc} with no rule firing")
        out.append({
            "signal_time": trade["entry_utc"],
            "side": side,
            "reference_entry": entry_price,
            "stop": stop,
            "exit_time": exit_bar.open_utc,
            "exit_price": price,
            "exit_reason": reason,
        })
    return out


def _beyond_channel(bars, index, side, *, lookback=20):
    """Whether the close at `index` is beyond the prior `lookback` channel.

    This is the same test `backtest` applies: the channel is the range of the
    bars *before* `index`, and a long exits when the close is below its lower
    bound, a short when above its upper bound.
    """
    if index < lookback:
        return False
    window = bars[index - lookback:index]
    if side == "Buy":
        return bars[index].close < min(b.low for b in window)
    return bars[index].close > max(b.high for b in window)


def _touched(bar, side, stop):
    return bar.low <= stop if side == "Buy" else bar.high >= stop


def compare(ea_trades, py_trades, *, tolerance):
    """Every difference between the two trade lists, as readable strings.

    An empty list means parity. The comparison is positional: trade *n* of the
    EA must be trade *n* of Python. A missing or extra trade is reported as
    such rather than shifting every later comparison, because a shifted list
    would otherwise produce a wall of spurious price differences.
    """
    problems = []
    if len(ea_trades) != len(py_trades):
        problems.append(
            f"trade count differs: EA {len(ea_trades)}, Python {len(py_trades)}")
    for index in range(min(len(ea_trades), len(py_trades))):
        ea, py = ea_trades[index], py_trades[index]
        label = f"trade {index + 1}"
        if ea["signal_time"] != py["signal_time"]:
            problems.append(
                f"{label}: signal time {ea['signal_time']} vs {py['signal_time']}")
        if ea["side"] != py["side"]:
            problems.append(f"{label}: side {ea['side']} vs {py['side']}")
        if ea["exit_time"] != py["exit_time"]:
            problems.append(
                f"{label}: exit time {ea['exit_time']} vs {py['exit_time']}")
        if ea["exit_reason"] != py["exit_reason"]:
            problems.append(
                f"{label}: exit reason {ea['exit_reason']} vs {py['exit_reason']}")
        for field in ("reference_entry", "stop", "exit_price"):
            if abs(ea[field] - py[field]) > tolerance:
                problems.append(
                    f"{label}: {field} {ea[field]} vs {py[field]} "
                    f"(tolerance {tolerance})")
    return problems


def render(ea_trades, py_trades, problems, *, funnel_problems=None,
           ea_funnel=None, py_funnel=None):
    """A table of the comparison, for the report."""
    funnel_problems = funnel_problems or []
    lines = ["# B1 MT5 parity", "",
             "ENGINEERING_ONLY (D28, D29). A pass says the two implementations "
             "agree; it says nothing about profitability.", "",
             f"EA trades: {len(ea_trades)}. Python trades: {len(py_trades)}.", ""]
    if ea_funnel is not None and py_funnel is not None:
        lines += [
            f"Funnel bars: EA {len(ea_funnel)}, Python {len(py_funnel)}.", ""]
    if not problems and not funnel_problems:
        lines.append("**PARITY: PASS** — every trade and every funnel reject "
                     "matches.")
        return "\n".join(lines) + "\n"
    total = len(problems) + len(funnel_problems)
    lines.append(f"**PARITY: FAIL** — {total} difference(s).")
    lines.append("")
    if problems:
        lines.append("## Trades")
        lines.append("")
        lines.append("| # | Difference |")
        lines.append("|---|---|")
        for index, problem in enumerate(problems, start=1):
            lines.append(f"| {index} | {problem} |")
        lines.append("")
    if funnel_problems:
        lines.append("## Funnel (first-reject rule id per scanned bar)")
        lines.append("")
        lines.append("| # | Difference |")
        lines.append("|---|---|")
        for index, problem in enumerate(funnel_problems, start=1):
            lines.append(f"| {index} | {problem} |")
        lines.append("")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bars", required=True)
    parser.add_argument("--trades", required=True)
    parser.add_argument("--server-offset", type=int, default=0,
                        help="broker server offset from UTC, in hours")
    parser.add_argument("--point", required=True,
                        help="the broker's SYMBOL_POINT, e.g. 0.01 for a "
                             "two-digit BTCUSD quote. Required: a tolerance "
                             "guessed from the price is not a tolerance.")
    parser.add_argument("--tolerance-points", type=Decimal,
                        default=DEFAULT_TOLERANCE_POINTS,
                        help="how many points of rounding to allow")
    parser.add_argument("--out", default=None,
                        help="write the report here as well as printing it")
    parser.add_argument("--entry", type=int, default=DEFAULT_ENTRY,
                        help="entry channel (D29 cell; default 55)")
    parser.add_argument("--exit", dest="exit_lookback", type=int,
                        default=DEFAULT_EXIT,
                        help="exit channel (D29 cell; default 20)")
    parser.add_argument("--ema", type=int, default=DEFAULT_EMA,
                        help="EMA period (D29 cell; default 200)")
    parser.add_argument("--funnel", default=None,
                        help="the EA's B1_funnel_<symbol>.csv, to compare "
                             "per-phase counts and per-bar reject ids with the "
                             "Python funnel")
    args = parser.parse_args()

    cell = dict(entry_lookback=args.entry, exit_lookback=args.exit_lookback,
                ema_period=args.ema)
    if min(cell.values()) < 1:
        print("BLOCKED: entry, exit and ema must each be >= 1", file=sys.stderr)
        return 2

    try:
        bars = read_bars(args.bars, offset_hours=args.server_offset)
        ea_trades = read_trades(args.trades, offset_hours=args.server_offset)
        ea_funnel = (read_funnel(args.funnel, offset_hours=args.server_offset)
                     if args.funnel else None)
    except ParityError as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 2

    try:
        tolerance = tolerance_for(args.point, points=args.tolerance_points)
    except (ParityError, ArithmeticError) as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 2

    py_trades = python_trades(bars, **cell)
    problems = compare(ea_trades, py_trades, tolerance=tolerance)
    funnel_problems, py_funnel = [], None
    if ea_funnel is not None:
        py_funnel = python_funnel(bars, **cell)
        funnel_problems = compare_funnel(ea_funnel, py_funnel)
    text = render(ea_trades, py_trades, problems, funnel_problems=funnel_problems,
                  ea_funnel=ea_funnel, py_funnel=py_funnel)
    print(non_trial_header(NonTrial(
        "MT5 engineering parity under D25/D28/D29; every result is "
        "ENGINEERING_ONLY and never feeds a gate or the ledger (T-I7)")))
    print()
    print(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    return 0 if not problems and not funnel_problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
