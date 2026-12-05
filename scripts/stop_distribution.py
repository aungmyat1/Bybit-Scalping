"""Measure the stop-size distribution on real BTCUSDT bars.

Source: docs/evidence/COST_REALITY.md section 7 — "the one measurement that decides the
project". Every rule family tested so far produced a ~0.05% stop on FX M15,
which is 6.46R of cost against Bybit's taker round-trip. The question this
script answers is whether BTCUSDT produces stops wide enough to clear the
0.533% maker floor.

It measures the distribution rather than a hit rate, because the hit rate is
meaningless if the stop cannot clear costs: a rule that wins 60% of the time at
a stop that costs 1.7R still loses.

Usage:
    python scripts/stop_distribution.py --data data/BTCUSDT_15m_bars.csv
"""
from __future__ import annotations

import argparse
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bybit_ai_exec import seal as _seal  # noqa: E402
from bybit_ai_exec.costs import (  # noqa: E402
    cost_in_r,
    min_viable_stop,
    round_trip_cost,
)
from bybit_ai_exec.strategy.opening_range_fade import (  # noqa: E402
    Bar,
    atr,
    build_setup,
    find_sweep,
    opening_range,
    range_is_tradeable,
)

DEFAULT_DATA = ROOT / "data" / "BTCUSDT_15m_bars.csv"
SESSION_START_HOUR = 8
SESSION_BARS = 32
ATR_PERIOD = 14
WARMUP_BARS = ATR_PERIOD * 4


# T-E4: parse each CSV once per process. `three_methods_v0` calls `load_bars`
# for the same 22 MB file once per method, and each call re-parses and re-sorts
# it.
#
# The key is the file's **content hash**, not its size and mtime. The Checker's
# fifth finding: a replacement that preserved both size and mtime was served
# stale, so a refreshed CSV could be scored as the old one. Size and mtime are
# cheap but they are not identity; only the bytes are.
_BARS_CACHE: dict = {}
_BARS_CACHE_HITS = [0]


def _file_sha256(path):
    """Content hash of a file, or None when it cannot be read."""
    import hashlib

    digest = hashlib.sha256()
    try:
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest()


def load_bars_cached(path):
    """`load_bars` with a per-process cache keyed by the file's content.

    Returns the same list object on a hit. Callers must not mutate it; the
    existing callers only read. A file whose bytes changed is re-read, whatever
    its name, size or timestamp says.
    """
    from pathlib import Path

    resolved = Path(path).resolve()
    content = _file_sha256(resolved)
    if content is None:
        return load_bars(path)
    key = (str(resolved), content)
    cached = _BARS_CACHE.get(key)
    if cached is not None:
        _BARS_CACHE_HITS[0] += 1
        return cached
    bars = load_bars(path)
    _BARS_CACHE[key] = bars
    return bars


def bars_cache_stats():
    """(hits, entries) for the per-process bars cache."""
    return _BARS_CACHE_HITS[0], len(_BARS_CACHE)


def clear_bars_cache():
    """Empty the bars cache. Tests use this to measure a cold run."""
    _BARS_CACHE.clear()
    _BARS_CACHE_HITS[0] = 0


# Sealed bars withheld by the most recent load_bars() call (D39).
LAST_WITHHELD = [0]


def load_bars(path):
    """Read the fetched CSV into Bar objects, oldest first."""
    import csv
    from datetime import datetime, timezone

    bars = []
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            try:
                stamp = datetime.fromisoformat(
                    row["bar_open_utc"].replace("Z", "+00:00")
                ).astimezone(timezone.utc)
                bars.append(Bar(stamp, Decimal(row["open"]), Decimal(row["high"]),
                                Decimal(row["low"]), Decimal(row["close"])))
            except (KeyError, ValueError, ArithmeticError):
                continue
    bars.sort(key=lambda b: b.open_utc)
    # OD-3 seal (D39): research never receives a sealed bar. The series is
    # read from the file name; an unrecognised name is treated as sealed.
    series = _seal.series_of(path) or (None, None)
    bars, withheld = _seal.withhold_sealed(bars, symbol=series[0],
                                           interval=series[1])
    LAST_WITHHELD[0] = withheld
    return bars


