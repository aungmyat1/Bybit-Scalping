"""OD-3 seal: the protected verification population (D39).

D39 names the population: BTC, ETH and SOL USDT linear bars, H4 and H1, that
open on or after 2026-12-07 00:00 UTC. Development and selection code must
never receive one of those bars. Only an explicit verification entry point
may, once per frozen candidate.

Four pieces, all fail-closed:

1. `SEAL_CUTOFF_UTC` and `SEALED_SERIES` -- the one place the population is
   defined. Nothing else in the repository spells the date.
2. `withhold_sealed()` -- the research filter. It returns the bars that open
   before the cut-off and the number it withheld. `scripts/stop_distribution.py`
   `load_bars()` (the loader every B1 research script uses) calls it, so a
   refresh that stores sealed bars cannot leak them into research.
   `refuse_sealed()` is the guard: it raises when a sealed bar is present, for
   code that must never even be handed one (the funnel stages).
3. `verification_bars()` -- the only door to sealed bars. It needs a named
   `verification_run_id`, a 64-hex `spec_sha256`, and a holdout registry in
   which it opens the window once (`edgelab.holdout`). It is a hook for T-X9;
   nothing in the repository calls it.
4. The seal ledger -- `record_seal()` appends one hash-chained record per
   refresh and `verify_seal()` recomputes the latest record per series from
   the files. Detection only.

**Purge and embargo (D32, T-V1).** T-V1 places the gap on the *verification*
side: the population "starts no earlier than the end of development data plus
an embargo of at least the longest trade holding time in development", and a
trade open across the boundary counts as development exposure. Development
data therefore ends at the cut-off and nothing extra is withheld from it
(`DEVELOPMENT_PURGE_BARS = 0`, owner decision D40). `verification_bars()`
requires an explicit embargo and refuses one shorter than
`MIN_EMBARGO_MINUTES`, the longest development holding time measured on B1.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

SEAL_CUTOFF_UTC = datetime(2026, 12, 7, 0, 0, tzinfo=timezone.utc)

SEALED_SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT")
SEALED_INTERVALS = ("240", "60")          # H4, H1 (Bybit interval minutes)
SEALED_SERIES = tuple((s, i) for s in SEALED_SYMBOLS for i in SEALED_INTERVALS)

# See the module docstring: T-V1 puts the gap on the verification side (D40).
DEVELOPMENT_PURGE_BARS = 0

# The minimum verification embargo (T-V1, D40): the longest trade holding time
# measured in development. Measured 2026-12-05 over the full B1 grid (3 symbols
# x 27 cells, backtest_trend.backtest on the stored H4 data): 337 H4 bars,
# SOLUSDT entry 40 / exit 30 / EMA 150, entered 2022-04-25 04:00 UTC.
# Expressed in minutes so it applies to H4 and H1 alike. A new family with a
# longer holding time must raise this before its verification.
MIN_EMBARGO_MINUTES = 337 * 240

# Operational, not development (D40): the live forward signal scan may read
# sealed bars; its outputs must never feed research or selection.
OPERATIONAL_EXEMPT = ("b1_signal_scan.py",)

# The holdout-registry window the verification hook opens.
SEAL_WINDOW_ID = "OD3_FORWARD_FROM_2026_12_07"

SEAL_LEDGER = "docs/evidence/SEAL_LEDGER.jsonl"
GENESIS = "0" * 64

# `BTCUSDT_240m_bars.csv` -> ("BTCUSDT", "240"). Anything else is unknown.
_SERIES_NAME = re.compile(r"^([A-Z0-9]+USDT)_([0-9]+)m_bars\.csv$")


class SealRefusal(RuntimeError):
    """Development code was handed a sealed bar, or asked for one."""


class SealError(ValueError):
    """The seal ledger or a seal argument is malformed."""


def series_of(path):
    """(symbol, interval) from a bar CSV's name, or None when unrecognised."""
    match = _SERIES_NAME.match(Path(path).name)
    return (match.group(1), match.group(2)) if match else None


def is_sealed_series(symbol, interval):
    return (symbol, str(interval)) in SEALED_SERIES


def _open_utc(bar):
    moment = getattr(bar, "open_utc", None)
    if not isinstance(moment, datetime) or moment.tzinfo is None:
        raise SealError("bar has no timezone-aware open_utc")
    return moment


def is_sealed_bar(bar):
    return _open_utc(bar) >= SEAL_CUTOFF_UTC


def _applies(symbol, interval):
    # An unknown series is treated as sealed: the fail-closed direction is to
    # withhold, because an unlabelled file cannot be shown to be outside the
    # population.
    if symbol is None or interval is None:
        return True
    return is_sealed_series(symbol, interval)


def withhold_sealed(bars, *, symbol=None, interval=None):
    """(bars before the cut-off, number withheld) for development use.

    Order is preserved. For a series outside the sealed set every bar is kept.
    """
    bars = list(bars)
    if not _applies(symbol, interval):
        return bars, 0
    kept = [b for b in bars if not is_sealed_bar(b)]
    return kept, len(bars) - len(kept)


