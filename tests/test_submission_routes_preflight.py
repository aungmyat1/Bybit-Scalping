"""T-F2: every route that can reach submit.submit must require a preflight pass.

Source inspection: each cli handler that calls submit.submit must call
preflight.read_pass before that call.
"""
import ast
import inspect

import pytest

from bybit_ai_exec import cli

SUBMIT_ROUTES = ("_cmd_confirm", "_cmd_ticket")


def _calls(fn):
    tree = ast.parse(inspect.getsource(fn).lstrip())
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            out.append((node.lineno, node.func.id))
    return out


def test_route_enumeration_is_complete():
    found = sorted(n for n, f in vars(cli).items()
                   if n.startswith("_cmd_") and callable(f)
                   and any(c == "submit_order" for _, c in _calls(f)))
    assert tuple(found) == SUBMIT_ROUTES


@pytest.mark.parametrize("name", SUBMIT_ROUTES)
def test_route_reads_pass_before_submit(name):
    calls = _calls(getattr(cli, name))
    reads = [ln for ln, c in calls if c == "read_pass"]
    submits = [ln for ln, c in calls if c == "submit_order"]
    assert submits, f"{name} does not submit"
    assert reads, f"{name} reaches submit.submit without read_pass"
    assert min(reads) < min(submits)


# --- behaviour: fake transport, no network, submit.submit replaced ---------

import argparse
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

UID = "12345678"


class FakeTransport:
    calls = []

    def __init__(self, *a, **k):
        pass

    def sync_clock(self):
        return 0

    def call(self, *a, **k):
        FakeTransport.calls.append(a)
        raise AssertionError("no exchange call expected")

    def __getattr__(self, name):
        def rec(*a, **k):
            FakeTransport.calls.append((name, a))
            raise AssertionError(f"no {name} expected")
        return rec


@pytest.fixture
def wired(tmp_path, monkeypatch):
    from bybit_ai_exec import orderpath, submit

    FakeTransport.calls = []
    reached = []
    monkeypatch.setattr(cli, "BybitTransport", FakeTransport)
    monkeypatch.setattr(cli, "_read_account", lambda c: (UID, Decimal("1000")))
    monkeypatch.setattr(cli, "_read_qty_step", lambda *a: Decimal("0.001"))
    monkeypatch.setattr(cli, "make_position_reader", lambda c: (lambda: 0))
    monkeypatch.setattr(cli, "_print_banner", lambda: True)

    class Ok:
        allowed = True
        detail = "ok"

    monkeypatch.setattr(orderpath, "order_path_checks", lambda **k: Ok())

    def fake_submit(**k):
        reached.append(k)
        raise submit.SubmitError("next gate reached (test stub)")

    monkeypatch.setattr(submit, "submit", fake_submit)
    for k, v in {"BYBIT_API_KEY": "demo-key-0001",
                 "BYBIT_API_SECRET": "s" * 16,
                 "BYBIT_EXPECTED_DEMO_UID": UID,
                 "TICKET_MAX_AGE_SECONDS": "300",
                 "ALLOWED_SYMBOLS": "BTCUSDT", "MAX_DAILY_LOSS_USDT": "10",
                 "MAX_ORDER_USDT": "1000", "MAX_ORDER_QTY_BTC": "0.1",
                 "DRY_RUN": "true",
                 "BYBIT_PREFLIGHT_PASS_PATH": str(tmp_path / "pass")}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("BYBIT_ENV", raising=False)
    monkeypatch.chdir(tmp_path)
    return tmp_path, reached


def _write_pass(path, *, uid=UID, expires_in=600):
    from bybit_ai_exec.limits import Limits
    from bybit_ai_exec.preflight import risk_limits_sha256

    now = datetime.now(timezone.utc)
    path.write_text(json.dumps({
        "written_utc": now.isoformat(),
        "expires_utc": (now + timedelta(seconds=expires_in)).isoformat(),
        "limits_sha256": risk_limits_sha256(Limits.from_env()),
        "uid_tail": str(uid)[-4:], "checks": 1}), encoding="utf-8")


def _run(route, tmp):
    db = tmp / "s.db"
    if route == "confirm":
        import sqlite3
        with sqlite3.connect(db) as c:
            c.execute("CREATE TABLE decisions(symbol, category, spec_sha256, "
                      "session_id, decision)")
            c.execute("CREATE TABLE alerts(id INTEGER PRIMARY KEY, session_id,"
                      " symbol, side, entry, stop, target, alerted_utc)")
            c.execute("INSERT INTO decisions VALUES('BTCUSDT','linear',?,'s1',"
                      "'TICKET')", ("ab" * 32,))
            c.execute("INSERT INTO alerts(session_id,symbol,side,entry,stop,"
                      "target,alerted_utc) VALUES('s1','BTCUSDT','Buy','60000',"
                      "'59700','60600','2026-12-01T07:00:00+00:00')")
        args = argparse.Namespace(db=str(db), equity="1000",
                                  risk_frac="0.005", confirm="CONFIRM",
                                  submit=True)
        return cli._cmd_confirm(args)
    args = argparse.Namespace(card="plumbing", symbol="BTCUSDT", side="Buy",
                              entry="60000", stop="59100", target="61800",
                              risk_frac="0.005", db=str(db),
                              confirm="CONFIRM", submit=True)
    return cli._cmd_ticket(args)


@pytest.mark.parametrize("route", ["confirm", "ticket"])
@pytest.mark.parametrize("case", ["missing", "expired", "other_uid"])
def test_submit_refused_without_a_current_pass(wired, capsys, route, case):
    tmp, reached = wired
    if case == "expired":
        _write_pass(tmp / "pass", expires_in=-1)
    elif case == "other_uid":
        _write_pass(tmp / "pass", uid="99990000")
    rc = _run(route, tmp)
    err = capsys.readouterr().err
    assert rc == 2, err
    assert "preflight pass" in err
    assert reached == []
    assert FakeTransport.calls == []


@pytest.mark.parametrize("route", ["confirm", "ticket"])
def test_valid_pass_proceeds_to_the_next_gate(wired, capsys, route):
    tmp, reached = wired
    _write_pass(tmp / "pass")
    rc = _run(route, tmp)
    err = capsys.readouterr().err
    assert len(reached) == 1, err
    assert "next gate reached" in err and rc == 2
    assert FakeTransport.calls == []
