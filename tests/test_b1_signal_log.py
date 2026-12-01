"""The signal log is the only forward-evidence source, so it must be tamper-evident."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec import signal_log
from bybit_ai_exec.signal_log import SignalLogError, append, read_all, verify_chain

NOW = datetime(2026, 12, 3, 0, 0, tzinfo=timezone.utc)


def _build(path, n=5):
    for k in range(n):
        append(path, signal_log.SCAN_HEARTBEAT,
               {"bar_open_utc": f"bar{k}", "signal": False}, now=NOW)


def _lines(path):
    return path.read_bytes().split(b"\n")[:-1]


def _write(path, lines):
    path.write_bytes(b"\n".join(lines) + b"\n")


def test_empty_and_missing_log_is_a_valid_chain(tmp_path):
    assert verify_chain(tmp_path / "none.jsonl") == (True, None, "ok")
    (tmp_path / "e.jsonl").write_bytes(b"")
    assert verify_chain(tmp_path / "e.jsonl")[0] is True


def test_append_builds_a_chain_and_records_the_fields(tmp_path):
    path = tmp_path / "log.jsonl"
    first = append(path, signal_log.SIGNAL, {"entry": Decimal("1.50")}, now=NOW)
    second = append(path, signal_log.BLOCKED, {"why": "x"}, now=NOW)
    assert first["seq"] == 1 and first["prev_hash"] == "0" * 64
    assert second["seq"] == 2 and second["prev_hash"] == first["record_hash"]
    assert first["written_utc"].startswith("2026-12-03T00:00:00")
    assert first["payload"]["entry"] == "1.50"          # exact, not a float
    assert verify_chain(path) == (True, None, "ok")
    assert signal_log.compute_hash(first) == first["record_hash"]
    assert [r["seq"] for r in read_all(path)] == [1, 2]


def test_unknown_event_and_naive_clock_are_refused(tmp_path):
    path = tmp_path / "log.jsonl"
    with pytest.raises(SignalLogError):
        append(path, "TRADE", {}, now=NOW)
    with pytest.raises(SignalLogError):
        append(path, signal_log.SIGNAL, {}, now=datetime(2026, 1, 1))
    assert not path.exists()


def test_editing_a_middle_record_is_detected_at_that_seq(tmp_path):
    path = tmp_path / "log.jsonl"
    _build(path)
    lines = _lines(path)
    record = json.loads(lines[2])
    record["payload"]["signal"] = True            # flip a heartbeat after the fact
    lines[2] = json.dumps(record).encode()
    _write(path, lines)
    ok, seq, reason = verify_chain(path)
    assert (ok, seq) == (False, 3)
    assert "record_hash" in reason


def test_edit_with_recomputed_hash_breaks_the_next_link(tmp_path):
    path = tmp_path / "log.jsonl"
    _build(path)
    lines = _lines(path)
    record = json.loads(lines[1])
    record["payload"]["signal"] = True
    record["record_hash"] = signal_log.compute_hash(record)
    lines[1] = json.dumps(record).encode()
    _write(path, lines)
    ok, seq, reason = verify_chain(path)
    assert (ok, seq) == (False, 3)
    assert "prev_hash" in reason


def test_deleting_a_middle_record_is_detected(tmp_path):
    path = tmp_path / "log.jsonl"
    _build(path)
    lines = _lines(path)
    del lines[2]                                   # seq 3 removed
    _write(path, lines)
    ok, seq, reason = verify_chain(path)
    assert (ok, seq) == (False, 3)
    assert "expected seq 3" in reason


def test_reordering_records_is_detected(tmp_path):
    path = tmp_path / "log.jsonl"
    _build(path)
    lines = _lines(path)
    lines[1], lines[2] = lines[2], lines[1]
    _write(path, lines)
    ok, seq, _reason = verify_chain(path)
    assert (ok, seq) == (False, 2)


def test_inserting_a_forged_record_is_detected(tmp_path):
    path = tmp_path / "log.jsonl"
    _build(path)
    lines = _lines(path)
    forged = json.loads(lines[1])
    forged["payload"] = {"bar_open_utc": "forged", "signal": True}
    forged["record_hash"] = signal_log.compute_hash(forged)
    lines.insert(2, json.dumps(forged).encode())
    _write(path, lines)
    ok, seq, _reason = verify_chain(path)
    assert ok is False and seq == 3


def test_partial_last_line_and_garbage_are_detected(tmp_path):
    path = tmp_path / "log.jsonl"
    _build(path, 3)
    with open(path, "ab") as handle:
        handle.write(b'{"seq": 4, "pre')
    ok, seq, reason = verify_chain(path)
    assert (ok, seq) == (False, 4) and "partial" in reason
    path.write_bytes(path.read_bytes().rsplit(b"\n", 1)[0] + b"\nnot json\n")
    assert verify_chain(path)[:2] == (False, 4)


def test_append_refuses_on_a_broken_chain_and_writes_nothing(tmp_path):
    path = tmp_path / "log.jsonl"
    _build(path)
    lines = _lines(path)
    del lines[1]
    _write(path, lines)
    before = path.read_bytes()
    with pytest.raises(SignalLogError, match="refusing to append"):
        append(path, signal_log.SIGNAL, {"x": 1}, now=NOW)
    assert path.read_bytes() == before
    with pytest.raises(SignalLogError):
        read_all(path)


def test_tail_truncation_is_the_documented_blind_spot(tmp_path):
    """The chain cannot see deleted newest records; the head hash can."""
    path = tmp_path / "log.jsonl"
    _build(path)
    head = signal_log.head_hash(path)
    _write(path, _lines(path)[:-1])
    assert verify_chain(path)[0] is True
    assert signal_log.head_hash(path) != head      # an external anchor catches it


def test_module_has_no_update_or_delete_api():
    public = {name for name in dir(signal_log) if not name.startswith("_")}
    assert not {n for n in public if "delete" in n or "update" in n
                or "remove" in n or "rewrite" in n}


def test_verify_anchor(tmp_path):
    path = tmp_path / "log.jsonl"
    _build(path, 6)
    records = read_all(path)
    good = records[2]["record_hash"]
    assert signal_log.verify_anchor(path, 3, good)[0] is True
    ok, msg = signal_log.verify_anchor(path, 3, "0" * 64)
    assert not ok and "differs" in msg
    ok, msg = signal_log.verify_anchor(path, 9, good)
    assert not ok and "shorter" in msg
    assert not signal_log.verify_anchor(path, 0, good)[0]
    # Break after the anchor: anchor still holds; break at or before: it does not.
    lines = _lines(path)
    broken = tmp_path / "b.jsonl"
    _write(broken, lines[:4] + lines[5:])
    assert signal_log.verify_anchor(broken, 3, good)[0] is True
    ok, msg = signal_log.verify_anchor(broken, 6, records[5]["record_hash"])
    assert not ok and msg.startswith("chain")
