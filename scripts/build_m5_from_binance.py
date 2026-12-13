"""Build M5 bars from the owner-admitted Binance spot BTCUSDT 1m klines.

BINANCE SPOT PROXY FOR BYBIT PERPETUAL. Admission row: source_id BTCUSDT-BINANCE,
ADMIT (research only), scope "BTC research and counts only; VT costs; final
validation on VT". Not Bybit data, not gate evidence for the MT5 programme.

Exploratory DEV cut-off (agent-chosen; the owner has not selected MT5 DEV/VAL/HOLD
dates): only klines with open time < 2026-04-01T00:00:00Z, months 2024-01..2026-03.
Later zips are never opened.

Fails closed (exit 2, nothing written) on a zip sha256 mismatch against the
admission row, a non-monotonic or duplicate timestamp, or a malformed row.

Usage:
    python -I scripts/build_m5_from_binance.py [--src DIR] [--admission CSV]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "build_m5_from_binance v1"
LABEL = "BINANCE SPOT PROXY FOR BYBIT PERPETUAL"
SOURCE_ID = "BTCUSDT-BINANCE"
CUTOFF = datetime(2026, 4, 1, tzinfo=timezone.utc)
MONTHS = [(y, m) for y in (2024, 2025, 2026) for m in range(1, 13)
          if (y, m) < (2026, 4)]
DEFAULT_SRC = Path(
    r"C:\Users\aungp\AppData\Roaming\MetaQuotes\Terminal\9BB124B7D418C7FB69DF2865535BA9BF"
    r"\MQL5\Files\P1144985\ext_binance_btcusdt_1m_20261105")
DEFAULT_ADM = Path(
    r"C:\Users\aungp\AppData\Local\Temp\claude\b544cc8555925dc4"
    r"\b36c1f89-c523-48e5-af8c-0da4aa26e2f4\scratchpad\ext\mt5-1144985\claude"
    r"\data_admission\data_admission.csv")
OUT_CSV = ROOT / "data" / "BTCUSDT_BINANCE_5m_bars.csv"
OUT_MAN = ROOT / "data" / "BTCUSDT_BINANCE_5m_manifest.json"


class Fail(SystemExit):
    def __init__(self, msg):
        super().__init__(f"FAIL CLOSED: {msg}")
        self.code = 2


def admission_hashes(path):
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.reader(handle):
            if row and row[0] == SOURCE_ID:
                for cell in row:
                    if cell.startswith("2024-01="):
                        return dict(p.split("=") for p in cell.split(";"))
    raise Fail(f"no per-month hashes for {SOURCE_ID} in {path}")


def ts_to_dt(raw):
    """Return (datetime, unit). Binance spot switched ms -> us in 2025."""
    n = int(raw)
    if n >= 10 ** 14:
        return datetime.fromtimestamp(n // 1_000_000, timezone.utc), "us"
    return datetime.fromtimestamp(n // 1000, timezone.utc), "ms"


def read_month(zpath, label):
    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
        if len(names) != 1:
            raise Fail(f"{label}: expected 1 member, got {names}")
        text = io.TextIOWrapper(z.open(names[0]), encoding="utf-8")
        rows, units, header = [], set(), None
        for n, line in enumerate(text):
            p = line.strip().split(",")
            if n == 0 and not p[0].strip().isdigit():
                header = line.strip()
                continue
            if len(p) < 6:
                raise Fail(f"{label}: malformed row {line[:60]!r}")
            when, unit = ts_to_dt(p[0])
            units.add(unit)
            rows.append((when, Decimal(p[1]), Decimal(p[2]), Decimal(p[3]),
                         Decimal(p[4]), Decimal(p[5])))
    return rows, units, header


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(DEFAULT_SRC))
    ap.add_argument("--admission", default=str(DEFAULT_ADM))
    args = ap.parse_args()
    src = Path(args.src)
    expected = admission_hashes(args.admission)
    month_report, all_rows, unit_by_month = {}, [], {}
    for y, m in MONTHS:
        key = f"{y}-{m:02d}"
        zpath = src / f"BTCUSDT-1m-{key}.zip"
        digest = hashlib.sha256(zpath.read_bytes()).hexdigest()
        if digest != expected.get(key):
            raise Fail(f"{key}: sha256 {digest} != admission {expected.get(key)}")
        rows, units, header = read_month(zpath, key)
        if len(units) != 1:
            raise Fail(f"{key}: mixed timestamp units {units}")
        unit_by_month[key] = units.pop()
        month_report[key] = {"sha256": digest, "verified": True,
                             "rows": len(rows), "unit": unit_by_month[key],
                             "header": header}
        all_rows.extend(rows)
    for a, b in zip(all_rows, all_rows[1:]):
        if b[0] <= a[0]:
            raise Fail(f"non-increasing timestamp {a[0]} -> {b[0]}")
    if any(r[0] >= CUTOFF for r in all_rows):
        raise Fail("row at or beyond the DEV cut-off")
    missing_1m = sum(int((b[0] - a[0]) / timedelta(minutes=1)) - 1
                     for a, b in zip(all_rows, all_rows[1:]))
    buckets = {}
    for r in all_rows:
        t = r[0]
        key = t.replace(minute=t.minute - t.minute % 5, second=0, microsecond=0)
        buckets.setdefault(key, []).append(r)
    bars, incomplete = [], 0
    for key in sorted(buckets):
        rs = buckets[key]
        if len(rs) != 5:
            incomplete += 1
            continue
        bars.append((key, rs[0][1], max(r[2] for r in rs), min(r[3] for r in rs),
                     rs[-1][4], sum(r[5] for r in rs)))
    gap_events, missing_bars, step = 0, 0, timedelta(minutes=5)
    for a, b in zip(bars, bars[1:]):
        if b[0] > a[0] + step:
            gap_events += 1
            missing_bars += int((b[0] - a[0]) / step) - 1
    OUT_CSV.parent.mkdir(exist_ok=True)
    with open(OUT_CSV, "w", newline="", encoding="utf-8") as handle:
        w = csv.writer(handle, lineterminator="\n")
        w.writerow(["bar_open_utc", "open", "high", "low", "close", "volume"])
        for b in bars:
            w.writerow([b[0].strftime("%Y-%m-%dT%H:%M:%SZ"),
                        *[str(x) for x in b[1:]]])
    manifest = {
        "label": LABEL, "source_id": SOURCE_ID,
        "scope": "BTC research and counts only; VT costs; final validation on VT",
        "source_path": str(src), "admission_csv": str(args.admission),
        "months_used": list(month_report), "per_month": month_report,
        "timestamp_units": sorted(set(unit_by_month.values())),
        "unit_switch": "ms through 2024-12; us from 2025-01 (detected by magnitude)",
        "dev_cutoff_exclusive_utc": CUTOFF.isoformat(),
        "cutoff_note": "agent-chosen exploratory cut-off; owner has not "
                       "selected MT5 DEV/VAL/HOLD dates",
        "later_zips_opened": False,
        "rows_1m": len(all_rows), "missing_1m_minutes": missing_1m,
        "m5_bars": len(bars), "incomplete_m5_buckets_dropped": incomplete,
        "m5_gap_events": gap_events, "m5_missing_bars": missing_bars,
        "first_bar_utc": bars[0][0].isoformat(),
        "last_bar_utc": bars[-1][0].isoformat(),
        "csv": OUT_CSV.name,
        "csv_sha256": hashlib.sha256(OUT_CSV.read_bytes()).hexdigest(),
        "script_version": VERSION,
        "aggregation": "UTC, only complete 5-minute buckets (5 of 5 minutes present)",
    }
    OUT_MAN.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(LABEL)
    print(f"months {len(month_report)} all hashes verified; "
          f"units {manifest['timestamp_units']}")
    print(f"1m rows {len(all_rows)}, missing 1m {missing_1m}; M5 bars {len(bars)}, "
          f"incomplete buckets {incomplete}, gap events {gap_events} "
          f"({missing_bars} bars)")
    print(f"{manifest['first_bar_utc']} .. {manifest['last_bar_utc']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
