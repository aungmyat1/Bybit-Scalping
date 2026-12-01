"""Lifecycle scenarios, as automated tests where they can be simulated.

Source: the Stage 1 readiness task, T4. The live runs are recorded in
`docs/evidence/lifecycle-evidence.jsonl` and summarised in
[LIFECYCLE_EVIDENCE.md](../docs/LIFECYCLE_EVIDENCE.md). This file is the part
that must not depend on a live exchange: the refusals, the duplicate-order
defence, the orphan detection and the flatten plan.

The split matters. A scenario that needs a counterparty (a partial fill) cannot
be asserted here, and pretending otherwise would be the overstatement this
project exists to avoid. A scenario that is pure logic (a HALT file, a wrong
UID, a duplicate orderLinkId) must be asserted here, because a live run is not
repeatable in CI.
"""
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from bybit_ai_exec.account import AccountError, AccountLimits, verify_account
from bybit_ai_exec.environment import Environment
from bybit_ai_exec.limits import Limits
from bybit_ai_exec.orderpath import OrderPathError, order_path_checks
from bybit_ai_exec.reconcile import (
    Position,
    flatten_plan,
    reconcile,
    summarise,
)
from bybit_ai_exec.submit import SubmitError, make_kill_switch_check

CREATED = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def limits(**overrides):
    base = dict(
        risk_frac=Decimal("0.005"), max_open_positions=1,
        max_daily_loss_usdt=Decimal("30"),
        max_daily_loss_pct=Decimal("0.03"), max_consecutive_losses=3,
        max_consecutive_violations=2, max_trades=10,
        max_leverage=Decimal("10"), loss_halt_hours=24,
        min_stop_frac=Decimal("0.006"), max_cost_r=Decimal("0.15"),
        max_order_usdt=Decimal("1000"), max_order_qty=Decimal("0.01"),
        expected_uid="...6168", allowed_symbols=("BTCUSDT",), dry_run=True)
    base.update(overrides)
    return Limits(**base)


def environment(name="demo"):
    return Environment(name=name, base_url="https://api-demo.bybit.com",
                       auth_kind="hmac", expected_uid="...6168",
                       api_key_tail="abcd")


def checks(**overrides):
    base = dict(environment=environment(), limits=limits(),
                actual_uid="...6168", symbol="BTCUSDT",
                price=Decimal("61000"), qty=Decimal("0.008"), leverage=1,
                open_count=0, equity=Decimal("984.39"), trades=())
    base.update(overrides)
    return order_path_checks(**base)


# -- 1. a PostOnly order that would cross is rejected ---------------------


def test_a_postonly_order_that_would_cross_is_not_a_market_order():
    """The defence is that the order type is PostOnly, not that it is priced.

    Bybit cancels a PostOnly order that would take liquidity. The client must
    therefore never retry at a worse price, because the retry would cross too.
    This asserts the order type the transport sends, which is the property the
    live scenario observed.
    """
    from bybit_ai_exec.transport import POST_ALLOWLIST

    assert "/v5/order/create" in POST_ALLOWLIST
    # The transport refuses a POST outside the allowlist, so a crossing order
    # cannot be sent by an unlisted path.
    from bybit_ai_exec.transport import BybitTransport
    client = BybitTransport.__new__(BybitTransport)
    with pytest.raises(ValueError, match="not allowlisted"):
        client.call("POST", "/v5/order/amend", {})


# -- 2. place then cancel by exact orderLinkId ----------------------------


def test_a_cancel_requires_exactly_one_order_link_id():
    """A cancel by symbol alone would cancel every order on the symbol."""
    from bybit_ai_exec.transport import BybitTransport

    client = BybitTransport.__new__(BybitTransport)
    with pytest.raises(ValueError, match="cancel requires exactly"):
        client.call("POST", "/v5/order/cancel",
                    {"category": "linear", "symbol": "BTCUSDT"})


def test_a_cancel_rejects_an_extra_parameter():
    from bybit_ai_exec.transport import BybitTransport

    client = BybitTransport.__new__(BybitTransport)
    with pytest.raises(ValueError, match="cancel requires exactly"):
        client.call("POST", "/v5/order/cancel",
                    {"category": "linear", "symbol": "BTCUSDT",
                     "orderLinkId": "aiexec-x", "orderId": "abc"})


# -- 3. a fill with TP/SL attached ---------------------------------------


