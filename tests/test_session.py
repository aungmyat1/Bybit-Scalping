"""Session and watch-list tests."""
from datetime import datetime, timedelta, timezone

import pytest

from bybit_ai_exec.session import (
    Session,
    SessionError,
    SessionStore,
    WatchItem,
    make_session_id,
    window_utc,
)

UTC = timezone.utc
DAY = datetime(2026, 11, 30, tzinfo=UTC)


def _item(**over):
    start, end = window_utc(DAY, 8, 11)
    base = dict(symbol="BTCUSDT", category="linear", card="S1",
                window_start_utc=start, window_end_utc=end, timeframe="M5")
    base.update(over)
    return WatchItem(**base)


def _session(**over):
    base = dict(session_id="sess-1", started_utc=DAY, venue="bybit",
                account_alias="ai-sub", watch_items=(_item(),))
    base.update(over)
    return Session(**base)


def test_watch_item_rejects_naive_datetime():
    start, end = window_utc(DAY, 8, 11)
    with pytest.raises(SessionError):
        WatchItem("BTCUSDT", "linear", "S1", start.replace(tzinfo=None), end, "M5")


def test_watch_item_rejects_inverted_window():
    start, end = window_utc(DAY, 8, 11)
    with pytest.raises(SessionError):
        WatchItem("BTCUSDT", "linear", "S1", end, start, "M5")


def test_watch_item_rejects_unknown_category():
    with pytest.raises(SessionError):
        _item(category="futures")


def test_watch_item_is_open_half_open():
    item = _item()
    assert item.is_open(datetime(2026, 11, 30, 8, 0, tzinfo=UTC)) is True
    assert item.is_open(datetime(2026, 11, 30, 10, 59, tzinfo=UTC)) is True
    assert item.is_open(datetime(2026, 11, 30, 11, 0, tzinfo=UTC)) is False
    assert item.is_open(datetime(2026, 11, 30, 7, 59, tzinfo=UTC)) is False


def test_window_utc_builds_the_expected_bounds():
    start, end = window_utc(DAY, 13, 17)
    assert start == datetime(2026, 11, 30, 13, tzinfo=UTC)
    assert end == datetime(2026, 11, 30, 17, tzinfo=UTC)


def test_window_utc_rejects_inverted_hours():
    with pytest.raises(SessionError):
        window_utc(DAY, 17, 13)


def test_session_id_is_deterministic_and_sortable():
    a = make_session_id(DAY, "bybit", "ai-sub")
    b = make_session_id(DAY, "bybit", "ai-sub")
    later = make_session_id(DAY + timedelta(hours=1), "bybit", "ai-sub")
    assert a == b
    assert a < later
    assert a.startswith("sess-20261130T000000Z-")


def test_session_rejects_end_before_start():
    with pytest.raises(SessionError):
        _session(ended_utc=DAY - timedelta(minutes=1))


def test_session_fault_free_requires_closed_and_zero_faults():
    assert _session().is_fault_free is False
    assert _session(ended_utc=DAY + timedelta(hours=1)).is_fault_free is True
    assert _session(ended_utc=DAY + timedelta(hours=1),
                    fault_count=1).is_fault_free is False


def test_store_round_trips_a_session_and_its_watch_items(tmp_path):
    store = SessionStore(tmp_path / "t.db")
    session = _session()
    store.open_session(session)
    row = store.get_session("sess-1")
    assert row["venue"] == "bybit"
    assert row["ended_utc"] is None
    items = store.watch_items("sess-1")
    assert len(items) == 1
    assert items[0]["symbol"] == "BTCUSDT"
    assert items[0]["card"] == "S1"


def test_store_rejects_duplicate_session_id(tmp_path):
    store = SessionStore(tmp_path / "t.db")
    store.open_session(_session())
    with pytest.raises(Exception):
        store.open_session(_session())


def test_store_rejects_closing_twice(tmp_path):
    store = SessionStore(tmp_path / "t.db")
    store.open_session(_session())
    store.close_session("sess-1", DAY + timedelta(hours=1))
    with pytest.raises(SessionError):
        store.close_session("sess-1", DAY + timedelta(hours=2))


