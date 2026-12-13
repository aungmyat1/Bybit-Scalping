"""Append-only, hash-chained signal log: the forward-evidence record for B1.

A forward sample is only evidence if nobody (including its author) can edit it
afterwards. This module keeps one JSON-lines file in which every record carries
the hash of the record before it, so an edit, a deletion or a reordering of any
record in the middle of the file breaks the chain at a known sequence number.

Record layout (one JSON object per line):

    seq           1-based position in the chain
    prev_hash     record_hash of seq-1 (64 zeros for seq 1)
    event         one of EVENTS
    written_utc   when the line was appended (UTC, ISO 8601)
    payload       event-specific object (numbers are strings, to stay exact)
    record_hash   sha256 over the canonical JSON of the record without
                  record_hash (prev_hash is part of it, hence the chain)

What the chain does and does not prove:

- It detects a changed, removed, inserted or reordered record anywhere before
  the last one.
- It cannot detect truncation of the *tail* (deleting the newest records
  leaves a valid shorter chain). Defence: copy `head_hash(path)` somewhere the
  log's owner cannot rewrite (a commit message, an email) from time to time.
- It does not authenticate the writer: someone who rewrites the whole file and
  recomputes every hash produces a valid chain. The head-hash anchor above is
  what catches that.

`append` refuses to write if the existing chain does not verify, so a broken log
is never silently extended. There is deliberately no update or delete function.

No network, no order path. File I/O only.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .spec import canonical

GENESIS_HASH = "0" * 64
DEFAULT_PATH = "var/b1_signal_log.jsonl"

SCAN_HEARTBEAT = "SCAN_HEARTBEAT"
SIGNAL = "SIGNAL"
OUTCOME = "OUTCOME"
BLOCKED = "BLOCKED"
EVENTS = (SCAN_HEARTBEAT, SIGNAL, OUTCOME, BLOCKED)


class SignalLogError(RuntimeError):
    """The log cannot be appended to or read as a valid chain."""


def compute_hash(record):
    """sha256 over the canonical JSON of `record` without its `record_hash`."""
    body = {k: v for k, v in record.items() if k != "record_hash"}
    return hashlib.sha256(canonical(body)).hexdigest()


def _read_lines(path):
    path = Path(path)
    if not path.is_file():
        return []
    with open(path, "rb") as handle:
        data = handle.read()
    if not data:
        return []
    return data.split(b"\n")


def _parse(path):
    """Return (records, error). `error` is (seq, reason) for the first line that
    cannot be parsed as a JSON object; records before it are still returned."""
    records = []
    lines = _read_lines(path)
    # A file written by `append` ends with a newline, so the final split item is
    # empty. Anything else in the last slot is a partial write.
    partial = None
    if lines and lines[-1] == b"":
        lines = lines[:-1]
    elif lines:
        partial = (len(lines), "last line has no trailing newline (partial write)")
        lines = lines[:-1]
    for position, raw in enumerate(lines, start=1):
        try:
            record = json.loads(raw.decode("utf-8"))
            if not isinstance(record, dict):
                raise ValueError("not an object")
        except (ValueError, UnicodeDecodeError):
            return records, (position, "line is not a valid JSON object")
        records.append(record)
    return records, partial


def verify_chain(path):
    """Check the whole chain. Returns `(ok, first_bad_seq, reason)`.

    `first_bad_seq` is the sequence number the chain expected at the first
    point where it fails, so a deleted or swapped record is reported at the
    position where the gap or the swap appears. An empty or missing file is a
    valid empty chain.
    """
    records, error = _parse(path)
    prev = GENESIS_HASH
    for position, record in enumerate(records, start=1):
        for key in ("seq", "prev_hash", "event", "written_utc", "payload",
                    "record_hash"):
            if key not in record:
                return False, position, f"record is missing '{key}'"
        if record["seq"] != position:
            return False, position, (
                f"expected seq {position}, found {record['seq']!r} "
                f"(record deleted, inserted or reordered)")
        if record["prev_hash"] != prev:
            return False, position, "prev_hash does not match the previous record"
        if record["event"] not in EVENTS:
            return False, position, f"unknown event {record['event']!r}"
        if compute_hash(record) != record["record_hash"]:
            return False, position, "record_hash does not match the record content"
        prev = record["record_hash"]
    if error is not None:
        return False, error[0], error[1]
    return True, None, "ok"


def read_all(path):
    """All records, oldest first. Raises SignalLogError if the chain is broken,
    because a record from a broken chain is not evidence."""
    ok, bad_seq, reason = verify_chain(path)
    if not ok:
        raise SignalLogError(f"chain broken at seq {bad_seq}: {reason}")
    return _parse(path)[0]


def head_hash(path):
    """The newest record_hash (or the genesis hash for an empty log)."""
    records = read_all(path)
    return records[-1]["record_hash"] if records else GENESIS_HASH


def verify_anchor(path, seq, record_hash):
    """Check an anchor copied out earlier: the record at `seq` must carry
    `record_hash` and the chain must verify through that record. Returns
    `(ok, message)`; a message starting "chain" means the chain itself is
    broken at or before the anchor. A break after the anchor does not
    invalidate the anchor, and is mentioned."""
    ok, bad_seq, reason = verify_chain(path)
    if not ok and bad_seq <= seq:
        return False, (f"chain broken at seq {bad_seq}, at or before the "
                       f"anchor: {reason}")
    records = _parse(path)[0]
    if seq < 1 or seq > len(records):
        return False, (f"anchor seq {seq} is not in the log ({len(records)} "
                       f"records): the log is shorter than when anchored")
    found = records[seq - 1]["record_hash"]
    if found != record_hash:
        return False, (f"record {seq} has hash {found}, not the anchored "
                       f"{record_hash}: the log differs from the anchored one")
    note = "" if ok else f" (the chain is broken later, at seq {bad_seq})"
    return True, (f"record {seq} has the anchored hash and the chain verifies "
                  f"through it{note}")


class LogWriter:
    """Appends many records after verifying the chain once.

    `append` re-verifies the whole file on every call, which is correct but
    quadratic for a first scan of thousands of bars. A writer verifies at
    construction, then guards each write by checking that the file is still
    exactly the size it left it, so another writer (or an edit) between two
    appends is refused rather than silently chained onto.
    """

    def __init__(self, path):
        self.path = Path(path)
        ok, bad_seq, reason = verify_chain(self.path)
        if not ok:
            raise SignalLogError(
                f"refusing to append: chain broken at seq {bad_seq}: {reason}")
        records = _parse(self.path)[0]
        self._seq = len(records)
        self._prev = records[-1]["record_hash"] if records else GENESIS_HASH
        self._size = self.path.stat().st_size if self.path.is_file() else 0

    def append(self, event_type, payload, now=None):
        if event_type not in EVENTS:
            raise SignalLogError(f"unknown event type {event_type!r}")
        if not isinstance(payload, dict):
            raise SignalLogError("payload must be a JSON object")
        size = self.path.stat().st_size if self.path.is_file() else 0
        if size != self._size:
            raise SignalLogError(
                "refusing to append: the log changed since it was verified")
        stamp = now if now is not None else datetime.now(timezone.utc)
        if stamp.tzinfo is None:
            raise SignalLogError("now must be timezone-aware")
        record = {
            "seq": self._seq + 1,
            "prev_hash": self._prev,
            "event": event_type,
            "written_utc": stamp.astimezone(timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%S.%fZ"),
            # Round-trip through canonical JSON so what is hashed is exactly
            # what is read back (Decimals become strings, key order is fixed).
            "payload": json.loads(canonical(payload)),
        }
        record["record_hash"] = compute_hash(record)
        line = canonical(record) + b"\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "ab") as handle:
            handle.write(line)
            handle.flush()
        self._seq += 1
        self._prev = record["record_hash"]
        self._size += len(line)
        return record


def append(path, event_type, payload, now=None):
    """Append one record and return it.

    Refuses (raises SignalLogError) if the existing chain does not verify, if
    the event type is unknown, or if the payload is not a JSON object.
    """
    return LogWriter(path).append(event_type, payload, now=now)
