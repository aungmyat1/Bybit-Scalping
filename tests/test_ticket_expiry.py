"""T-T1b (G1, D17): a stale reviewed plan is refused before any order call.

D17: maximum age 5 minutes, or the next UTC H4 open, whichever is sooner.
The maximum age is TICKET_MAX_AGE_SECONDS with no default. The clock is
injected (`cli._utcnow`, `submit(now=...)`); no network or credentials.
"""
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from bybit_ai_exec import cli, plumbing, preflight, submit, ticket
from bybit_ai_exec.environment import Environment
from bybit_ai_exec.journal import Journal
from bybit_ai_exec.limits import (
    Limits, LimitsError, parse_ticket_max_age, ticket_max_age_from_env)
from bybit_ai_exec.ticket import (
    TicketExpiredError, check_ticket_fresh, next_h4_open)
from bybit_ai_exec.workflow import OrderPlan

UTC = timezone.utc
MAX_AGE = 300


def at(h, m, s=0):
    return datetime(2026, 12, 1, h, m, s, tzinfo=UTC)


def make_plan(created):
    return OrderPlan(
        symbol="BTCUSDT", category="linear", side="Buy", qty="0.003",
        price="108927", stop="107601", target="111579", equity="984.39",
        created_utc=created)


# -- the parameter (no default, fail closed) -------------------------------

@pytest.mark.parametrize("raw", [None, "", "  ", "0", "-5", "abc", "5m",
                                 "300.5", "1e3"])
def test_missing_or_invalid_max_age_raises(raw):
    with pytest.raises(LimitsError, match="TICKET_MAX_AGE_SECONDS"):
        parse_ticket_max_age(raw)


def test_max_age_read_from_env_and_absent_means_refuse():
    assert ticket_max_age_from_env({"TICKET_MAX_AGE_SECONDS": "300"}) == 300
    with pytest.raises(LimitsError, match="not set"):
        ticket_max_age_from_env({})


# -- the pure gate ----------------------------------------------------------

def test_next_h4_open():
    assert next_h4_open(at(3, 58)) == at(4, 0)
    assert next_h4_open(at(4, 0)) == at(8, 0)
    assert next_h4_open(at(23, 59)) == datetime(2026, 12, 2, 0, 0, tzinfo=UTC)


def test_just_under_max_age_passes():
    plan = make_plan(at(1, 0))
    assert check_ticket_fresh(plan, now=at(1, 4, 59), max_age_seconds=MAX_AGE)
    assert check_ticket_fresh(plan, now=at(1, 5, 0), max_age_seconds=MAX_AGE)


def test_just_over_max_age_refused():
    plan = make_plan(at(1, 0))
    with pytest.raises(TicketExpiredError, match="max age"):
        check_ticket_fresh(plan, now=at(1, 5, 1), max_age_seconds=MAX_AGE)


def test_h4_boundary_refuses_even_under_max_age():
    plan = make_plan(at(3, 58))
    assert check_ticket_fresh(plan, now=at(3, 59, 59), max_age_seconds=MAX_AGE)
    with pytest.raises(TicketExpiredError, match="H4 open"):
        check_ticket_fresh(plan, now=at(4, 0, 1), max_age_seconds=MAX_AGE)


@pytest.mark.parametrize("value", [None, 0, -1, "300", True])
def test_gate_refuses_without_a_valid_max_age(value):
    with pytest.raises(TicketExpiredError):
        check_ticket_fresh(make_plan(at(1, 0)), now=at(1, 0, 1),
                           max_age_seconds=value)


def test_plan_from_the_future_refused():
    with pytest.raises(TicketExpiredError, match="after now"):
        check_ticket_fresh(make_plan(at(1, 1)), now=at(1, 0),
                           max_age_seconds=MAX_AGE)


# -- both CLI routes, behavioural ------------------------------------------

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


