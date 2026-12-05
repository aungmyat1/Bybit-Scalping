"""Refresh the BTCUSDT H4 bars file, validated and replaced atomically (T-S1).

The card's rule is that a refresh either produces a file that is provably the
same dataset the spec names, or it leaves the previous file untouched and exits
non-zero with a named reason. There is no third outcome, and in particular there
is no "wrote something and hoped".

What this script refuses, and why each refusal exists:

- **Any symbol but `BTCUSDT`.** `specs/b1-btcusdt-h4-v1.json` names one symbol.
  A refresh that quietly fetched ETHUSDT would produce a file whose name says
  BTC and whose contents do not.
- **Any interval but 240.** Same reason: the spec's rules are defined on H4.
- **Any category but `linear`.** A spot bar and a perpetual bar are different
  instruments with different prices. Mixing them is not a refresh.
- **A file that does not start at the spec's first bar.** The EMA seeds from the
  first value it is given, so a file that starts later is a different dataset
  (spec `rules.ema_history`). This is the check that catches a truncated fetch.
  Bybit returns more history than the spec covers, so the fetch is trimmed to
  the spec's first bar before validation; a fetch that does not *reach* it is
  refused, because then the trim cannot produce the required start.
- **A gap, a duplicate, an out-of-order bar, or a future bar.** Each of these
  makes a backtest read a series that never existed.
- **An unclosed final bar.** Its close is the last traded price, not a settled
  close, and a rule that reads it is reading a moving value.

The write is atomic: the new file is written to a staging path, validated there,
and only then moved over the live file with `os.replace`. A failure at any point
leaves the live file exactly as it was.

Usage:
    python scripts/refresh_bars.py
    python scripts/refresh_bars.py --dry-run
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

from bybit_ai_exec import seal  # noqa: E402
from fetch_bars import (  # noqa: E402
    DEFAULT_TRANSFORM,
    PARSER_NAME,
    PARSER_VERSION,
    SOURCE_ID,
    VENUE,
    FetchError,
    fetch_range,
    write_csv,
)

# The one dataset this script is allowed to refresh. Every value here is copied
# from `specs/b1-btcusdt-h4-v1.json`; none of them is a default a caller may
# override, because a refresh of a different dataset is a different card.
SYMBOL = "BTCUSDT"
INTERVAL = "240"
CATEGORY = "linear"
FIRST_BAR_UTC = datetime(2020, 7, 12, 4, 0, tzinfo=timezone.utc)
STEP = timedelta(minutes=240)

DATA_DIR = ROOT / "data"
LIVE_CSV = DATA_DIR / f"{SYMBOL}_{INTERVAL}m_bars.csv"
LIVE_MANIFEST = DATA_DIR / f"{SYMBOL}_{INTERVAL}m_manifest.json"
STAGING_CSV = DATA_DIR / f".{SYMBOL}_{INTERVAL}m_bars.csv.staging"
STAGING_MANIFEST = DATA_DIR / f".{SYMBOL}_{INTERVAL}m_manifest.json.staging"
SEAL_LEDGER = ROOT / "docs" / "evidence" / "SEAL_LEDGER.jsonl"

# How much history to ask for. The spec's first bar is 2020-07-12, so the fetch
# must reach back at least that far; the margin covers the unclosed-bar drop and
# a clock that is a few minutes ahead of the exchange.
HISTORY_DAYS = 2400


class RefreshError(RuntimeError):
    """A refresh that must not replace the live file."""


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_stamp(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=timezone.utc)


def _trim_to_spec_start(rows):
    """Drop bars before the spec's first bar, and refuse if it is not reached.

    `rows` are Bybit's raw kline rows, oldest-first, with the timestamp in
    milliseconds at index 0.
    """
    cutoff_ms = int(FIRST_BAR_UTC.timestamp() * 1000)
    kept = [row for row in rows if int(row[0]) >= cutoff_ms]
    if not kept:
        raise RefreshError(
            f"fetch did not reach the spec's first bar "
            f"{FIRST_BAR_UTC:%Y-%m-%dT%H:%M:%SZ}; oldest returned was "
            f"{datetime.fromtimestamp(int(rows[0][0]) / 1000, tz=timezone.utc):%Y-%m-%dT%H:%M:%SZ}")
    if int(kept[0][0]) != cutoff_ms:
        raise RefreshError(
            f"the spec's first bar {FIRST_BAR_UTC:%Y-%m-%dT%H:%M:%SZ} is "
            "missing from the fetch; the series would start at "
            f"{datetime.fromtimestamp(int(kept[0][0]) / 1000, tz=timezone.utc):%Y-%m-%dT%H:%M:%SZ}")
    return kept


def validate_csv(path, *, now=None):
    """Check a staged bars file against the spec's data rules.

    Returns the parsed rows so the caller does not read the file twice. Raises
    `RefreshError` with a named reason on the first defect found: a refresh that
    reports one problem is more useful than one that reports a list.
    """
    import csv

    now = now or datetime.now(timezone.utc)
    if not path.is_file():
        raise RefreshError(f"staged file missing: {path.name}")

    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        expected = ["bar_open_utc", "open", "high", "low", "close", "volume",
                    "turnover"]
        if reader.fieldnames != expected:
            raise RefreshError(
                f"columns are {reader.fieldnames}, expected {expected}")
        rows = list(reader)

    if not rows:
        raise RefreshError("staged file has no data rows")

    stamps = []
    for index, row in enumerate(rows):
        try:
            stamp = _parse_stamp(row["bar_open_utc"])
        except (KeyError, ValueError) as exc:
            raise RefreshError(
                f"row {index + 2}: unparseable timestamp ({exc})") from None
        if stamp.tzinfo is None:
            raise RefreshError(f"row {index + 2}: timestamp is not UTC-aware")
        stamps.append(stamp)

    if stamps[0] != FIRST_BAR_UTC:
        raise RefreshError(
            f"first bar is {stamps[0]:%Y-%m-%dT%H:%M:%SZ}, the spec requires "
            f"{FIRST_BAR_UTC:%Y-%m-%dT%H:%M:%SZ}; a file that starts later "
            "changes the EMA and is not this dataset")

    for index in range(1, len(stamps)):
        previous, current = stamps[index - 1], stamps[index]
        if current == previous:
            raise RefreshError(
                f"duplicate bar at {current:%Y-%m-%dT%H:%M:%SZ}")
        if current < previous:
            raise RefreshError(
                f"out-of-order bar at {current:%Y-%m-%dT%H:%M:%SZ}")
        if current - previous != STEP:
            missing = int((current - previous) / STEP) - 1
            raise RefreshError(
                f"gap of {missing} bar(s) after "
                f"{previous:%Y-%m-%dT%H:%M:%SZ}")

    last = stamps[-1]
    if last + STEP > now:
        raise RefreshError(
            f"last bar {last:%Y-%m-%dT%H:%M:%SZ} is not closed yet "
            f"(now {now:%Y-%m-%dT%H:%M:%SZ})")

    return rows, stamps


def build_manifest(csv_path, *, rows, stamps, raw_pages, now=None):
    """The manifest for a validated file, in the existing format.

    Additive only, in step with `fetch_bars.write_manifest`: every key this
    function produced before is still produced with the same meaning, and the
    M-DATA-01A keys are added flat. `csv` stays `LIVE_CSV.name`, so a rename
    is still invisible to the identity — the identity covers provenance, not
    the file name.
    """
    from bybit_ai_exec.dataset_identity import identity_of, raw_pages_sha256
    now = now or datetime.now(timezone.utc)
    transform = dict(DEFAULT_TRANSFORM)
    manifest = {
        # --- unchanged keys, unchanged meanings ---
        "symbol": SYMBOL,
        "interval": INTERVAL,
        "source": "https://api.bybit.com/v5/market/kline",
        "fetched_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "rows": len(rows),
        # Epoch-ms strings, not ISO: the per-source timestamp format is kept
        # (D37 decision 3) and timestamps are outside the identity.
        "first_bar_utc": str(int(stamps[0].timestamp() * 1000)),
        "last_bar_utc": str(int(stamps[-1].timestamp() * 1000)),
        "csv": LIVE_CSV.name,
        "csv_sha256": _sha256(csv_path),
        "raw_pages": len(raw_pages),
        "raw_sha256": hashlib.sha256(b"".join(raw_pages)).hexdigest(),
        "note": "The unclosed final bar is excluded. Rows are oldest-first.",
        # --- added by M-DATA-01A, flat, additive ---
        "identity_schema": "dataset-identity/1",
        "source_id": SOURCE_ID,
        "venue": VENUE,
        "market_category": CATEGORY,
        "parser_name": PARSER_NAME,
        "parser_version": PARSER_VERSION,
        "transform": transform,
        "raw_pages_sha256": raw_pages_sha256(raw_pages),
    }
    manifest["dataset_identity"] = identity_of(manifest)
    return manifest


def refresh(*, now=None, dry_run=False, fetch=None):
    """Fetch, validate, then replace. Returns the manifest that was written.

    `fetch` is injectable so a test can drive the failure paths without a
    network call. It defaults to `fetch_bars.fetch_range`.
    """
    now = now or datetime.now(timezone.utc)
    fetch = fetch or fetch_range

    try:
        rows, raw_pages = fetch(SYMBOL, INTERVAL, HISTORY_DAYS, CATEGORY,
                                now=now)
    except FetchError as exc:
        raise RefreshError(f"fetch failed: {exc}") from None
    if not rows:
        raise RefreshError("fetch returned no rows")

    # Bybit serves more history than the spec covers. The spec's dataset starts
    # at FIRST_BAR_UTC, so the extra earlier bars are dropped rather than kept:
    # keeping them would change the EMA seed and make this a different dataset.
    rows = _trim_to_spec_start(rows)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(rows, STAGING_CSV, transform=DEFAULT_TRANSFORM)
    try:
        parsed, stamps = validate_csv(STAGING_CSV, now=now)
        manifest = build_manifest(STAGING_CSV, rows=parsed, stamps=stamps,
                                  raw_pages=raw_pages, now=now)
        STAGING_MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n",
                                    encoding="utf-8")
        if dry_run:
            return manifest
        # The manifest is moved first: if the process dies between the two
        # replaces, the CSV is the old one and the manifest describes the new
        # one, which the next run detects as a hash mismatch rather than
        # silently trusting. The reverse order would leave a new CSV described
        # by an old manifest, which reads as valid.
        os.replace(STAGING_MANIFEST, LIVE_MANIFEST)
        os.replace(STAGING_CSV, LIVE_CSV)
        # OD-3 seal evidence (D39): one append-only record per refresh.
        seal.record_seal(LIVE_CSV, LIVE_MANIFEST, SEAL_LEDGER, now=now)
        return manifest
    finally:
        for leftover in (STAGING_CSV, STAGING_MANIFEST):
            if leftover.exists():
                leftover.unlink()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true",
                        help="validate and report, do not replace the live file")
    args = parser.parse_args()

    try:
        manifest = refresh(dry_run=args.dry_run)
    except RefreshError as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 2

    verb = "validated" if args.dry_run else "wrote"
    print(f"{verb} {LIVE_CSV.name}: {manifest['rows']} rows")
    print(f"sha256 {manifest['csv_sha256']}")
    print(f"first {manifest['first_bar_utc']} last {manifest['last_bar_utc']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
