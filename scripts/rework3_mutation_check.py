"""Rework 3 mutation check: prove the parity tests catch the fault.

Retained evidence for C-1 round 3, criterion 9. This is not a test; it is the
harness that shows `tests/test_grid_parity.py` fails when the grid's scan origin
or its final-bar rule is reverted to the walk-forward default.

It copies the working tree to a scratch directory, applies one mutation at a
time, runs the parity tests there, and restores the copy. The real tree is never
modified. The two faults are detected **separately**, so a fix that only
addresses one of them cannot pass unnoticed:

    origin      `simulate_cell` passes `W.WARMUP_BARS` instead of
                `W.reference_scan_origin(entry, ema)`.
    final_bar   `simulate_cell` passes `final_bar_entry=True` instead of False.
    both        both of the above.

Expected: each mutation makes the parity tests fail with a non-zero exit code,
and the restored copy passes with exit code 0.

Usage:
    .venv\\Scripts\\python.exe scripts\\rework3_mutation_check.py

Exit code 0 means every mutation was detected and the restored copy passed.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
COPY = ("src", "scripts", "tests", "data")

ORIGIN_OK = "scan_origin=W.reference_scan_origin(entry, ema),"
ORIGIN_BAD = "scan_origin=W.WARMUP_BARS,"
FINAL_OK = "final_bar_entry=False)"
FINAL_BAD = "final_bar_entry=True)"


def _mutate(text, *, origin, final_bar):
    if origin:
        text = text.replace(ORIGIN_OK, ORIGIN_BAD)
    if final_bar:
        text = text.replace(FINAL_OK, FINAL_BAD)
    return text


def _run(scratch, label):
    result = subprocess.run(
        [str(PYTHON), "-m", "pytest", "tests/test_grid_parity.py", "-q"],
        cwd=scratch, capture_output=True, text=True)
    tail = [line for line in result.stdout.splitlines() if line.strip()][-1:]
    print(f"{label}: exit={result.returncode} {tail[0] if tail else ''}")
    return result.returncode


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", action="store_true",
                        help="keep the scratch directory for inspection")
    args = parser.parse_args()

    scratch = Path(tempfile.mkdtemp(prefix="rework3_mutation_"))
    try:
        for name in COPY:
            shutil.copytree(ROOT / name, scratch / name)
        (scratch / "docs" / "evidence").mkdir(parents=True)
        for name in ("trials.jsonl", "trial_provenance.jsonl"):
            source = ROOT / "docs" / "evidence" / name
            if source.is_file():
                shutil.copy2(source, scratch / "docs" / "evidence" / name)

        grid = scratch / "scripts" / "b1_grid.py"
        original = grid.read_text(encoding="utf-8")
        if ORIGIN_OK not in original or FINAL_OK not in original:
            print("the grid no longer matches the expected source; update this "
                  "script", file=sys.stderr)
            return 2

        failures = 0
        for label, origin, final_bar in (("origin", True, False),
                                         ("final_bar", False, True),
                                         ("both", True, True)):
            grid.write_text(_mutate(original, origin=origin,
                                    final_bar=final_bar), encoding="utf-8")
            if _run(scratch, label) == 0:
                print(f"  !! {label} did not fail the parity tests",
                      file=sys.stderr)
                failures += 1

        grid.write_text(original, encoding="utf-8")
        if _run(scratch, "restored") != 0:
            print("  !! the unmutated copy failed", file=sys.stderr)
            failures += 1

        print("OK: every mutation failed the parity tests" if not failures
              else f"PROBLEM: {failures} mutation(s) went undetected")
        return 1 if failures else 0
    finally:
        if args.keep:
            print(f"scratch kept at {scratch}")
        else:
            shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
