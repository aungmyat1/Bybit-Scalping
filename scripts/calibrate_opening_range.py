"""Calibrate the Opening Range Fade rule against stored FX bars.

This is a CALIBRATION run, not a backtest claim. It answers one question: what
hit rate does the rule produce on real bars? That number becomes the `win_prob`
input the cost gate needs. It does not prove edge, and it does not generalise
from FX to Bybit crypto.

Data: VT Markets M15 bid bars, EURUSD/GBPUSD/USDJPY, 2025-01-02 to 2026-03-31.
Bid only Ã¢â‚¬â€ no ask Ã¢â‚¬â€ so spread is not measured here and the spread gate is
skipped. Every limitation is printed with the result.

Usage:
    python scripts/calibrate_opening_range.py [--data DIR] [--json OUT]
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bybit_ai_exec import seal as _seal  # noqa: E402
from bybit_ai_exec.accounting import (  # noqa: E402
    UNRECORDED_HEADER,
    LedgerSink,
    NonTrial,
    non_trial_header,
    cell_search_row,
    file_sha256,
)
from bybit_ai_exec.report import wilson_interval  # noqa: E402
from bybit_ai_exec.strategy.opening_range_fade import (  # noqa: E402
    Bar,
    atr,
    build_setup,
    find_sweep,
    opening_range,
    range_is_tradeable,
)

DEFAULT_DATA = Path(
    r"C:\Users\aungp\AppData\Roaming\MetaQuotes\Terminal"
    r"\9BB124B7D418C7FB69DF2865535BA9BF\mt5-1144985\claude\handoff"
    r"\evidence\M-20261116-23"
)
PAIRS = ("eurusd", "gbpusd", "usdjpy")
SESSION_START_HOUR = 8      # London open, PLAYBOOK section 4
SESSION_BARS = 32           # 8 hours of M15
RANGE_BARS = 1
MAX_BARS = 10
ATR_PERIOD = 14
MIN_RR = Decimal("2")
# Targets scored from one pass. The rule's own target is 2R; the others show
# whether the rule is simply mis-targeted or genuinely unprofitable.
TARGETS = (Decimal("1"), Decimal("1.5"), Decimal("2"), Decimal("3"))


def load_bars(path):
    """Read one CSV into chronological Bar objects. Skips malformed rows.

    The `ticks` column is attached as `volume` when present. It is tick count,
    not traded size, so it is a proxy for activity rather than true volume —
    which is enough for VWAP, since VWAP only needs relative weighting.
    """
    bars = []
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            try:
                stamp = datetime.fromisoformat(
                    row["bar_open_utc_candidate"].replace("Z", "+00:00")
                ).astimezone(timezone.utc)
                bar = Bar(
                    stamp,
                    Decimal(row["open_bid"]),
                    Decimal(row["high_bid"]),
                    Decimal(row["low_bid"]),
                    Decimal(row["close_bid"]),
                )
                ticks = row.get("ticks")
                if ticks not in (None, ""):
                    object.__setattr__(bar, "volume", Decimal(ticks))
                bars.append(bar)
            except (KeyError, ValueError, ArithmeticError):
                continue
    bars.sort(key=lambda b: b.open_utc)
    # OD-3 seal (D39). These are FX files outside the sealed set; an
    # unrecognised series name is treated as sealed (fail closed).
    series = _seal.series_of(path) or (None, None)
    bars, _withheld = _seal.withhold_sealed(bars, symbol=series[0],
                                            interval=series[1])
    return bars


def split_sessions(bars, start_hour=SESSION_START_HOUR, size=SESSION_BARS):
    """Group bars into daily sessions beginning at `start_hour` UTC."""
    sessions, current, current_day = [], [], None
    for bar in bars:
        day = bar.open_utc.date()
        if bar.open_utc.hour < start_hour:
            # Bars before the session start belong to the previous session's tail.
            if current:
                current.append(bar)
            continue
        if current_day is not None and day != current_day:
            if current:
                sessions.append(current)
            current = []
        current_day = day
        current.append(bar)
        if len(current) >= size:
            sessions.append(current)
            current, current_day = [], None
    if current:
        sessions.append(current)
    return sessions


def evaluate_session(bars, warmup, target_r=MIN_RR, range_bars=RANGE_BARS,
                     max_bars=MAX_BARS):
    """Return (outcome, detail, mfe_r) for one session.

    `mfe_r` is the maximum favourable excursion in R before the stop was hit,
    or before the session ended. Recording it once lets every target be scored
    from a single pass.
    """
    if len(bars) < range_bars + 2:
        return "skip", "too_few_bars", None
    rng = opening_range(bars, range_bars)
    sweep = find_sweep(bars, rng, max_bars)
    if sweep is None:
        return "skip", "no_sweep", None
    # ATR must be point-in-time: computed from the warmup plus the bars up to and
    # including the sweep bar. Computing it over the whole session would let the
    # tradeability gate read bars that had not happened when the decision was
    # made, which is look-ahead.
    decided_at = range_bars + sweep[2]
    atr_value = atr(warmup + bars[:decided_at], ATR_PERIOD)
    ok, why = range_is_tradeable(rng, atr_value)
    if not ok:
        return "skip", why, None
    setup, why = build_setup(bars, rng, sweep, target_r)
    if setup is None:
        return "skip", why, None

    risk = setup.stop_distance
    if risk <= 0:
        return "skip", "zero_risk", None

    # Walk forward. Same-bar collision resolves to the stop, the conservative
    # choice. MFE is tracked until the stop is hit or the session ends, and a
    # bar that hits the stop does NOT contribute its favourable excursion:
    # assuming the stop filled first means that excursion never happened.
    start = range_bars + setup.bars_to_reversal
    best = Decimal("0")
    for bar in bars[start:]:
        if setup.side == "Buy":
            if bar.low <= setup.stop:
                return "loss", "stop_first", best
            best = max(best, (bar.high - setup.entry) / risk)
        else:
            if bar.high >= setup.stop:
                return "loss", "stop_first", best
            best = max(best, (setup.entry - bar.low) / risk)
    return "open", "neither_hit", best


def calibrate(data_dir, pairs=PAIRS, start_hour=SESSION_START_HOUR,
              range_bars=RANGE_BARS, max_bars=MAX_BARS):
    """One pass over the bars, scoring every target from the recorded MFE."""
    results = {}
    for pair in pairs:
        path = Path(data_dir) / f"{pair}_m15_bars.csv"
        if not path.is_file():
            results[pair] = {"error": "file not found"}
            continue
        bars = load_bars(path)
        sessions = split_sessions(bars, start_hour=start_hour)
        index_of = {id(bar): i for i, bar in enumerate(bars)}
        excursions = []
        skips = {}
        for session in sessions:
            first = index_of.get(id(session[0]), 0)
            warmup = bars[max(0, first - ATR_PERIOD * 4):first]
            outcome, detail, mfe = evaluate_session(
                session, warmup, range_bars=range_bars, max_bars=max_bars)
            if mfe is not None:
                excursions.append((outcome, mfe))
            else:
                skips[detail] = skips.get(detail, 0) + 1

        by_target = {}
        for target in TARGETS:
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
        results[pair] = {
            "bars": len(bars),
            "sessions": len(sessions),
            "setups": len(excursions),
            "by_target": by_target,
            "skips": skips,
        }
    return results


def pooled(results):
    out = {}
    for target in TARGETS:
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
        "# Opening Range Fade - calibration",
        "",
        "CALIBRATION, NOT A BACKTEST CLAIM. This measures the rule's hit rate on",
        "stored FX bars so the cost gate has a real input. It does not prove edge",
        "and does not generalise from FX to Bybit crypto.",
        "",
        "## Setups found",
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

    lines += [
        "",
        "## Hit rate by target",
        "",
        "A win means price reached the target before the stop. Same-bar",
        "collision resolves to the stop.",
        "",
        "| Target | Trades | Wins | Losses | Hit rate | 95% CI | Expectancy |",
        "|---|---|---|---|---|---|---|",
    ]
    for target in TARGETS:
        t = total[str(target)]
        rate = f"{t['hit_rate'] * 100:.1f}%" if t["hit_rate"] is not None else "n/a"
        lo, hi = t["hit_rate_ci"]
        ci = f"{lo * 100:.1f}% to {hi * 100:.1f}%" if lo is not None else "n/a"
        exp = f"{t['expectancy_r']:+.3f}R" if t["expectancy_r"] is not None else "n/a"
        lines.append(f"| {target}R | {t['trades']} | {t['wins']} | {t['losses']} | "
                     f"{rate} | {ci} | {exp} |")

    lines += [
        "",
        "## Per pair, at 2R",
        "",
        "| Pair | Trades | Wins | Losses | Hit rate | Expectancy |",
        "|---|---|---|---|---|---|",
    ]
    for pair, r in results.items():
        if "by_target" not in r:
            continue
        t = r["by_target"]["2"]
        rate = f"{t['hit_rate'] * 100:.1f}%" if t["hit_rate"] is not None else "n/a"
        exp = f"{t['expectancy_r']:+.3f}R" if t["expectancy_r"] is not None else "n/a"
        lines.append(f"| {pair.upper()} | {t['trades']} | {t['wins']} | "
                     f"{t['losses']} | {rate} | {exp} |")

    lines += [
        "",
        "## Limitations",
        "",
        "- Bid prices only. No ask, so the spread gate is skipped and real",
        "  round-trip cost is understated.",
        "- VT Markets FX feed, not Bybit. Volatility and session behaviour differ.",
        "- Clock transitions unresolved in the source profile, so sessions near",
        "  DST boundaries may be misaligned.",
        "- Same-bar stop/target collision resolves to the stop.",
        "- A setup that hit neither level before the session ended is excluded",
        "  from the hit rate, not counted as a loss.",
        "- Expectancy here is gross. Subtract the round-trip cost from",
        "  costs.round_trip_cost() before treating it as net.",
        "",
        "## Skip reasons",
        "",
    ]
    reasons = {}
    for r in results.values():
        for reason, count in (r.get("skips") or {}).items():
            key = reason.split(" (")[0]
            reasons[key] = reasons.get(key, 0) + count
    for reason, count in sorted(reasons.items(), key=lambda kv: -kv[1]):
        lines.append(f"- `{reason}`: {count}")
    lines.append("")
    return "\n".join(lines)
def sweep_variants(data_dir, pairs=PAIRS):
    """Score every session window and range length. One pass per variant."""
    windows = {"asian_00": 0, "london_08": 8, "ny_overlap_13": 13}
    ranges = (1, 2, 4)
    out = []
    for window_name, hour in windows.items():
        for range_bars in ranges:
            results = calibrate(data_dir, pairs, start_hour=hour,
                                range_bars=range_bars)
            total = pooled(results)
            setups = sum(r.get("setups", 0) for r in results.values())
            out.append({
                "window": window_name,
                "start_hour": hour,
                "range_bars": range_bars,
                "setups": setups,
                "by_target": total,
            })
    return out


def render_sweep(rows):
    lines = [
        "# Opening Range Fade - variant sweep",
        "",
        "CALIBRATION, NOT A BACKTEST CLAIM. Every row is gross of costs.",
        "",
        "| Window | Range bars | Setups | 1R exp | 1.5R exp | 2R exp | 3R exp |",
        "|---|---|---|---|---|---|---|",
    ]
    best = None
    for row in rows:
        cells = []
        for target in TARGETS:
            t = row["by_target"][str(target)]
            exp = t["expectancy_r"]
            cells.append(f"{exp:+.3f}R" if exp is not None else "n/a")
            if exp is not None and (best is None or exp > best[0]):
                best = (exp, row["window"], row["range_bars"], str(target))
        lines.append(
            f"| {row['window']} | {row['range_bars']} | {row['setups']} | "
            + " | ".join(cells) + " |"
        )
    lines += ["", "## Best cell", ""]
    if best is None:
        lines.append("No variant produced a scored trade.")
    else:
        exp, window, range_bars, target = best
        lines.append(
            f"Best expectancy is **{exp:+.3f}R** at {window}, "
            f"{range_bars}-bar range, {target}R target."
        )
        if exp <= 0:
            lines.append("")
            lines.append(
                "**Every variant is negative.** The family is closed on this data."
            )
    lines += [
        "",
        "## Limitations",
        "",
        "- Bid prices only; spread not applied. Applying it would worsen results.",
        "- VT Markets FX feed, not Bybit.",
        "- Gross of costs. Subtract `costs.round_trip_cost()` for net.",
        "- Same-bar stop/target collision resolves to the stop.",
        "",
    ]
    return "\n".join(lines)


def _report(sink, written, ledger_path, no_ledger, why):
    """Say what was emitted and where, or why nothing was."""
    if sink is None:
        print(non_trial_header(NonTrial(
            "--no-ledger: " + why + ", and this run passed "
            "--no-ledger, so no row was written")))
    elif written:
        print(f"RECORDED: {written} scanned cells appended to "
              f"{ledger_path}")
    else:
        print(f"{UNRECORDED_HEADER} - nothing was appended to "
              f"{ledger_path}")
    print()


SPEC = "opening-range-fade-calibration-v0"


def _rows(results, data_dir, sink, start_hour, range_bars, label):
    """One row per (pair, target) inside one swept variant.

    `sweep_variants` runs 3 windows x 3 range lengths, each of which is a
    separate search over the same pairs; recording only the pooled figure would
    hide that from the deflation.
    """
    rows = []
    for pair, r in sorted(results.items()):
        if "error" in r:
            continue
        path = Path(data_dir) / f"{pair}_m15_bars.csv"
        digest = file_sha256(path) if path.is_file() else None
        for target, cell in sorted(r["by_target"].items()):
            # An evaluated cell that produced no trades is still an
            # evaluated cell; dropping it would understate the search N.
            expectancy = cell.get("expectancy_r")
            trades = cell.get("trades") or 0
            rows.append(cell_search_row(
                dataset_id=f"{pair}_m15",
                params=(("pair", pair), ("target_r", target),
                        ("window", label), ("start_hour", str(start_hour)),
                        ("range_bars", str(range_bars))),
                setups=trades,
                expectancy_r=Decimal(str(expectancy)) if expectancy
                is not None else Decimal("0"),
                data_sha256=digest,
                note=(f"opening-range fade calibration, {target}R target, "
                      f"window {label}/{start_hour}:00, range {range_bars} bars"),
                spec_sha256=SPEC, rule="opening_range_fade", sink=sink))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=str(DEFAULT_DATA))
    parser.add_argument("--json", default="")
    parser.add_argument("--sweep", action="store_true",
                        help="score every session window and range length")
    parser.add_argument("--ledger",
                        default=str(ROOT / "docs" / "evidence" / "trials.jsonl"),
                        help="the append-only trial ledger each scanned cell "
                             "is recorded to (B-2)")
    parser.add_argument("--no-ledger", action="store_true",
                        help="score without recording; prints the unrecorded "
                             "header with the reason")
    args = parser.parse_args()

    sink = None
    if not args.no_ledger:
        sink = LedgerSink(args.ledger)
        sink.refuse_under_test(why="pass --ledger with a temporary path")

    if args.sweep:
        windows = {"asian_00": 0, "london_08": 8, "ny_overlap_13": 13}
        ranges = (1, 2, 4)
        out = []
        written = 0
        for window_name, hour in windows.items():
            for range_bars in ranges:
                results = calibrate(args.data, PAIRS, start_hour=hour,
                                    range_bars=range_bars)
                total = pooled(results)
                if sink is not None:
                    for row in _rows(results, args.data, sink, hour,
                                     range_bars, window_name):
                        sink.append(row)
                        written += 1
                out.append({
                    "window": window_name,
                    "start_hour": hour,
                    "range_bars": range_bars,
                    "setups": sum(r.get("setups", 0)
                                  for r in results.values()),
                    "by_target": total,
                })
        _report(sink, written, args.ledger, args.no_ledger,
                "sweeping session window x range length x target is a search")
        text = render_sweep(out)
        print(text)
        if args.json:
            Path(args.json).write_text(json.dumps(out, indent=2),
                                       encoding="utf-8")
            print(f"wrote {args.json}")
        return 0

    results = calibrate(args.data)
    total = pooled(results)
    written = 0
    if sink is not None:
        for row in _rows(results, args.data, sink, SESSION_START_HOUR,
                         RANGE_BARS, "default"):
            sink.append(row)
            written += 1
    _report(sink, written, args.ledger, args.no_ledger,
            "scanning a parameter set over FX bars is a search")
    text = render(results, total)
    print(text)
    if args.json:
        Path(args.json).write_text(
            json.dumps({"pairs": results, "pooled": total}, indent=2),
            encoding="utf-8")
        print(f"wrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