@pytest.fixture
def wire(tmp_path, monkeypatch):
    environment = Environment(
        name="demo", base_url="https://api-demo.bybit.com", auth_kind="hmac",
        expected_uid="...6168", api_key_tail="fake")
    limits = Limits.from_env({
        "BYBIT_EXPECTED_DEMO_UID": "...6168", "ALLOWED_SYMBOLS": "BTCUSDT",
        "MAX_DAILY_LOSS_USDT": "30", "MAX_ORDER_USDT": "1000",
        "MAX_ORDER_QTY_BTC": "0.01", "DRY_RUN": "false"})
    exchange = FakeExchange()
    database = tmp_path / "trades.db"
    Journal(database)

    def setup(route, *, created, now, max_age="300", alerted_utc=None,
              stub_plan=True):
        plan = make_plan(created)
        with sqlite3.connect(database) as db:
            db.executescript("""
                CREATE TABLE decisions (symbol, category, spec_sha256,
                                        session_id, decision);
                CREATE TABLE alerts (id INTEGER PRIMARY KEY, session_id,
                                     symbol, side, entry, stop, target,
                                     alerted_utc);
                INSERT INTO decisions VALUES
                    ('BTCUSDT','linear','test-spec','test-session','TICKET');
            """)
            db.execute("INSERT INTO alerts VALUES (1,'test-session','BTCUSDT',"
                       "'Buy','108927','107601','111579',?)",
                       (alerted_utc if isinstance(alerted_utc, str) else
                        (alerted_utc or created).isoformat(),))
        monkeypatch.setattr(cli, "BybitTransport", lambda: exchange)
        monkeypatch.setattr(cli, "_print_banner", lambda: environment)
        monkeypatch.setattr(cli, "resolve_environment", lambda: environment)
        monkeypatch.setattr("bybit_ai_exec.environment.resolve_environment",
                            lambda: environment)
        monkeypatch.setattr(Limits, "from_env", classmethod(lambda cls: limits))
        monkeypatch.setattr(cli, "_read_account",
                            lambda client: ("...6168", Decimal("984.39")))
        monkeypatch.setattr(cli, "_read_qty_step", lambda *a: Decimal("0.001"))
        monkeypatch.setattr(cli, "make_position_reader",
                            lambda client: lambda: 0)
        monkeypatch.setattr(preflight, "read_pass", lambda **kwargs: {})
        monkeypatch.setattr(submit, "make_validator",
                            lambda *a, **k: lambda p: True)
        monkeypatch.setattr(submit, "make_kill_switch_check",
                            lambda: lambda p: True)
        if stub_plan:
            monkeypatch.setattr(ticket, "build_plan", lambda *a, **k: plan)
        monkeypatch.setattr(plumbing, "to_plan", lambda card: plan)
        if max_age is None:
            monkeypatch.delenv("TICKET_MAX_AGE_SECONDS", raising=False)
        else:
            monkeypatch.setenv("TICKET_MAX_AGE_SECONDS", max_age)
        monkeypatch.setattr(cli, "_utcnow", lambda: now)
        args = SimpleNamespace(
            db=str(database), card="plumbing", symbol=plan.symbol,
            side=plan.side, entry=plan.price, stop=plan.stop,
            target=plan.target, equity=plan.equity, risk_frac="0.005",
            confirm="CONFIRM", submit=True)
        command = cli._cmd_ticket if route == "ticket" else cli._cmd_confirm
        return command, args

    return SimpleNamespace(setup=setup, exchange=exchange, database=database)


ROUTES = ["ticket", "confirm"]


@pytest.mark.parametrize("route", ROUTES)
def test_fresh_plan_submits_once(route, wire):
    command, args = wire.setup(route, created=at(1, 0), now=at(1, 4, 59))
    assert command(args) == 0
    assert len(wire.exchange.posts) == 1


@pytest.mark.parametrize("route", ROUTES)
def test_plan_over_max_age_refused_with_zero_orders(route, wire, capsys):
    command, args = wire.setup(route, created=at(1, 0), now=at(1, 5, 1))
    assert command(args) == 2
    assert wire.exchange.posts == []
    assert "ticket expired (max age)" in capsys.readouterr().err


@pytest.mark.parametrize("route", ROUTES)
def test_plan_past_h4_open_refused_with_zero_orders(route, wire, capsys):
    command, args = wire.setup(route, created=at(3, 58), now=at(4, 0, 1))
    assert command(args) == 2
    assert wire.exchange.posts == []
    assert "ticket expired (H4 open)" in capsys.readouterr().err


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("max_age", [None, "", "abc", "0"])
def test_missing_or_invalid_parameter_refuses(route, max_age, wire, capsys):
    command, args = wire.setup(route, created=at(1, 0), now=at(1, 0, 30),
                               max_age=max_age)
    assert command(args) == 2
    assert wire.exchange.posts == []
    assert "TICKET_MAX_AGE_SECONDS" in capsys.readouterr().err


def test_confirm_route_ages_from_the_runner_timestamp(wire, capsys):
    """The real build_plan runs; its created_utc is the recorded alerted_utc,
    so re-running confirm later cannot refresh a stale ticket."""
    command, args = wire.setup("confirm", created=at(3, 58), now=at(4, 0, 1),
                               alerted_utc=at(3, 58), stub_plan=False)
    assert command(args) == 2
    assert wire.exchange.posts == []
    assert "ticket expired (H4 open)" in capsys.readouterr().err


@pytest.mark.parametrize("alerted", ["", "   "])
def test_confirm_route_without_alerted_utc_refuses(alerted, wire, capsys):
    """F1: no recorded age origin refuses; build time is not a fallback."""
    command, args = wire.setup("confirm", created=at(1, 0), now=at(1, 0, 30),
                               alerted_utc=alerted, stub_plan=False)
    assert command(args) == 2
    assert wire.exchange.posts == []
    assert "no alerted_utc" in capsys.readouterr().err


def test_non_ascii_digit_max_age_refuses_cleanly(wire, capsys):
    with pytest.raises(LimitsError, match="TICKET_MAX_AGE_SECONDS"):
        parse_ticket_max_age("²")
    command, args = wire.setup("ticket", created=at(1, 0), now=at(1, 0, 30),
                               max_age="²")
    assert command(args) == 2
    assert wire.exchange.posts == []
    assert "TICKET_MAX_AGE_SECONDS" in capsys.readouterr().err


def test_submit_without_max_age_refuses_before_order_calls(tmp_path):
    """submit() itself fails closed when no maximum age is passed."""
    from test_submit import path_inputs, plan_and_review, CREATED

    plan, shown = plan_and_review(dry_run=False)
    client = FakeExchange()
    with pytest.raises(submit.SubmitError, match="TICKET_MAX_AGE_SECONDS"):
        submit.submit(
            plan=plan, review_result=shown, confirmation="CONFIRM",
            client=client, journal=Journal(tmp_path / "expiry.db"),
            session_check=lambda p: True,
            bias_check=lambda p: True, setup_check=lambda p: True,
            risk_check=lambda p: True, final_risk_checks=(),
            validator=lambda p: True, dry_run=False,
            **path_inputs(ticket_max_age_seconds=None,
                          now=CREATED + timedelta(seconds=30)))
    assert client.posts == []
