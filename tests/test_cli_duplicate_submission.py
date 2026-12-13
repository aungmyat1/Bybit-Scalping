"""Exercise both CLI routes with a real temporary journal and fake exchange.

The same reviewed OrderPlan is retried; building a new plan with a new timestamp
is deliberately not treated as the same order. No credentials or network used.
"""
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from bybit_ai_exec import cli, plumbing, preflight, submit, ticket
from bybit_ai_exec.environment import Environment
from bybit_ai_exec.journal import Journal
from bybit_ai_exec.limits import Limits
from bybit_ai_exec.workflow import OrderPlan


class FakeExchange:
    def __init__(self):
        self.posts = []

    def sync_clock(self):
        pass

    def verify_margin_mode(self, symbol, category="linear"):
        return True

    def detect_position_mode(self, category, symbol):
        return 0

    def call(self, method, path, params=None, **kwargs):
        assert (method, path) == ("POST", "/v5/order/create")
        self.posts.append(dict(params))
        return {"retCode": 0, "result": {"orderId": "fake-order"}}


@pytest.mark.parametrize("route", ["ticket", "confirm"])
@pytest.mark.parametrize("closed", [False, True], ids=["open", "closed"])
def test_cli_refuses_repeated_plan_before_order_post(
        route, closed, tmp_path, monkeypatch, capsys):
    environment = Environment(
        name="demo", base_url="https://api-demo.bybit.com", auth_kind="hmac",
        expected_uid="...6168", api_key_tail="fake")
    limits = Limits.from_env({
        "BYBIT_EXPECTED_DEMO_UID": "...6168", "ALLOWED_SYMBOLS": "BTCUSDT",
        "MAX_DAILY_LOSS_USDT": "30", "MAX_ORDER_USDT": "1000",
        "MAX_ORDER_QTY_BTC": "0.01", "DRY_RUN": "false"})
    plan = OrderPlan(
        symbol="BTCUSDT", category="linear", side="Buy", qty="0.003",
        price="108927", stop="107601", target="111579", equity="984.39",
        created_utc=datetime(2026, 12, 1, 7, tzinfo=timezone.utc))
    exchange = FakeExchange()
    database = tmp_path / "trades.db"
    journal = Journal(database)
    # Minimal recorded ticket consumed by the real confirm command's query.
    with sqlite3.connect(database) as db:
        db.executescript("""
            CREATE TABLE decisions (symbol, category, spec_sha256, session_id,
                                    decision);
            CREATE TABLE alerts (id INTEGER PRIMARY KEY, session_id, symbol,
                                 side, entry, stop, target, alerted_utc);
            INSERT INTO decisions VALUES
                ('BTCUSDT','linear','test-spec','test-session','TICKET');
            INSERT INTO alerts VALUES
                (1,'test-session','BTCUSDT','Buy','108927','107601','111579',
                 '2026-12-01T07:00:00+00:00');
        """)

    # Isolate account/network reads, while retaining the actual shared checks,
    # review, submission workflow and journal persistence on both attempts.
    monkeypatch.setattr(cli, "BybitTransport", lambda: exchange)
    monkeypatch.setattr(cli, "_print_banner", lambda: environment)
    monkeypatch.setattr(cli, "resolve_environment", lambda: environment)
    monkeypatch.setattr("bybit_ai_exec.environment.resolve_environment",
                        lambda: environment)
    monkeypatch.setattr(Limits, "from_env", classmethod(lambda cls: limits))
    monkeypatch.setattr(cli, "_read_account",
                        lambda client: ("...6168", Decimal("984.39")))
    monkeypatch.setattr(cli, "_read_qty_step", lambda *args: Decimal("0.001"))
    monkeypatch.setattr(cli, "make_position_reader", lambda client: lambda: 0)
    monkeypatch.setattr(preflight, "read_pass", lambda **kwargs: {})
    monkeypatch.setattr(submit, "make_validator", lambda *a, **k: lambda p: True)
    monkeypatch.setattr(submit, "make_kill_switch_check", lambda: lambda p: True)
    monkeypatch.setattr(ticket, "build_plan", lambda *args, **kwargs: plan)
    monkeypatch.setattr(plumbing, "to_plan", lambda card: plan)
    # T-T1b: a configured maximum age and a clock 30 s after the plan, so the
    # expiry gate passes and the duplicate guard is what refuses the retry.
    monkeypatch.setenv("TICKET_MAX_AGE_SECONDS", "300")
    monkeypatch.setattr(cli, "_utcnow", lambda: datetime(
        2026, 12, 1, 7, 0, 30, tzinfo=timezone.utc))

    args = SimpleNamespace(
        db=str(database), card="plumbing", symbol=plan.symbol, side=plan.side,
        entry=plan.price, stop=plan.stop, target=plan.target, equity=plan.equity,
        risk_frac="0.005", confirm="CONFIRM", submit=True)
    command = cli._cmd_ticket if route == "ticket" else cli._cmd_confirm

    assert command(args) == 0
    assert len(exchange.posts) == 1
    assert exchange.posts[0]["orderLinkId"] == plan.order_link_id
    row = journal.get_by_order_link_id(plan.order_link_id)
    assert row is not None
    if closed:
        with sqlite3.connect(database) as db:
            db.execute("UPDATE trades SET closed_utc=? WHERE order_link_id=?",
                       ("2026-12-01T08:00:00+00:00", plan.order_link_id))

    capsys.readouterr()
    exchange.posts.clear()
    assert command(args) == 2
    assert exchange.posts == []
    assert "duplicate submission refused" in capsys.readouterr().err
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 1