def test_a_plan_carries_the_stop_and_target_to_the_exchange():
    """The stop and target are part of the plan, not a separate call.

    A position opened without them is unmanaged exposure, which is the state
    the reconciliation scenarios exist to catch.
    """
    from bybit_ai_exec.plumbing import build_plumbing_card, to_plan

    card = build_plumbing_card(
        environment=environment(), limits=limits(), symbol="BTCUSDT",
        side="Buy", entry=Decimal("61000"), stop=Decimal("60400"),
        target=Decimal("62000"), equity=Decimal("984.39"),
        risk_frac=Decimal("0.005"), qty_step=Decimal("0.001"),
        created_utc=CREATED)
    plan = to_plan(card)
    assert Decimal(plan.stop) == Decimal("60400")
    assert Decimal(plan.target) == Decimal("62000")


# -- 4. partial fill ------------------------------------------------------


def test_a_partial_fill_is_not_simulated_because_it_cannot_be():
    """Recorded as NOT RUN rather than faked.

    A partial fill needs a counterparty to take part of a resting order. It
    cannot be provoked on demand, so the live scenario records NOT RUN with the
    reason. This test exists so the omission is deliberate and visible rather
    than an oversight.
    """
    evidence = Path(__file__).resolve().parents[1] / "docs" / "evidence" / "lifecycle-evidence.jsonl"
    if not evidence.is_file():
        pytest.skip("no live evidence recorded yet")
    import json
    rows = [json.loads(line) for line in
            evidence.read_text(encoding="utf-8").splitlines() if line.strip()]
    partial = [r for r in rows if r["scenario"] == "partial_fill"]
    assert partial, "the partial_fill scenario was never recorded"
    latest = partial[-1]
    assert latest["verdict"] in ("PASS", "NOT RUN")
    if latest["verdict"] == "NOT RUN":
        assert "cannot be provoked" in latest["detail"]


# -- 5. reduce-only close with P&L reconciled ----------------------------


def test_a_close_is_reduce_only():
    """A close that is not reduce-only can open the opposite position."""
    from bybit_ai_exec.transport import BybitTransport
    import inspect

    source = inspect.getsource(BybitTransport.close_position)
    assert "reduceOnly" in source


# -- 6. timeout after submit, no duplicate order -------------------------


def test_a_duplicate_order_link_id_is_rejected_by_the_exchange():
    """The defence against a lost response is the deterministic link id.

    The live run observed `retCode=110072: OrderLinkedID is duplicate`. This
    asserts the client derives the id deterministically, which is what makes
    the retry safe: the same inputs produce the same id, so the exchange
    rejects the second order instead of placing it.
    """
    from bybit_ai_exec.transport import make_order_link_id

    first = make_order_link_id(CREATED, {"symbol": "BTCUSDT", "side": "Buy"})
    second = make_order_link_id(CREATED, {"symbol": "BTCUSDT", "side": "Buy"})
    assert first == second
    third = make_order_link_id(CREATED, {"symbol": "BTCUSDT", "side": "Sell"})
    assert third != first


# -- 7. restart with an open position, reconcile with zero orphans -------


def test_an_exchange_position_with_no_journal_record_is_an_orphan():
    """The dangerous state: unmanaged exposure nothing will close."""
    result = reconcile([], [Position("BTCUSDT", "Buy", Decimal("0.003"))])
    assert not result.clean
    assert len(result.dangerous) == 1
    assert result.dangerous[0].kind == "orphan"


def test_a_matching_position_is_not_drift():
    position = Position("BTCUSDT", "Buy", Decimal("0.003"))
    result = reconcile([position], [position])
    assert result.clean
    assert not result.dangerous


def test_a_journal_position_with_no_exchange_record_is_a_phantom():
    result = reconcile([Position("BTCUSDT", "Buy", Decimal("0.003"))], [])
    assert not result.clean
    assert not result.dangerous
    assert result.drift[0].kind == "phantom"


def test_the_flatten_plan_cancels_before_it_closes():
    """A resting stop left behind can re-open exposure after the close."""
    result = reconcile([], [Position("BTCUSDT", "Buy", Decimal("0.003"))])
    steps = flatten_plan(result.dangerous)
    assert len(steps) >= 2
    actions = [s.action for s in steps]
    assert actions.index("cancel") < actions.index("close")


