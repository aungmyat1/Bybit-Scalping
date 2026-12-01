"""Fetch funding-rate history for a linear perpetual.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-4.

The plan asks for funding-rate history alongside the bars, because a multi-day
hold pays funding and a backtest that ignores it overstates a trend follower's
return. B1's median hold is 52 H4 bars, which is about nine days, so it crosses
roughly nine funding settlements per trade.

Bybit settles funding every 8 hours for most linear perpetuals. The endpoint is
public and paginated by `endTime`, newest first.

Usage:
    python scripts/fetch_funding.py --symbol BTCUSDT --days 2200 --out data
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = "https://api.bybit.com/v5/market/funding/history"
PAUSE_SECONDS = 0.25


def _get(url, timeout=20, retries=3):
    last = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001 - retried, then raised
            last = exc
            time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"funding fetch failed: {last}")


def fetch_page(symbol, end_ms=None, category="linear"):
    url = f"{BASE}?category={category}&symbol={symbol}&limit=200"
    if end_ms is not None:
        url += f"&endTime={end_ms}"
    payload = _get(url)
    if payload.get("retCode") != 0:
        raise RuntimeError(f"retCode={payload.get('retCode')}: "
                           f"{payload.get('retMsg')}")
    return payload, payload.get("result", {}).get("list", [])


def fetch_range(symbol, days, category="linear", now=None):
    """Walk backwards until `days` of funding history is collected."""
    now = now or datetime.now(timezone.utc)
    cutoff_ms = int((now - timedelta(days=days)).timestamp() * 1000)
    collected = {}
    raw_pages = []
    end_ms = None
    while True:
        raw, rows = fetch_page(symbol, end_ms, category)
        raw_pages.append(raw)
        if not rows:
            break
        oldest = None
        for row in rows:
            stamp = int(row["fundingRateTimestamp"])
            collected[stamp] = row
            oldest = stamp if oldest is None else min(oldest, stamp)
        if oldest is None or oldest <= cutoff_ms:
            break
        end_ms = oldest - 1
        time.sleep(PAUSE_SECONDS)
    return [collected[k] for k in sorted(collected)], raw_pages


def write_csv(rows, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["funding_utc", "symbol", "funding_rate"])
        for row in rows:
            stamp = datetime.fromtimestamp(
                int(row["fundingRateTimestamp"]) / 1000, tz=timezone.utc)
            writer.writerow([stamp.isoformat().replace("+00:00", "Z"),
                             row["symbol"], row["fundingRate"]])
    return path


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--days", type=int, default=2200)
    parser.add_argument("--category", default="linear")
    parser.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "data"))
    args = parser.parse_args()

    out = Path(args.out)
    rows, raw_pages = fetch_range(args.symbol, args.days, args.category)
    if not rows:
        print("no funding rows returned", file=sys.stderr)
        return 1
    csv_path = write_csv(rows, out / f"{args.symbol}_funding.csv")
    manifest = {
        "symbol": args.symbol,
        "rows": len(rows),
        "first_funding_utc": datetime.fromtimestamp(
            int(rows[0]["fundingRateTimestamp"]) / 1000,
            tz=timezone.utc).isoformat(),
        "last_funding_utc": datetime.fromtimestamp(
            int(rows[-1]["fundingRateTimestamp"]) / 1000,
            tz=timezone.utc).isoformat(),
        "csv_sha256": sha256_file(csv_path),
        "source": BASE,
        "raw_pages": len(raw_pages),
    }
    (out / f"{args.symbol}_funding_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {csv_path} ({manifest['rows']} rows)")
    print(f"sha256 {manifest['csv_sha256']}")
    print(f"first {manifest['first_funding_utc']} "
          f"last {manifest['last_funding_utc']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
