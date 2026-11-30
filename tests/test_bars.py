import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.bars import (
    BarSourceError,
    BybitBarSource,
    CsvBarSource,
    verify_manifest,
)

UTC = timezone.utc
NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def write_csv(path, rows):
    lines = ["bar_open_utc,open,high,low,close,volume,turnover"]
    for stamp, o, h, l, c in rows:
        lines.append(f"{stamp},{o},{h},{l},{c},1,1")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_csv_source_reads_bars_oldest_first(tmp_path):
    path = write_csv(tmp_path / "b.csv", [
        ("2026-12-01T10:00:00Z", 100, 101, 99, 100.5),
        ("2026-12-01T09:45:00Z", 99, 100, 98, 99.5),
    ])
    bars = CsvBarSource(path).bars()
    assert len(bars) == 2
    assert bars[0].open_utc < bars[1].open_utc


def test_csv_source_drops_an_unclosed_bar(tmp_path):
    # The 12:00 bar is still open at 12:00, so it must not be returned.
    path = write_csv(tmp_path / "b.csv", [
        ("2026-12-01T11:45:00Z", 100, 101, 99, 100.5),
        ("2026-12-01T12:00:00Z", 100, 101, 99, 100.5),
    ])
    bars = CsvBarSource(path, interval_minutes=15, now=lambda: NOW).bars()
    assert len(bars) == 1
    assert bars[0].open_utc.hour == 11
    assert bars[0].open_utc.minute == 45


def test_csv_source_keeps_a_bar_that_just_closed(tmp_path):
    # The 11:45 bar closes exactly at 12:00, so it is closed.
    path = write_csv(tmp_path / "b.csv", [
        ("2026-12-01T11:45:00Z", 100, 101, 99, 100.5),
    ])
    bars = CsvBarSource(path, interval_minutes=15, now=lambda: NOW).bars()
    assert len(bars) == 1


def test_csv_source_rejects_a_missing_file(tmp_path):
    with pytest.raises(BarSourceError, match="not found"):
        CsvBarSource(tmp_path / "nope.csv")


def test_csv_source_skips_malformed_rows(tmp_path):
    path = tmp_path / "b.csv"
    path.write_text(
        "bar_open_utc,open,high,low,close,volume,turnover\n"
        "2026-12-01T09:45:00Z,99,100,98,99.5,1,1\n"
        "not-a-date,1,2,3,4,1,1\n", encoding="utf-8")
    assert len(CsvBarSource(path).bars()) == 1


class FakeResponse:
    def __init__(self, payload):
        self._payload = json.dumps(payload).encode()

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def opener_for(payload):
    def opener(url, timeout=None):
        return FakeResponse(payload)
    return opener


def kline_payload(rows):
    return {"retCode": 0, "retMsg": "OK",
            "result": {"symbol": "BTCUSDT", "category": "linear",
                       "list": rows}}


def test_bybit_source_reverses_newest_first(tmp_path):
    # Bybit returns newest first; the source must return oldest first.
    rows = [["1764585600000", "100", "101", "99", "100.5", "1", "1"],
            ["1764584700000", "99", "100", "98", "99.5", "1", "1"]]
    source = BybitBarSource(now=lambda: NOW,
                            opener=opener_for(kline_payload(rows)))
    bars = source.bars()
    assert len(bars) == 2
    assert bars[0].open_utc < bars[1].open_utc


def test_bybit_source_drops_the_unclosed_bar():
    # A bar whose window has not closed must be dropped.
    now = datetime(2026, 12, 1, 12, 5, tzinfo=UTC)
    open_ms = int(datetime(2026, 12, 1, 12, 0, tzinfo=UTC).timestamp() * 1000)
    rows = [[str(open_ms), "100", "101", "99", "100.5", "1", "1"]]
    source = BybitBarSource(now=lambda: now,
                            opener=opener_for(kline_payload(rows)))
    assert source.bars() == []


def test_bybit_source_raises_on_a_bybit_error():
    payload = {"retCode": 10001, "retMsg": "params error", "result": {}}
    source = BybitBarSource(now=lambda: NOW, opener=opener_for(payload))
    with pytest.raises(BarSourceError, match="Bybit error"):
        source.bars()


def test_bybit_source_raises_on_no_bars():
    source = BybitBarSource(now=lambda: NOW,
                            opener=opener_for(kline_payload([])))
    with pytest.raises(BarSourceError, match="no bars"):
        source.bars()


def test_bybit_source_raises_on_a_network_failure():
    def boom(url, timeout=None):
        raise OSError("connection reset")
    source = BybitBarSource(now=lambda: NOW, opener=boom)
    with pytest.raises(BarSourceError, match="request failed"):
        source.bars()


def test_bybit_source_rejects_an_unsupported_interval():
    with pytest.raises(BarSourceError, match="unsupported interval"):
        BybitBarSource(interval="7")


def test_verify_manifest_accepts_a_matching_hash(tmp_path):
    import hashlib
    path = write_csv(tmp_path / "b.csv", [
        ("2026-12-01T09:45:00Z", 99, 100, 98, 99.5)])
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest = tmp_path / "m.json"
    manifest.write_text(json.dumps({"csv_sha256": digest}), encoding="utf-8")
    assert verify_manifest(path, manifest)["csv_sha256"] == digest


def test_verify_manifest_rejects_a_changed_file(tmp_path):
    path = write_csv(tmp_path / "b.csv", [
        ("2026-12-01T09:45:00Z", 99, 100, 98, 99.5)])
    manifest = tmp_path / "m.json"
    manifest.write_text(json.dumps({"csv_sha256": "0" * 64}), encoding="utf-8")
    with pytest.raises(BarSourceError, match="hash mismatch"):
        verify_manifest(path, manifest)


def test_verify_manifest_rejects_a_missing_manifest(tmp_path):
    path = write_csv(tmp_path / "b.csv", [
        ("2026-12-01T09:45:00Z", 99, 100, 98, 99.5)])
    with pytest.raises(BarSourceError, match="manifest not found"):
        verify_manifest(path, tmp_path / "nope.json")
