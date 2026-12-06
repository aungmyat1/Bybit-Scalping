"""Rework 3 evidence: `b1_grid.main()` summary parity for all 81 cells.

Retained evidence for C-1 round 3, criterion 9. This is the **summary-level**
check: it runs the real grid entry point (not `simulate_cell` directly) for BTC,
ETH and SOL, parses the per-cell trade count and rounded mean R it prints, and
compares those against `backtest_trend.backtest` + `summarise`.

It is deliberately not the trade-by-trade check. `tests/test_grid_parity.py`
compares individual trades — entry time, exit time, direction, R — against the
reference engine. This harness answers a different question: does the shipped
entry point, run cold and warm, produce the same 27-cell summary table as the
reference engine, and does the cache behave as declared?

It also records the protected-file hashes and the walk-forward pooled result, so
the Checker can confirm nothing outside the grid path moved.

All report, cache and ledger writes go to a temporary scratch directory. The
repository's `docs/evidence/trials.jsonl` is read for its hash and copied, never
written.

Usage:
    .venv\\Scripts\\python.exe scripts\\rework3_grid_evidence.py

Exit code 0 means every assertion below held; 1 means at least one did not.
"""
from __future__ import annotations

from bybit_ai_exec.accounting import NonTrial, non_trial_header  # noqa: E402
import hashlib
import io
import itertools
import re
import shutil
import sys
import tempfile
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import b1_grid  # noqa: E402
import backtest_trend  # noqa: E402
from bybit_ai_exec import b1_walkforward as W  # noqa: E402
from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.runcache import file_sha256, window_digest  # noqa: E402
from stop_distribution import load_bars  # noqa: E402

SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT")
GRID = tuple(itertools.product((40, 55, 70), (10, 20, 30), (150, 200, 250)))
EXPECTED_CELLS = len(GRID)
ROW = re.compile(r"^(\d+) (\d+) (\d+) (\d+) ([+-][\d.]+)$")
CACHE_LINE = re.compile(
    r"^cache: (\d+) hit\(s\), (\d+) miss\(es\) on (\d+) cache access\(es\) "
    r"in this invocation$")
PROTECTED = ("docs/evidence/trials.jsonl", "docs/evidence/trial_provenance.jsonl")


class EvidenceError(RuntimeError):
    """A declared invariant did not hold. Fail closed, never warn and continue."""


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _run_grid(data, out, ledger, cache_dir):
    """Run `b1_grid.main()` in-process and return (exit code, rows, log)."""
    argv = ["b1_grid.py", "--data", str(data), "--out", str(out),
            "--ledger", str(ledger), "--cache-dir", str(cache_dir)]
    buffer = io.StringIO()
    saved = sys.argv
    sys.argv = argv
    try:
        with redirect_stdout(buffer):
            code = b1_grid.main()
    finally:
        sys.argv = saved
    log = buffer.getvalue()
    rows = {}
    for line in log.splitlines():
        match = ROW.match(line.strip())
        if match:
            entry, exit_, ema, count, mean_r = match.groups()
            rows[(int(entry), int(exit_), int(ema))] = (int(count),
                                                        Decimal(mean_r))
    return code, rows, log


def _cache_counts(log, label):
    """Parse the grid's cache line, failing clearly if it is absent or odd."""
    for line in log.splitlines():
        match = CACHE_LINE.match(line.strip())
        if match:
            hits, misses, accesses = (int(value) for value in match.groups())
            return hits, misses, accesses
    tail = "\n".join(log.splitlines()[-5:])
    raise EvidenceError(
        f"{label}: no well-formed cache line in the grid output. Expected "
        f"'cache: N hit(s), N miss(es) on N cache access(es) in this "
        f"invocation'. Last lines:\n{tail}")


def _reference(bars, cell, rt):
    entry, exit_, ema = cell
    trades = backtest_trend.backtest(bars, rt_cost=rt, entry_lookback=entry,
                                     exit_lookback=exit_, ema_period=ema)
    stats = backtest_trend.summarise(trades)
    return stats["count"], stats["mean_r"].quantize(Decimal("0.001"))