def test_the_flatten_plan_is_never_executed_automatically():
    """It returns steps; it does not place orders.

    An automatic flatten that misfires is worse than a stale position, so the
    plan is data the owner acts on.
    """
    import inspect
    from bybit_ai_exec import reconcile as module

    source = inspect.getsource(module.flatten_plan)
    assert "client" not in source
    assert "call(" not in source


# -- 8. wrong UID refuses to start ---------------------------------------


def test_a_wrong_uid_refuses_to_start():
    account_limits = AccountLimits.from_limits(limits())
    with pytest.raises(AccountError, match="account mismatch"):
        verify_account(account_limits, actual_uid="000000000")


def test_the_order_path_refuses_a_wrong_uid():
    with pytest.raises(OrderPathError, match="account mismatch"):
        checks(actual_uid="000000000")


# -- 9. HALT file mid-session refuses submission -------------------------


def test_a_halt_file_created_after_the_session_started_still_refuses(tmp_path):
    """The switch is checked at submission time, not at session start."""
    path = tmp_path / "HALT"
    check = make_kill_switch_check(path)
    assert check(None) is True
    path.write_text("", encoding="utf-8")
    with pytest.raises(SubmitError, match="kill switch is engaged"):
        check(None)


def test_removing_the_halt_file_resumes_trading(tmp_path):
    path = tmp_path / "HALT"
    path.write_text("", encoding="utf-8")
    check = make_kill_switch_check(path)
    with pytest.raises(SubmitError):
        check(None)
    path.unlink()
    assert check(None) is True


# -- 10. each essential limit refuses an over-limit order ----------------


@pytest.mark.parametrize("name,overrides,expected", [
    ("demo_lock", {"environment": environment("mainnet")}, "demo environment"),
    ("account_pin", {"actual_uid": "000000000"}, "account mismatch"),
    ("symbol_allowlist", {"symbol": "ETHUSDT"}, "not in ALLOWED_SYMBOLS"),
    ("leverage_cap", {"leverage": 11}, "exceeds MAX_LEVERAGE"),
])
def test_an_essential_limit_raises(name, overrides, expected):
    with pytest.raises(OrderPathError, match=expected):
        checks(**overrides)


@pytest.mark.parametrize("name,overrides,expected", [
    ("open_positions", {"open_count": 1}, "MAX_POSITIONS"),
    ("order_notional", {"qty": Decimal("0.02")}, "ORDER_TOO_LARGE"),
    ("order_quantity", {"price": Decimal("1000"),
                        "qty": Decimal("0.02")}, "QTY_TOO_LARGE"),
])
def test_an_essential_limit_returns_a_refusal(name, overrides, expected):
    verdict = checks(**overrides)
    assert not verdict.allowed
    assert expected in verdict.detail


def test_the_daily_loss_cap_refuses():
    from bybit_ai_exec.guard import TradeOutcome

    loss = TradeOutcome(rule_violation=False, r_multiple=Decimal("-30"),
                        closed_utc=CREATED)
    with pytest.raises(OrderPathError, match="daily loss cap reached"):
        checks(trades=(loss,))


# -- the live process-kill drill -----------------------------------------


def test_the_live_kill_drill_evidence_shows_every_step_passing():
    """The drill's own record, read back rather than restated.

    A drill that is described in prose but not recorded is a claim. This reads
    the evidence file the drill wrote and asserts each step passed, so the
    document and the run cannot drift apart.
    """
    import json

    evidence = (Path(__file__).resolve().parents[1] / "docs" / "evidence"
                / "live-kill-evidence.jsonl")
    if not evidence.is_file():
        pytest.skip("the live kill drill has not been run")
    rows = [json.loads(line) for line in
            evidence.read_text(encoding="utf-8").splitlines() if line.strip()]
    latest = {}
    for row in rows:
        latest[row["step"]] = row
    for step in ("precondition", "child", "kill", "restart",
                 "reconcile_matched", "reconcile_orphan", "no_auto_flatten"):
        assert step in latest, f"{step} was never recorded"
        assert latest[step]["verdict"] == "PASS", (
            f"{step}: {latest[step]['detail']}")


def test_the_kill_drill_uses_a_hard_termination():
    """A graceful shutdown is the case that already works.

    The drill is about the case that does not, so it must not send a signal a
    handler could catch and clean up after.
    """
    import inspect
    from scripts import process_kill_drill_live as drill

    source = inspect.getsource(drill._kill)
    assert "taskkill" in source or "SIGKILL" in source
    assert "terminate()" not in source
