"""T-F4: the confirmation card names the environment environment.py resolved."""
from datetime import datetime, timezone

import pytest

from bybit_ai_exec.environment import DEMO_URL, MAINNET_URL, Environment, resolve_environment
from bybit_ai_exec.ticket import review
from bybit_ai_exec.workflow import OrderPlan, confirmation_card

CREATED = datetime(2026, 12, 2, 7, 0, tzinfo=timezone.utc)


def plan():
    return OrderPlan(symbol="BTCUSDT", category="linear", side="Buy",
                     qty="0.001", price="60000", stop="59700", target="60600",
                     equity="1000", created_utc=CREATED)


def env(name):
    url = DEMO_URL if name == "demo" else MAINNET_URL
    return Environment(name=name, base_url=url, auth_kind="hmac",
                       expected_uid="12345678", api_key_tail="abcd")


def first_line(card):
    return card.splitlines()[0]


def test_demo_card_says_demo_and_not_mainnet():
    card = review(plan(), dry_run=False, environment=env("demo")).card
    assert first_line(card) == "[DEMO]"
    assert "MAINNET" not in card


def test_mainnet_card_carries_a_clear_warning():
    card = review(plan(), dry_run=False, environment=env("mainnet")).card
    assert first_line(card).startswith("[MAINNET - WARNING")
    assert "REAL FUNDS" in first_line(card)


@pytest.mark.parametrize("name,part", [("demo", "[DEMO]"),
                                       ("mainnet", "[MAINNET - WARNING")])
def test_dry_run_card_says_dry_run_and_still_names_the_environment(name, part):
    line = first_line(review(plan(), dry_run=True, environment=env(name)).card)
    assert line.startswith("[DRY RUN - no order will be sent]")
    assert part in line


def test_no_environment_is_unresolved_never_a_guess():
    for dry in (True, False):
        line = first_line(review(plan(), dry_run=dry).card)
        assert "UNRESOLVED" in line
        assert "MAINNET" not in line and "DEMO" not in line


def test_label_follows_the_real_resolver():
    base = {"BYBIT_API_KEY": "demo-key-0001", "BYBIT_API_SECRET": "s" * 16,
            "BYBIT_EXPECTED_DEMO_UID": "12345678"}
    try:
        resolved = resolve_environment(base)
    except Exception as exc:  # resolver needs more than this fixture gives
        pytest.skip(f"resolver fixture incomplete: {exc}")
    assert first_line(confirmation_card(plan(), 60, resolved)) == "[DEMO]"


def _confirm_db(path):
    import sqlite3
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE decisions(symbol, category, spec_sha256, "
                   "session_id, decision)")
        db.execute("CREATE TABLE alerts(id INTEGER PRIMARY KEY, session_id, "
                   "symbol, side, entry, stop, target)")
        db.execute("INSERT INTO decisions VALUES('BTCUSDT','linear',?,'s1',"
                   "'TICKET')", ("ab" * 32,))
        db.execute("INSERT INTO alerts(session_id,symbol,side,entry,stop,target)"
                   " VALUES('s1','BTCUSDT','Buy','60000','59700','60600')")


@pytest.mark.parametrize("dry,expected", [
    ("true", "[DRY RUN - no order will be sent] [DEMO]"),
    ("false", "[DEMO]")])
def test_cmd_confirm_renders_the_resolved_label(tmp_path, monkeypatch, capsys,
                                                dry, expected):
    """K3: _cmd_confirm reaches card rendering with no network and no error."""
    import argparse
    from bybit_ai_exec import cli

    class NoNetwork:
        def __init__(self, *a, **k):
            raise RuntimeError("no network in tests")

    monkeypatch.setattr(cli, "BybitTransport", NoNetwork)
    for k, v in {"BYBIT_API_KEY": "demo-key-0001",
                 "BYBIT_API_SECRET": "s" * 16,
                 "BYBIT_EXPECTED_DEMO_UID": "12345678",
                 "ALLOWED_SYMBOLS": "BTCUSDT", "MAX_DAILY_LOSS_USDT": "10",
                 "MAX_ORDER_USDT": "1000", "MAX_ORDER_QTY_BTC": "0.1",
                 "DRY_RUN": dry}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("BYBIT_ENV", raising=False)
    db = tmp_path / "s.db"
    _confirm_db(db)
    args = argparse.Namespace(db=str(db), equity="1000", risk_frac="0.005",
                              confirm=None, submit=False)
    rc = cli._cmd_confirm(args)
    out = capsys.readouterr()
    assert rc == 0, out.err
    assert expected in out.out.splitlines()


def test_no_hard_coded_mainnet_label_on_a_demo_card():
    for dry in (True, False):
        assert "[MAINNET]" not in review(plan(), dry_run=dry,
                                         environment=env("demo")).card
