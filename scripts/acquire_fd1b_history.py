"""One bounded, raw-retaining BTC H4 acquisition. No research or ledger writes.

See docs/06-plans/cards/FD1B_DATA_ADMISSION.md. Output is pending independent
admission, never automatically usable research evidence. All dates are UTC.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_bars as writer  # noqa: E402
from bybit_ai_exec.dataset_identity import verify_identity  # noqa: E402

ENDPOINT = "https://api.bybit.com/v5/market/kline"
START = datetime(2020, 7, 12, 4, tzinfo=timezone.utc)
END = datetime(2026, 12, 7, tzinfo=timezone.utc)
STEP_MS = 4 * 60 * 60 * 1000
PAGE_LIMIT = 1000
MAX_PAGES = 20
MAX_ATTEMPTS = 60
MAX_DATA_RESPONSE_BYTES = 8 * 1024 * 1024


class AcquisitionRefusal(ValueError):
    pass


class CapturedResponseRefusal(AcquisitionRefusal):
    """A refused response whose complete bytes must still be retained."""

    def __init__(self, message, raw):
        super().__init__(message)
        self.raw = raw


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(path, payload):
    Path(path).write_text(json.dumps(payload, sort_keys=True, indent=2) + "\n",
                          encoding="utf-8", newline="\n")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise AcquisitionRefusal("redirect refused; exact public origin only")


def http_get(url):
    """No account endpoints, cookies or API credentials; no redirected origin."""
    parts = urllib.parse.urlsplit(url)
    if (parts.scheme, parts.netloc, parts.path) != (
            "https", "api.bybit.com", "/v5/market/kline"):
        raise AcquisitionRefusal("endpoint refused")
    opener = urllib.request.build_opener(NoRedirect())
    request = urllib.request.Request(url, method="GET")
    with opener.open(request, timeout=20) as response:
        # Retention is separate from admission. Reading a prefix silently loses
        # evidence; retain the complete response even when size refuses its use.
        raw = response.read()
        if len(raw) > MAX_DATA_RESPONSE_BYTES:
            raise CapturedResponseRefusal("response exceeds data size budget", raw)
        return raw


def output_directory(path):
    p = Path(path).resolve()
    if p == ROOT or ROOT in p.parents:
        raise AcquisitionRefusal("output must be outside the repository")
    if p.exists() and (not p.is_dir() or any(p.iterdir())):
        raise AcquisitionRefusal("output must be new or empty")
    p.mkdir(parents=True, exist_ok=True)
    return p


def decode(raw, start_ms, request_end_ms):
    """Check every timestamp before inspecting any OHLC value of its row."""
    try:
        obj = json.loads(raw)
    except (ValueError, UnicodeError) as exc:
        raise AcquisitionRefusal("response is not JSON") from exc
    if not isinstance(obj, dict) or obj.get("retCode") != 0:
        raise AcquisitionRefusal("venue returned nonzero/missing retCode")
    result = obj.get("result", {})
    if not isinstance(result, dict):
        raise AcquisitionRefusal("invalid result object")
    if result.get("symbol") != "BTCUSDT" or result.get("category") != "linear":
        raise AcquisitionRefusal("response symbol/category mismatch")
    rows = result.get("list")
    if not isinstance(rows, list) or not rows or len(rows) > PAGE_LIMIT:
        raise AcquisitionRefusal("empty/invalid page before complete coverage")
    stamps = []
    for row in rows:
        if not isinstance(row, list) or len(row) != 7:
            raise AcquisitionRefusal("invalid kline shape")
        if not isinstance(row[0], str) or not row[0].isdigit():
            raise AcquisitionRefusal("invalid timestamp")
        stamp = int(row[0])
        if stamp >= int(END.timestamp() * 1000):
            raise AcquisitionRefusal("sealed timestamp; OHLC not used")
        if stamp < start_ms or stamp > request_end_ms or stamp % STEP_MS:
            raise AcquisitionRefusal("timestamp outside requested/aligned bounds")
        stamps.append(stamp)
    if stamps != sorted(stamps, reverse=True) or len(set(stamps)) != len(stamps):
        raise AcquisitionRefusal("duplicate/out-of-order page timestamps")
    for row in rows:
        if any(not isinstance(v, str) for v in row[1:]):
            raise AcquisitionRefusal("numeric fields must preserve string spelling")
        try:
            o, h, l, c, volume, turnover = map(Decimal, row[1:])
        except InvalidOperation as exc:
            raise AcquisitionRefusal("invalid numeric value") from exc
        if not all(v.is_finite() for v in (o, h, l, c, volume, turnover)):
            raise AcquisitionRefusal("nonfinite numeric value")
        if min(o, h, l, c) <= 0 or volume < 0 or turnover < 0:
            raise AcquisitionRefusal("invalid price/volume")
        if l > min(o, c) or h < max(o, c) or h < l:
            raise AcquisitionRefusal("inconsistent OHLC")
    return rows


def acquire(out, *, start=START, end=END, get=http_get, sleep=time.sleep,
            now=None, max_pages=MAX_PAGES, max_attempts=MAX_ATTEMPTS):
    """Injectable transport/clock for preflight; CLI uses approved fixed bounds."""
    out = output_directory(out)
    receipt = {"status": "REFUSED", "endpoint": ENDPOINT, "requests": [],
               "pages": [], "strategy_evaluated": False,
               "admission": "PENDING_INDEPENDENT_CHECK"}
    try:
        now = now or datetime.now(timezone.utc)
        if (start.tzinfo is None or end.tzinfo is None or now.tzinfo is None
                or start < START or end > END or start >= end):
            raise AcquisitionRefusal("dates outside approved historical scope")
        if now < end:
            raise AcquisitionRefusal("approved end has not closed; no network request")
        if not (1 <= max_pages <= MAX_PAGES and 1 <= max_attempts <= MAX_ATTEMPTS):
            raise AcquisitionRefusal("request budget outside approved bounds")
        lo, hi = int(start.timestamp() * 1000), int(end.timestamp() * 1000)
        if lo % STEP_MS or hi % STEP_MS:
            raise AcquisitionRefusal("unaligned bounds")
        receipt.update(start_utc=start.isoformat(), end_exclusive_utc=end.isoformat(),
                       acquired_utc=now.isoformat(), max_pages=max_pages,
                       max_attempts=max_attempts)
        (out / "raw").mkdir()
        collected, raw_pages, attempts, cursor = {}, [], 0, hi - 1
        while True:
            if len(raw_pages) >= max_pages:
                raise AcquisitionRefusal("page budget exhausted before coverage")
            params = dict(category="linear", symbol="BTCUSDT", interval="240",
                          limit=PAGE_LIMIT, start=lo, end=cursor)
            url = ENDPOINT + "?" + urllib.parse.urlencode(params)
            raw = None
            for retry in range(3):
                if attempts >= max_attempts:
                    raise AcquisitionRefusal("attempt budget exhausted")
                if attempts:
                    sleep(1)
                attempts += 1
                record = {"attempt": attempts, "params": params, "url": url}
                receipt["requests"].append(record)
                try:
                    raw = get(url)
                    if not isinstance(raw, bytes):
                        raise AcquisitionRefusal("transport must return exact bytes")
                    name = f"raw/page-{len(raw_pages):03d}.json"
                    (out / name).write_bytes(raw)
                    record.update(raw=name, sha256=sha(raw), retained_bytes=len(raw),
                                  capture_complete=True, hash_scope="complete_body")
                    break
                except CapturedResponseRefusal as exc:
                    name = f"raw/refused-response-{attempts:03d}.bin"
                    (out / name).write_bytes(exc.raw)
                    record.update(raw=name, sha256=sha(exc.raw),
                                  retained_bytes=len(exc.raw), capture_complete=True,
                                  hash_scope="complete_body")
                    raise
                except urllib.error.HTTPError as exc:
                    error_raw = exc.read()
                    name = f"raw/http-error-{attempts:03d}.bin"
                    (out / name).write_bytes(error_raw)
                    record.update(http_status=exc.code, raw=name, sha256=sha(error_raw),
                                  retained_bytes=len(error_raw), capture_complete=True,
                                  hash_scope="complete_body")
                    raise AcquisitionRefusal(f"HTTP {exc.code}; no alternate endpoint") from exc
                except (urllib.error.URLError, TimeoutError, OSError) as exc:
                    record["error"] = type(exc).__name__ + ": " + str(exc)
                    if retry == 2:
                        raise AcquisitionRefusal("transport retry budget exhausted") from exc
                finally:
                    save(out / "receipt.json", receipt)
            rows = decode(raw, lo, cursor)
            oldest = min(int(row[0]) for row in rows)
            for row in rows:
                stamp = int(row[0])
                if stamp in collected:
                    raise AcquisitionRefusal("overlapping/repeated page")
                collected[stamp] = row
            receipt["pages"].append({"raw": record["raw"], "sha256": sha(raw),
                                      "count": len(rows), "request": params})
            raw_pages.append(raw)
            if oldest == lo:
                break
            if oldest > cursor:
                raise AcquisitionRefusal("pagination made no progress")
            cursor = oldest - 1
        stamps = sorted(collected)
        if (stamps[0] != lo or stamps[-1] != hi - STEP_MS
                or len(stamps) != (hi - lo) // STEP_MS
                or any(b - a != STEP_MS for a, b in zip(stamps, stamps[1:]))):
            raise AcquisitionRefusal("incomplete/gapped historical coverage")
        ordered = [collected[s] for s in stamps]
        csv_path = out / "BTCUSDT_240m_bars.csv"
        writer.write_csv(ordered, csv_path, transform=writer.DEFAULT_TRANSFORM)
        manifest = writer.write_manifest(out / "BTCUSDT_240m_manifest.json",
            symbol="BTCUSDT", interval="240", rows=ordered, csv_path=csv_path,
            raw_pages=raw_pages, now=now, market_category="linear")
        verify_identity(manifest)
        receipt.update(status="ACQUIRED_PENDING_CHECK", rows=len(ordered),
                       dataset_identity=manifest["dataset_identity"],
                       csv_sha256=manifest["csv_sha256"], attempts=attempts,
                       coverage="complete contiguous H4", funding_included=False,
                       source_sha256={str(p.relative_to(ROOT)): sha(p.read_bytes())
                           for p in [Path(__file__), Path(writer.__file__),
                                     ROOT / "src/bybit_ai_exec/dataset_identity.py"]})
        save(out / "receipt.json", receipt)
        return receipt
    except Exception as exc:
        receipt.update(status="REFUSED", error=type(exc).__name__ + ": " + str(exc))
        save(out / "receipt.json", receipt)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        result = acquire(args.out)
    except (AcquisitionRefusal, ValueError, OSError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