def split_sessions(bars, start_hour=SESSION_START_HOUR, size=SESSION_BARS):
    sessions, current, current_day = [], [], None
    for bar in bars:
        day = bar.open_utc.date()
        if bar.open_utc.hour < start_hour:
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


def collect_stops(bars, sessions):
    """Stop distance as a fraction of entry, for every setup the rule finds."""
    index_of = {id(b): i for i, b in enumerate(bars)}
    stops = []
    for session in sessions:
        first = index_of.get(id(session[0]), 0)
        warmup = bars[max(0, first - WARMUP_BARS):first]
        if len(warmup) < WARMUP_BARS:
            continue
        rng = opening_range(session, 1)
        sweep = find_sweep(session, rng, 10, 1)
        if sweep is None:
            continue
        decided_at = 1 + sweep[2]
        atr_value = atr(warmup + session[:decided_at], ATR_PERIOD)
        if not range_is_tradeable(rng, atr_value)[0]:
            continue
        setup, _ = build_setup(session, rng, sweep, Decimal("2"), 1)
        if setup is None:
            continue
        stops.append(setup.stop_distance / setup.entry)
    return stops


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(len(ordered) * fraction))
    return ordered[index]


def render(stops, rt_taker, rt_maker):
    lines = [
        "# BTCUSDT stop-size distribution",
        "",
        "The measurement that decides whether any scalp rule can clear Bybit's",
        "fees. Stops are the Opening Range Fade's own stop distance as a",
        "fraction of entry, on real BTCUSDT M15 bars.",
        "",
        f"Setups measured: {len(stops)}",
        "",
    ]
    if not stops:
        lines += ["No setups found, so nothing can be concluded.", ""]
        return "\n".join(lines)

    taker_floor = min_viable_stop(rt_taker)
    maker_floor = min_viable_stop(rt_maker)
    lines += [
        "| Statistic | Stop as % of price |",
        "|---|---|",
        f"| Minimum | {min(stops) * 100:.3f}% |",
        f"| 25th percentile | {percentile(stops, 0.25) * 100:.3f}% |",
        f"| **Median** | **{percentile(stops, 0.5) * 100:.3f}%** |",
        f"| 75th percentile | {percentile(stops, 0.75) * 100:.3f}% |",
        f"| Maximum | {max(stops) * 100:.3f}% |",
        "",
        "## Against the viability floors",
        "",
        "| Path | Required stop | Setups clearing it |",
        "|---|---|---|",
    ]
    for label, floor in (("Taker", taker_floor), ("Maker", maker_floor)):
        clearing = sum(1 for s in stops if s >= floor)
        pct = clearing / len(stops) * 100
        lines.append(f"| {label} | {floor * 100:.3f}% | {clearing} "
                     f"({pct:.1f}%) |")
    lines += [""]

    median = percentile(stops, 0.5)
    if median >= maker_floor:
        lines += [
            f"**The maker path is open.** The median stop of "
            f"{median * 100:.3f}% clears the {maker_floor * 100:.3f}% floor.",
            "",
        ]
    else:
        lines += [
            f"**The maker path is closed at this timeframe.** The median stop "
            f"of {median * 100:.3f}% is below the {maker_floor * 100:.3f}% "
            f"floor, so the runner will correctly block most candidates.",
            "",
        ]

    # Cost in R at the median, for both paths.
    lines += [
        "## Cost in R at the median stop",
        "",
        "| Path | Cost in R | Breakeven win rate at 2R |",
        "|---|---|---|",
    ]
    for label, rt in (("Taker", rt_taker), ("Maker", rt_maker)):
        cost_r = rt / median
        breakeven = (1 + cost_r) / 3
        lines.append(f"| {label} | {cost_r:.2f}R | {breakeven * 100:.1f}% |")
    lines += [""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=str(DEFAULT_DATA))
    parser.add_argument("--out", default=str(ROOT / "docs" / "evidence" / "STOP_DISTRIBUTION.md"))
    args = parser.parse_args()

    bars = load_bars(args.data)
    sessions = split_sessions(bars)
    stops = collect_stops(bars, sessions)
    rt_taker = round_trip_cost(entry_is_maker=False, exit_is_maker=False)
    rt_maker = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    text = render(stops, rt_taker, rt_maker)
    print(text)
    Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
