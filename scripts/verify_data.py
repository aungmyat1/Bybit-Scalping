"""Verify the bar datasets: gaps, duplicates, ordering, and coverage.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-4 and defect D6.

Usage:
    python scripts/verify_data.py
    python scripts/verify_data.py --out docs/evidence/DATASET.md

The command never repairs a file. A verifier that silently fixes data is a
verifier that hides the defect it exists to find.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bybit_ai_exec.dataset import (  # noqa: E402
    DataError,
    common_window,
    like_for_like,
    render,
    verify_bars,
)
from bybit_ai_exec.bars import CsvBarSource  # noqa: E402

# The datasets the plan names, with the interval each file actually holds.
DATASETS = (
    ("BTCUSDT M15", "data/BTCUSDT_15m_bars.csv", 15),
    ("BTCUSDT H1", "data/BTCUSDT_60m_bars.csv", 60),
    ("BTCUSDT H4", "data/BTCUSDT_240m_bars.csv", 240),
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "docs" / "evidence" / "DATASET.md"))
    args = parser.parse_args()

    reports = []
    for name, relative, interval in DATASETS:
        path = ROOT / relative
        if not path.is_file():
            print(f"missing: {relative}", file=sys.stderr)
            continue
        bars = CsvBarSource(path, interval_minutes=interval).bars()
        reports.append(verify_bars(bars, name=name,
                                   interval_minutes=interval))

    if not reports:
        print("no datasets found", file=sys.stderr)
        return 2

    coverage = None
    like = None
    try:
        coverage = common_window(reports)
        like = like_for_like(reports)
    except DataError as exc:
        like = (False, str(exc))

    text = render(reports, coverage, like)
    print(text)
    Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(f"wrote {args.out}")

    # Exit non-zero when a dataset is not clean, so a CI step can gate on it.
    return 0 if all(r.clean for r in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
