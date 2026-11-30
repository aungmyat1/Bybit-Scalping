"""Fetch BTCUSDT bars from Bybit and record their hash.

Source: the unblocking plan, step 1 — "keep raw market artifacts immutable and
hash-verified".

Two rules this script follows, both because a backtest is only as trustworthy
as its data:

1. **The raw response is stored before it is parsed.** If parsing changes, the
   raw bytes are still there to re-derive from.
2. **The hash is recorded next to the data.** A dataset whose hash is not
   recorded cannot be proven to be the dataset a result was computed on.

Bybit V5 semantics that matter here, all from the official docs:

- `GET /v5/market/kline` returns `list` **newest first**.
- The last kline in a live response is **unclosed**; its `closePrice` is the
  last traded price, not a settled close. This script drops it.
- `limit` max is 1000. Pagination is by `end`, walking backwards.
- `interval` is a string: `1,3,5,15,30,60,120,240,360,720,D,W,M`.

Usage:
    python scripts/fetch_bars.py --symbol BTCUSDT --interval 15 --days 400
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data"

BASE = "https://api.bybit.com/v5/market/kline"
PAGE_LIMIT = 1000
# Bybit rate-limits this endpoint; a short pause keeps us well inside it.
PAUSE_SECONDS = 0.25


class FetchError(RuntimeError):
    pass


def _get(url, timeout=20, retries=3):
    """GET with bounded retries. Raises FetchError rather than returning junk."""
    last = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            time.sleep(1 + attempt)
    raise FetchError(f"request failed after {retries} attempts: {last}")


def fetch_page(symbol, interval, end_ms=None, category="linear"):
    """One page of klines, newest first, as raw bytes plus parsed rows."""
    url = f"{BASE}?category={category}&symbol={symbol}&interval={interval}"
    url += f"&limit={PAGE_LIMIT}"
    if end_ms is not None:
        url += f"&end={end_ms}"
    raw = _get(url)
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise FetchError(f"response is not JSON: {exc}") from None
    if payload.get("retCode") != 0:
        raise FetchError(f"Bybit error {payload.get('retCode')}: "
                         f"{payload.get('retMsg')}")
    rows = payload.get("result", {}).get("list") or []
    return raw, rows


def fetch_range(symbol, interval, days, category="linear", now=None):
    """Walk backwards until `days` of history is collected.

    Returns (rows, raw_pages). Rows are oldest-first and exclude the unclosed
    final bar.
    """
    now = now or datetime.now(timezone.utc)
    cutoff_ms = int((now - timedelta(days=days)).timestamp() * 1000)
    collected = {}
    raw_pages = []
    end_ms = None
    while True:
        raw, rows = fetch_page(symbol, interval, end_ms, category)
        raw_pages.append(raw)
        if not rows:
            break
        oldest = None
        for row in rows:
            stamp = int(row[0])
            collected[stamp] = row
            oldest = stamp if oldest is None else min(oldest, stamp)
        if oldest is None or oldest <= cutoff_ms:
            break
        end_ms = oldest - 1
        time.sleep(PAUSE_SECONDS)

    ordered = [collected[k] for k in sorted(collected)]
    # Drop the unclosed bar: its close is the last traded price, not a settled
    # close, and a rule that reads it would be reading a moving value.
    if ordered:
        newest = int(ordered[-1][0])
        interval_ms = int(interval) * 60 * 1000
        if newest + interval_ms > int(now.timestamp() * 1000):
            ordered = ordered[:-1]
    return ordered, raw_pages


def write_csv(rows, path):
    """Write bars oldest-first with an explicit UTC timestamp."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["bar_open_utc", "open", "high", "low", "close",
                         "volume", "turnover"])
        for row in rows:
            stamp = datetime.fromtimestamp(int(row[0]) / 1000, tz=timezone.utc)
            writer.writerow([stamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
                             row[1], row[2], row[3], row[4], row[5], row[6]])
    return path


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_manifest(path, *, symbol, interval, rows, csv_path, raw_pages,
                   now=None):
    """Record what was fetched, when, and the hash of the result.

    The manifest is the audit trail: it names the source, the window, the row
    count and the hash, so a later run can prove it used the same data.
    """
    now = now or datetime.now(timezone.utc)
    manifest = {
        "symbol": symbol,
        "interval": interval,
        "source": BASE,
        "fetched_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "rows": len(rows),
        "first_bar_utc": rows[0][0] if rows else None,
        "last_bar_utc": rows[-1][0] if rows else None,
        "csv": csv_path.name,
        "csv_sha256": sha256_file(csv_path),
        "raw_pages": len(raw_pages),
        "raw_sha256": hashlib.sha256(b"".join(raw_pages)).hexdigest(),
        "note": "The unclosed final bar is excluded. Rows are oldest-first.",
    }
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--interval", default="15")
    parser.add_argument("--days", type=int, default=400)
    parser.add_argument("--category", default="linear")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args()

    out = Path(args.out)
    rows, raw_pages = fetch_range(args.symbol, args.interval, args.days,
                                  args.category)
    if not rows:
        print("no rows returned", file=sys.stderr)
        return 1
    csv_path = out / f"{args.symbol}_{args.interval}m_bars.csv"
    write_csv(rows, csv_path)
    manifest = write_manifest(
        out / f"{args.symbol}_{args.interval}m_manifest.json",
        symbol=args.symbol, interval=args.interval, rows=rows,
        csv_path=csv_path, raw_pages=raw_pages)
    print(f"wrote {csv_path} ({manifest['rows']} rows)")
    print(f"sha256 {manifest['csv_sha256']}")
    print(f"first {manifest['first_bar_utc']} last {manifest['last_bar_utc']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