def refuse_sealed(bars, *, symbol=None, interval=None, context="development"):
    """Raise SealRefusal if any bar is sealed; otherwise return the bars."""
    bars = list(bars)
    if _applies(symbol, interval):
        sealed = sum(1 for b in bars if is_sealed_bar(b))
        if sealed:
            raise SealRefusal(
                f"{context} code was handed {sealed} sealed bar(s) opening at "
                f"or after {SEAL_CUTOFF_UTC.isoformat()} (OD-3, D39)")
    return bars


def verification_bars(bars, *, verification_run_id, spec_sha256, registry,
                      embargo_bars, symbol, interval):
    """The only door to sealed bars (T-X9 hook; nothing calls it yet).

    Opens `SEAL_WINDOW_ID` in the given `edgelab.holdout.HoldoutRegistry`,
    which refuses a second open, then returns the sealed bars after the
    embargo. Every argument is keyword-only and required.
    """
    if not isinstance(verification_run_id, str) or not verification_run_id:
        raise SealRefusal("verification_run_id is required to read sealed bars")
    if not isinstance(embargo_bars, int) or isinstance(embargo_bars, bool) \
            or embargo_bars < 0:
        raise SealError("embargo_bars must be a non-negative int (T-V1)")
    if not is_sealed_series(symbol, interval):
        raise SealError(f"{symbol} {interval} is not in the sealed set")
    if embargo_bars * int(interval) < MIN_EMBARGO_MINUTES:
        raise SealRefusal(
            f"embargo of {embargo_bars} x {interval}m bars is shorter than the "
            f"longest development holding time ({MIN_EMBARGO_MINUTES} minutes, "
            f"T-V1/D40)")
    registry.open(SEAL_WINDOW_ID, spec_sha256=spec_sha256,
                  opener=f"verification:{verification_run_id}")
    sealed = [b for b in bars if is_sealed_bar(b)]
    return sealed[embargo_bars:]


# -- seal ledger ---------------------------------------------------------

def _canon(body):
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode()


def _sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _count_rows(csv_path):
    """(rows before the cut-off, rows at or after it) from a bar CSV."""
    import csv

    before = after = 0
    with open(csv_path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            stamp = row.get("bar_open_utc", "")
            if stamp.isdigit():
                moment = datetime.fromtimestamp(int(stamp) / 1000, timezone.utc)
            else:
                moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if moment >= SEAL_CUTOFF_UTC:
                after += 1
            else:
                before += 1
    return before, after


def _seal_body(csv_path, manifest_path):
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    series = series_of(csv_path)
    if series is None:
        raise SealError(f"not a recognised bar CSV name: {Path(csv_path).name}")
    before, after = _count_rows(csv_path)
    return {
        "cutoff_utc": SEAL_CUTOFF_UTC.isoformat().replace("+00:00", "Z"),
        "symbol": series[0],
        "interval": series[1],
        "csv": Path(csv_path).name,
        "csv_sha256": _sha256_file(csv_path),
        "manifest_csv_sha256": manifest.get("csv_sha256"),
        "dataset_identity": manifest.get("dataset_identity"),
        "rows_before_cutoff": before,
        "rows_at_or_after_cutoff": after,
    }


def ledger_records(ledger_path):
    """Every record, with the hash chain checked. Raises SealError if broken."""
    path = Path(ledger_path)
    if not path.is_file():
        return []
    records, prev = [], GENESIS
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        record = json.loads(line)
        body = {k: v for k, v in record.items() if k != "sha256"}
        if record.get("prev_sha256") != prev:
            raise SealError(f"seal ledger line {number}: chain broken")
        if hashlib.sha256(_canon(body)).hexdigest() != record.get("sha256"):
            raise SealError(f"seal ledger line {number}: record altered")
        prev = record["sha256"]
        records.append(record)
    return records


def record_seal(csv_path, manifest_path, ledger_path, *, now):
    """Append one seal record for a refreshed series. Append-only."""
    records = ledger_records(ledger_path)
    body = _seal_body(csv_path, manifest_path)
    body["recorded_utc"] = now.astimezone(timezone.utc).isoformat().replace(
        "+00:00", "Z")
    body["prev_sha256"] = records[-1]["sha256"] if records else GENESIS
    body["sha256"] = hashlib.sha256(_canon(body)).hexdigest()
    path = Path(ledger_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(body, sort_keys=True) + "\n")
    return body


def verify_seal(ledger_path, data_dir):
    """Recompute the latest record per series from the files. Detection only.

    Returns a list of (symbol, interval, problem) tuples; empty means every
    latest record matches. A broken chain raises SealError.
    """
    latest = {}
    for record in ledger_records(ledger_path):
        latest[(record["symbol"], record["interval"])] = record
    problems = []
    for (symbol, interval), record in sorted(latest.items()):
        csv_path = Path(data_dir) / record["csv"]
        manifest_path = Path(data_dir) / record["csv"].replace(
            "_bars.csv", "_manifest.json")
        if not csv_path.is_file() or not manifest_path.is_file():
            problems.append((symbol, interval, "file missing"))
            continue
        current = _seal_body(csv_path, manifest_path)
        for key, value in current.items():
            if record.get(key) != value:
                problems.append((symbol, interval, f"{key} changed"))
    return problems