def main():
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    scratch = Path(tempfile.mkdtemp(prefix="rework3_evidence_"))
    problems = []

    print(non_trial_header(NonTrial(
        "parity evidence generator: re-runs an existing grid in a scratch "
        "directory to compare engines, and appends nothing anywhere (T-I7)")))
    print()
    print("protected-file hashes (before):")
    for name in PROTECTED:
        path = ROOT / name
        print(f"  {name}: {_sha256(path) if path.is_file() else 'absent'}")

    total_cells = 0
    try:
        for symbol in SYMBOLS:
            data = ROOT / "data" / f"{symbol}_240m_bars.csv"
            bars = load_bars(str(data))
            ledger = scratch / f"{symbol}_trials.jsonl"
            shutil.copy2(ROOT / "docs" / "evidence" / "trials.jsonl", ledger)
            cache_dir = scratch / f"{symbol}_cache"
            out = scratch / f"{symbol}_grid.md"

            cold_code, cold, cold_log = _run_grid(data, out, ledger, cache_dir)
            warm_code, warm, warm_log = _run_grid(data, out, ledger, cache_dir)

            print(f"\n{symbol}: bars={len(bars)} "
                  f"data_sha={file_sha256(data)[:16]} "
                  f"window_sha={window_digest(bars)[:16]}")

            # 1. Both invocations must report success.
            for label, code in (("cold", cold_code), ("warm", warm_code)):
                if code != 0:
                    problems.append(f"{symbol}: {label} b1_grid.main() "
                                    f"returned {code}")
            print(f"  exit codes: cold={cold_code} warm={warm_code}")

            # 2. Each run must contain exactly the expected 27 cells.
            for label, rows in (("cold", cold), ("warm", warm)):
                if len(rows) != EXPECTED_CELLS:
                    problems.append(
                        f"{symbol}: {label} run reported {len(rows)} cells, "
                        f"expected {EXPECTED_CELLS}")
                missing = set(GRID) - set(rows)
                if missing:
                    problems.append(f"{symbol}: {label} run missing cells "
                                    f"{sorted(missing)}")
            print(f"  cells: cold={len(cold)} warm={len(warm)} "
                  f"(expected {EXPECTED_CELLS})")

            # 3 and 4. Cache behaviour, per symbol, cold then warm.
            cold_hits, cold_misses, cold_accesses = _cache_counts(cold_log,
                                                                  f"{symbol} cold")
            warm_hits, warm_misses, warm_accesses = _cache_counts(warm_log,
                                                                  f"{symbol} warm")
            print(f"  cold cache: {cold_hits} hit / {cold_misses} miss "
                  f"on {cold_accesses} access(es)")
            print(f"  warm cache: {warm_hits} hit / {warm_misses} miss "
                  f"on {warm_accesses} access(es)")
            if (cold_hits, cold_misses) != (0, EXPECTED_CELLS):
                problems.append(f"{symbol}: cold cache was {cold_hits} hit / "
                                f"{cold_misses} miss, expected 0 / "
                                f"{EXPECTED_CELLS}")
            if (warm_hits, warm_misses) != (EXPECTED_CELLS, 0):
                problems.append(f"{symbol}: warm cache was {warm_hits} hit / "
                                f"{warm_misses} miss, expected "
                                f"{EXPECTED_CELLS} / 0")

            # Summary parity against the reference engine, cold and warm.
            for cell in GRID:
                total_cells += 1
                expected = _reference(bars, cell, rt)
                for label, rows in (("cold", cold), ("warm", warm)):
                    if rows.get(cell) != expected:
                        problems.append(f"{symbol}: {label} {cell} summary "
                                        f"{rows.get(cell)} != {expected}")
                if cold.get(cell) != warm.get(cell):
                    problems.append(f"{symbol}: {cell} cold {cold.get(cell)} "
                                    f"!= warm {warm.get(cell)}")

            rows_before = len((ROOT / "docs" / "evidence" /
                               "trials.jsonl").read_text().splitlines())
            rows_after = len(ledger.read_text().splitlines())
            print(f"  ledger rows: {rows_before} -> {rows_after} "
                  f"(+{rows_after - rows_before} appended, scratch only)")

        print(f"\ncells checked: {total_cells} x 2 (cold, warm)")

        print("\nwalk-forward pooled result (must be unchanged):")
        bars = load_bars(str(ROOT / "data" / "BTCUSDT_240m_bars.csv"))
        folds, pooled = W.run(bars, rt_cost=rt, test_days=180,
                              min_train_days=365)
        total_r = sum(pooled, Decimal("0"))
        print(f"  folds={len(folds)} pooled_trades={len(pooled)} "
              f"pooled_total_r={total_r}")

        print("\nprotected-file hashes (after):")
        for name in PROTECTED:
            path = ROOT / name
            print(f"  {name}: {_sha256(path) if path.is_file() else 'absent'}")

        if problems:
            print(f"\nFAILED: {len(problems)} problem(s)")
            for item in problems:
                print(f"  {item}")
            return 1
        print("\nOK: 81 cells match the reference summary, cold and warm; "
              "cache behaved as declared")
        return 0
    except EvidenceError as error:
        print(f"\nFAILED: {error}", file=sys.stderr)
        return 1
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