def test_store_rejects_closing_unknown_session(tmp_path):
    store = SessionStore(tmp_path / "t.db")
    with pytest.raises(SessionError):
        store.close_session("nope", DAY)


def test_fault_free_streak_counts_consecutive_clean_sessions(tmp_path):
    store = SessionStore(tmp_path / "t.db")
    for i in range(3):
        sid = f"sess-{i}"
        start = DAY + timedelta(days=i)
        store.open_session(_session(session_id=sid, started_utc=start))
        store.close_session(sid, start + timedelta(hours=1), fault_count=0)
    assert store.fault_free_streak(decisions=lambda sid: 1) == 3


def test_fault_resets_the_streak(tmp_path):
    store = SessionStore(tmp_path / "t.db")
    for i, faults in enumerate([0, 0, 1, 0]):
        sid = f"sess-{i}"
        start = DAY + timedelta(days=i)
        store.open_session(_session(session_id=sid, started_utc=start))
        store.close_session(sid, start + timedelta(hours=1), fault_count=faults)
    # Newest is clean, then a faulted session stops the count.
    assert store.fault_free_streak(decisions=lambda sid: 1) == 1


def test_open_session_does_not_break_the_streak(tmp_path):
    store = SessionStore(tmp_path / "t.db")
    store.open_session(_session(session_id="sess-0", started_utc=DAY))
    store.close_session("sess-0", DAY + timedelta(hours=1), fault_count=0)
    store.open_session(_session(session_id="sess-1",
                                started_utc=DAY + timedelta(days=1)))
    assert store.fault_free_streak(decisions=lambda sid: 1) == 1


def test_fault_free_streak_ignores_sessions_with_no_decisions(tmp_path):
    # The audit found ten open/close calls with the default fault_count=0 would
    # produce a ten-session streak without anything being scanned.
    store = SessionStore(tmp_path / "t.db")
    for i in range(3):
        start = DAY + timedelta(hours=i)
        sid = make_session_id(start, "bybit", "demo")
        store.open_session(Session(sid, start, "bybit", "demo"))
        store.close_session(sid, start + timedelta(minutes=30))
    assert store.fault_free_streak() == 0
    # With coverage required and no decisions recorded, nothing qualifies.
    assert store.fault_free_streak(decisions=lambda sid: 0) == 0


def test_default_streak_uses_decisions_from_the_same_database(tmp_path):
    from bybit_ai_exec.scan import Decision, DecisionRecord, ReasonCode, ScanStore

    path = tmp_path / "t.db"
    store = SessionStore(path)
    scans = ScanStore(path)
    sid = make_session_id(DAY, "bybit", "demo")
    store.open_session(Session(sid, DAY, "bybit", "demo"))
    scans.record(DecisionRecord(
        session_id=sid, symbol="BTCUSDT", category="linear", card="ORF",
        decided_utc=DAY, decision=Decision.NO_SETUP,
        reason_code=ReasonCode.NO_SETUP, decided_by="runner"))
    store.close_session(sid, DAY + timedelta(minutes=30))
    assert store.fault_free_streak() == 1


def test_fault_free_streak_counts_covered_sessions(tmp_path):
    store = SessionStore(tmp_path / "t.db")
    for i in range(3):
        start = DAY + timedelta(hours=i)
        sid = make_session_id(start, "bybit", "demo")
        store.open_session(Session(sid, start, "bybit", "demo"))
        store.close_session(sid, start + timedelta(minutes=30))
    assert store.fault_free_streak(decisions=lambda sid: 5) == 3


def test_coverage_reports_an_empty_session_as_uncovered(tmp_path):
    store = SessionStore(tmp_path / "t.db")
    sid = make_session_id(DAY, "bybit", "demo")
    store.open_session(Session(sid, DAY, "bybit", "demo"))
    store.close_session(sid, DAY + timedelta(minutes=30))
    report = store.coverage(sid, decisions=lambda s: 0)
    assert report["watch_items"] == 0
    assert not report["covered"]
