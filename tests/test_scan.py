"""Scan decision record tests."""
from datetime import datetime, timedelta, timezone

import pytest

from bybit_ai_exec.scan import (
    Block,
    Decision,
    DecisionRecord,
    ReasonCode,
    ScanError,
    ScanStore,
)

UTC = timezone.utc
NOW = datetime(2026, 11, 30, 13, 30, tzinfo=UTC)


def _rec(**over):
    base = dict(session_id="sess-1", symbol="BTCUSDT", category="linear",
                card="S1", decided_utc=NOW, decision=Decision.NO_SETUP,
                reason_code=ReasonCode.NO_SETUP, decided_by="scan-v1",
                spec_sha256="a" * 64)
    base.update(over)
    return DecisionRecord(**base)


def test_record_rejects_naive_datetime():
    with pytest.raises(ScanError):
        _rec(decided_utc=NOW.replace(tzinfo=None))


def test_record_rejects_unknown_category():
    with pytest.raises(ScanError):
        _rec(category="futures")


def test_ticket_requires_setup_found():
    with pytest.raises(ScanError):
        _rec(decision=Decision.TICKET, reason_code=ReasonCode.NO_SETUP)


def test_setup_found_requires_ticket():
    with pytest.raises(ScanError):
        _rec(decision=Decision.NO_SETUP, reason_code=ReasonCode.SETUP_FOUND)


def test_ticket_with_setup_found_is_valid():
    rec = _rec(decision=Decision.TICKET, reason_code=ReasonCode.SETUP_FOUND)
    assert rec.decision is Decision.TICKET


def test_tz_offset_is_recorded():
    # RTS 25 Art. 1: any offset from UTC is accounted for, never naive local.
    rec = _rec(decided_utc=datetime(2026, 11, 30, 20, 0,
                                    tzinfo=timezone(timedelta(hours=6, minutes=30))))
    assert rec.tz_offset_minutes == 390
    assert rec.decided_utc.hour == 13


def test_store_records_a_cycle(tmp_path):
    store = ScanStore(tmp_path / "t.db")
    records = [
        _rec(symbol="BTCUSDT"),
        _rec(symbol="ETHUSDT", reason_code=ReasonCode.OUTSIDE_WINDOW),
    ]
    assert store.record_cycle(records) == 2
    rows = store.decisions("sess-1")
    assert len(rows) == 2
    assert {r["symbol"] for r in rows} == {"BTCUSDT", "ETHUSDT"}


def test_cycle_rejects_mixed_sessions(tmp_path):
    store = ScanStore(tmp_path / "t.db")
    with pytest.raises(ScanError):
        store.record_cycle([_rec(), _rec(session_id="sess-2")])


def test_cycle_rejects_empty(tmp_path):
    store = ScanStore(tmp_path / "t.db")
    with pytest.raises(ScanError):
        store.record_cycle([])


def test_counts_include_rejected_candidates(tmp_path):
    # DSR needs the number of trials attempted, so NO_SETUP is counted.
    store = ScanStore(tmp_path / "t.db")
    store.record_cycle([
        _rec(symbol="BTCUSDT", decision=Decision.TICKET,
             reason_code=ReasonCode.SETUP_FOUND),
        _rec(symbol="ETHUSDT"),
        _rec(symbol="XRPUSDT", reason_code=ReasonCode.SPREAD_TOO_WIDE),
    ])
    counts = store.counts("sess-1")
    assert counts["total"] == 3
    assert counts["by_decision"]["NO_SETUP"] == 2
    assert counts["by_decision"]["TICKET"] == 1
    assert counts["by_reason"]["SPREAD_TOO_WIDE"] == 1


def test_block_requires_symbol_when_symbol_scoped():
    with pytest.raises(ScanError):
        Block("sess-1", "symbol", ReasonCode.CHOP, "chop", NOW)


def test_block_rejects_until_before_locked():
    with pytest.raises(ScanError):
        Block("sess-1", "global", ReasonCode.CHOP, "chop", NOW,
              until_utc=NOW - timedelta(minutes=1))


def test_block_is_active_until_expiry():
    block = Block("sess-1", "global", ReasonCode.CHOP, "chop", NOW,
                  until_utc=NOW + timedelta(hours=1))
    assert block.is_active(NOW) is True
    assert block.is_active(NOW + timedelta(minutes=59)) is True
    assert block.is_active(NOW + timedelta(hours=1)) is False


def test_block_without_expiry_never_expires():
    block = Block("sess-1", "global", ReasonCode.KILL_SWITCH, "halt", NOW)
    assert block.is_active(NOW + timedelta(days=365)) is True


def test_store_returns_only_active_blocks(tmp_path):
    store = ScanStore(tmp_path / "t.db")
    store.add_block(Block("sess-1", "global", ReasonCode.CHOP, "chop", NOW,
                          until_utc=NOW + timedelta(hours=1)))
    store.add_block(Block("sess-1", "symbol", ReasonCode.SPREAD_TOO_WIDE,
                          "wide", NOW, symbol="BTCUSDT",
                          until_utc=NOW + timedelta(hours=1)))
    assert len(store.active_blocks(NOW)) == 2
    assert len(store.active_blocks(NOW + timedelta(hours=2))) == 0


def test_store_filters_symbol_blocks(tmp_path):
    store = ScanStore(tmp_path / "t.db")
    store.add_block(Block("sess-1", "symbol", ReasonCode.SPREAD_TOO_WIDE,
                          "wide", NOW, symbol="BTCUSDT"))
    assert len(store.active_blocks(NOW, symbol="BTCUSDT")) == 1
    assert len(store.active_blocks(NOW, symbol="ETHUSDT")) == 0
    # A global block applies to every symbol.
    store.add_block(Block("sess-1", "global", ReasonCode.CHOP, "chop", NOW))
    assert len(store.active_blocks(NOW, symbol="ETHUSDT")) == 1
