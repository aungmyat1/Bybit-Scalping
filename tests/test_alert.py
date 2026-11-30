"""Alert surface tests."""
import io
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.alert import (
    Alert,
    AlertError,
    AlertLog,
    ConsoleSink,
    TelegramSink,
    deliver,
    make_alert,
)

UTC = timezone.utc
NOW = datetime(2026, 11, 30, 13, 30, tzinfo=UTC)


def _alert(**over):
    base = dict(session_id="sess-1", symbol="BTCUSDT", category="linear",
                card="ORF", side="Buy", entry=Decimal("105"),
                stop=Decimal("99"), target=Decimal("117"),
                alerted_utc=NOW, expires_utc=NOW + timedelta(minutes=30))
    base.update(over)
    return Alert(**base)


def test_alert_rejects_naive_datetime():
    with pytest.raises(AlertError):
        _alert(alerted_utc=NOW.replace(tzinfo=None))


def test_alert_rejects_bad_side():
    with pytest.raises(AlertError):
        _alert(side="Long")


def test_buy_requires_stop_below_entry_below_target():
    with pytest.raises(AlertError):
        _alert(side="Buy", stop=Decimal("110"), target=Decimal("117"))


def test_sell_requires_target_below_entry_below_stop():
    with pytest.raises(AlertError):
        _alert(side="Sell", entry=Decimal("105"), stop=Decimal("99"),
               target=Decimal("117"))
    ok = _alert(side="Sell", entry=Decimal("105"), stop=Decimal("111"),
                target=Decimal("93"))
    assert ok.side == "Sell"


def test_alert_rejects_expiry_before_alert():
    with pytest.raises(AlertError):
        _alert(expires_utc=NOW - timedelta(minutes=1))


def test_alert_computes_rr():
    assert _alert().rr == Decimal("2")


def test_alert_expires():
    alert = _alert()
    assert alert.is_live(NOW) is True
    assert alert.is_live(NOW + timedelta(minutes=29)) is True
    assert alert.is_live(NOW + timedelta(minutes=30)) is False


def test_make_alert_sets_expiry_from_ttl():
    alert = make_alert("sess-1", "BTCUSDT", "linear", "ORF", "Buy",
                       Decimal("105"), Decimal("99"), Decimal("117"), NOW,
                       ttl_minutes=15)
    assert alert.expires_utc == NOW + timedelta(minutes=15)


def test_make_alert_rejects_non_positive_ttl():
    with pytest.raises(AlertError):
        make_alert("s", "B", "linear", "C", "Buy", 1, 0.5, 2, NOW, ttl_minutes=0)


def test_render_contains_no_order_instruction():
    text = _alert().render()
    assert "not an order" in text
    assert "Owner confirmation is required" in text
    for word in ("POST", "orderLinkId", "submit"):
        assert word not in text


def test_console_sink_writes_the_alert():
    stream = io.StringIO()
    assert ConsoleSink(stream).send(_alert()) is True
    assert "BTCUSDT" in stream.getvalue()


def test_telegram_sink_is_unconfigured_without_env(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    sink = TelegramSink()
    assert sink.configured is False
    assert sink.send(_alert()) is False


def test_telegram_sink_swallows_network_errors():
    def boom(*args, **kwargs):
        raise OSError("network down")

    sink = TelegramSink(token="t", chat_id="c", opener=boom)
    assert sink.send(_alert()) is False


def test_log_records_before_delivery(tmp_path):
    log = AlertLog(tmp_path / "t.db")
    stream = io.StringIO()
    assert deliver(_alert(), [ConsoleSink(stream)], log=log) is True
    rows = log.alerts("sess-1")
    assert len(rows) == 1
    assert rows[0]["delivered"] == 1


def test_undelivered_alert_is_still_recorded(tmp_path):
    log = AlertLog(tmp_path / "t.db")
    assert deliver(_alert(), [], log=log) is False
    rows = log.alerts("sess-1")
    assert len(rows) == 1
    assert rows[0]["delivered"] == 0


def test_a_failing_sink_does_not_stop_the_others(tmp_path):
    class Boom:
        def send(self, alert):
            raise RuntimeError("sink exploded")

    stream = io.StringIO()
    log = AlertLog(tmp_path / "t.db")
    assert deliver(_alert(), [Boom(), ConsoleSink(stream)], log=log) is True
    assert "BTCUSDT" in stream.getvalue()
