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


def write_csv(rows, path, *, transform=None):
    """Write bars oldest-first with an explicit UTC timestamp.

    **New writes only (D37 decision 6).** When `transform` is supplied, each
    numeric value is rendered at the fixed number of decimal places the
    transform declares, so `1.0`, `1.00` and `1.00000000` produce one canonical
    file with one hash. A value with more places than declared raises rather than
    being rounded. Passing no transform keeps the historical behaviour, which is
    what an existing caller gets and why no existing file changes.

    The CSV format is unchanged either way: a header row exactly
    `bar_open_utc,open,high,low,close,volume,turnover`; ISO-8601 `Z` timestamps
    from `strftime("%Y-%m-%dT%H:%M:%SZ")`; seven columns; `newline=""` so `csv`
    emits `\\r\\n` on every platform.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    places = None
    if transform is not None:
        from bybit_ai_exec.dataset_identity import (
            IdentityError,
            validate_transform,
        )
        places = validate_transform(transform)["decimal_places"]
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(list(COLUMNS))
        for row in rows:
            stamp = datetime.fromtimestamp(int(row[0]) / 1000, tz=timezone.utc)
            values = [stamp.strftime("%Y-%m-%dT%H:%M:%SZ")]
            for index, column in enumerate(COLUMNS[1:], start=1):
                values.append(render_cell(row[index], column, places))
            writer.writerow(values)
    return path


def render_cell(value, column, places):
    """One numeric CSV cell, at fixed places when a transform declares them.

    The value must be a `str`. Coercing with `str(value)` would accept a float
    — `str(1.1)` is `"1.1"`, but a float that reached here has already been
    through binary rounding, and a `Decimal` would be re-spelled from whatever
    precision it happened to carry. Bybit returns every kline field as a JSON
    string, so the real fetch path already satisfies this; a non-string means a
    caller has done arithmetic on the data, and refusing is the fail-closed
    direction.
    """
    if places is None:
        if not isinstance(value, str):
            from bybit_ai_exec.dataset_identity import IdentityError
            raise IdentityError(
                f"{column}: the cell value must be a string, got "
                f"{type(value).__name__}")
        return value
    from bybit_ai_exec.dataset_identity import IdentityError, render_decimal
    if not isinstance(value, str):
        raise IdentityError(
            f"{column}: the cell value must be a string, got "
            f"{type(value).__name__}; the writer does not coerce numbers, "
            f"because a JSON number has already lost its exact spelling")
    return render_decimal(value, places[column])


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


# The CSV columns, in order. The single definition the writer and the transform
# both read, so the file and the manifest cannot disagree about the format.
COLUMNS = ("bar_open_utc", "open", "high", "low", "close", "volume", "turnover")

# The provenance of *this* writer. `parser_version` is "2" from M-DATA-01A: the
# bytes a future fetch produces differ from version 1's because numerics are now
# rendered at fixed places (D37 decision 6). A manifest that does not bump this
# would claim the old rendering.
SOURCE_ID = "bybit-v5-kline"
VENUE = "bybit"
MARKET_CATEGORY = "linear"
PARSER_NAME = "fetch_bars.write_csv"
PARSER_VERSION = "2"

# The transform this writer applies. Six numeric columns at 8 places, the
# timestamp column excluded, and the unclosed final bar dropped (`fetch_range`).
DEFAULT_TRANSFORM = {
    "columns": list(COLUMNS),
    "decimal_places": {c: 8 for c in COLUMNS[1:]},
    "drop_unclosed_final_bar": True,
}


def write_manifest(path, *, symbol, interval, rows, csv_path, raw_pages,
                   now=None, market_category=None, transform=None,
                   parser_version=PARSER_VERSION):
    """Record what was fetched, when, and the two hashes of the result.

    **Additive only.** Every key this writer produced before is still produced,
    with the same meaning — in particular `csv_sha256` stays top-level, because
    `bars.verify_manifest()` reads exactly that key. The new keys are flat:

    - `identity_schema` — the identity payload version;
    - `source_id`, `venue`, `market_category` — provenance the identity covers;
    - `parser_name`, `parser_version` — the code that wrote the bytes, so a
      receipt can name it;
    - `transform` — the column order and per-column decimal places;
    - `raw_pages_sha256` — the ordered per-page hash, boundary-sensitive, beside
      the unchanged concatenation `raw_sha256`;
    - `dataset_identity` — the provenance hash over the twelve payload fields.

    `raw_pages` is the list of raw response bodies. `raw_sha256` keeps its
    historical meaning exactly: SHA-256 of the concatenated pages.
    """
    from bybit_ai_exec.dataset_identity import identity_of
    now = now or datetime.now(timezone.utc)
    transform = transform or DEFAULT_TRANSFORM
    manifest = {
        # --- unchanged keys, unchanged meanings ---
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
        # --- added by M-DATA-01A, flat, additive ---
        "identity_schema": "dataset-identity/1",
        "source_id": SOURCE_ID,
        "venue": VENUE,
        "market_category": market_category or MARKET_CATEGORY,
        "parser_name": PARSER_NAME,
        "parser_version": parser_version,
        "transform": transform,
        "raw_pages_sha256": raw_pages_sha256_of(raw_pages),
    }
    manifest["dataset_identity"] = identity_of(manifest)
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def raw_pages_sha256_of(raw_pages):
    """Thin re-export so the writer does not import the module twice."""
    from bybit_ai_exec.dataset_identity import raw_pages_sha256
    return raw_pages_sha256(raw_pages)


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
    write_csv(rows, csv_path, transform=DEFAULT_TRANSFORM)
    manifest = write_manifest(
        out / f"{args.symbol}_{args.interval}m_manifest.json",
        symbol=args.symbol, interval=args.interval, rows=rows,
        csv_path=csv_path, raw_pages=raw_pages,
        market_category=args.category)
    print(f"wrote {csv_path} ({manifest['rows']} rows)")
    print(f"sha256 {manifest['csv_sha256']}")
    print(f"first {manifest['first_bar_utc']} last {manifest['last_bar_utc']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
