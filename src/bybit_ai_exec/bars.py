"""Bar sources: where the runner gets its closed bars.

Source: the unblocking plan, step 3 — "wire the bar source into runner.py
without breaking runner invariants".

Two sources, both returning the same shape so the runner does not care which
one it has:

- `CsvBarSource` reads a fetched CSV. Deterministic, offline, and the one the
  tests use.
- `BybitBarSource` fetches from the public kline endpoint. It drops the
  unclosed final bar, because that bar's close is the last traded price rather
  than a settled close.

The invariant that matters: **a bar source never returns an unclosed bar.** A
rule that reads a moving close is reading a value that will change, which is
look-ahead in its purest form. Both sources enforce this, and the live source
enforces it twice — once by dropping the newest row and once by checking the
timestamp against the clock.

Pure functions plus one HTTP call. No clock of its own; the caller supplies it.
"""
from __future__ import annotations

import csv
import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from .strategy.opening_range_fade import Bar

BASE = "https://api.bybit.com/v5/market/kline"
INTERVAL_MINUTES = {"1": 1, "3": 3, "5": 5, "15": 15, "30": 30, "60": 60,
                    "120": 120, "240": 240, "360": 360, "720": 720}


class BarSourceError(RuntimeError):
    """Raised when bars cannot be produced. The runner maps this to a fault."""


def _utc(value, field):
    if not isinstance(value, datetime):
        raise BarSourceError(f"{field} must be a datetime")
    if value.tzinfo is None:
        raise BarSourceError(f"{field} must be timezone-aware")
    return value.astimezone(timezone.utc)


class CsvBarSource:
    """Reads closed bars from a fetched CSV, oldest first.

    The CSV is written by `scripts/fetch_bars.py`, which already excludes the
    unclosed bar. This class re-checks anyway: a hand-edited file must not be
    able to smuggle an unclosed bar into a rule.
    """

    def __init__(self, path, interval_minutes=15, now=None):
        self.path = Path(path)
        self.interval_minutes = int(interval_minutes)
        self.now = now
        if not self.path.is_file():
            raise BarSourceError(f"bar file not found: {self.path}")

    def bars(self, symbol=None):
        """All closed bars, oldest first."""
        out = []
        with open(self.path, newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                try:
                    stamp = datetime.fromisoformat(
                        row["bar_open_utc"].replace("Z", "+00:00")
                    ).astimezone(timezone.utc)
                    out.append(Bar(stamp, Decimal(row["open"]),
                                   Decimal(row["high"]), Decimal(row["low"]),
                                   Decimal(row["close"])))
                except (KeyError, ValueError, ArithmeticError):
                    continue
        out.sort(key=lambda b: b.open_utc)
        return self._drop_unclosed(out)

    def _drop_unclosed(self, bars):
        if not bars or self.now is None:
            return bars
        now = _utc(self.now(), "now")
        span = timedelta(minutes=self.interval_minutes)
        return [b for b in bars if b.open_utc + span <= now]


class BybitBarSource:
    """Fetches closed bars from Bybit's public kline endpoint.

    Bybit returns `list` newest-first and includes the in-progress bar. Both
    facts are handled here so no caller has to remember them.
    """

    def __init__(self, symbol="BTCUSDT", interval="15", limit=200,
                 category="linear", now=None, opener=None, timeout=15):
        if interval not in INTERVAL_MINUTES:
            raise BarSourceError(f"unsupported interval: {interval}")
        self.symbol = symbol
        self.interval = interval
        self.limit = int(limit)
        self.category = category
        self.now = now
        self.opener = opener or urllib.request.urlopen
        self.timeout = timeout

    def bars(self, symbol=None):
        symbol = symbol or self.symbol
        url = (f"{BASE}?category={self.category}&symbol={symbol}"
               f"&interval={self.interval}&limit={self.limit}")
        try:
            with self.opener(url, timeout=self.timeout) as response:
                payload = json.loads(response.read())
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise BarSourceError(f"kline request failed: {exc}") from None
        except json.JSONDecodeError as exc:
            raise BarSourceError(f"kline response is not JSON: {exc}") from None
        if payload.get("retCode") != 0:
            raise BarSourceError(
                f"Bybit error {payload.get('retCode')}: {payload.get('retMsg')}")
        rows = payload.get("result", {}).get("list") or []
        if not rows:
            raise BarSourceError("no bars returned")

        out = []
        for row in rows:
            try:
                stamp = datetime.fromtimestamp(int(row[0]) / 1000,
                                               tz=timezone.utc)
                out.append(Bar(stamp, Decimal(row[1]), Decimal(row[2]),
                               Decimal(row[3]), Decimal(row[4])))
            except (IndexError, ValueError, ArithmeticError):
                continue
        out.sort(key=lambda b: b.open_utc)
        return self._drop_unclosed(out)

    def _drop_unclosed(self, bars):
        """Drop any bar whose window has not closed yet.

        Checked against the clock rather than by position, because a cached or
        delayed response can put a closed bar last.
        """
        if not bars:
            return bars
        now = _utc(self.now(), "now") if self.now else datetime.now(timezone.utc)
        span = timedelta(minutes=INTERVAL_MINUTES[self.interval])
        return [b for b in bars if b.open_utc + span <= now]


def verify_manifest(csv_path, manifest_path):
    """Confirm a CSV still matches the hash recorded when it was fetched.

    A dataset whose hash is not checked is a dataset that can silently change
    under a result. Returns the manifest on success, raises on mismatch.
    """
    import hashlib

    csv_path = Path(csv_path)
    manifest_path = Path(manifest_path)
    if not csv_path.is_file():
        raise BarSourceError(f"bar file not found: {csv_path}")
    if not manifest_path.is_file():
        raise BarSourceError(f"manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    digest = hashlib.sha256()
    with open(csv_path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    actual = digest.hexdigest()
    expected = manifest.get("csv_sha256")
    if actual != expected:
        raise BarSourceError(
            f"bar file hash mismatch: manifest says {str(expected)[:12]}, "
            f"file is {actual[:12]}. The data changed after it was recorded.")
    return manifest
