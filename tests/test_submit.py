"""Tests for the submission path.

This is the only code that can spend money, so every test asserts a refusal or
a dry-run short-circuit. The one test that reaches submission uses a fake
client and asserts the exact parameters sent.
"""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.account import AccountLimits
from bybit_ai_exec.guard import TradeOutcome
from bybit_ai_exec.submit import (
    SubmitError,
    make_daily_loss_check,
    make_kill_switch_check,
    make_open_position_check,
    submit,
)
from bybit_ai_exec.ticket import Ticket, build_plan, review

CREATED = datetime(2026, 12, 1, 7, 0, tzinfo=timezone.utc)


def limits(**overrides):
    base = dict(
        expected_uid="...6168", allowed_symbols=("BTCUSDT",),
        max_order_usdt=Decimal("1000"), max_order_qty=Decimal("0.01"),
        max_open_positions=3, max_daily_loss_usdt=Decimal("30"))
    base.update(overrides)
    return AccountLimits(**base)


def full_limits(**overrides):
    """The complete Limits object the shared order-path checks require."""
    from bybit_ai_exec.limits import Limits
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


def demo_environment():
    from bybit_ai_exec.environment import Environment
    return Environment(name="demo", base_url="https://api-demo.bybit.com",
                       auth_kind="hmac", expected_uid="...6168",
                       api_key_tail="abcd")


def path_inputs(**overrides):
    """The shared order-path inputs every submit call now requires."""
    base = dict(environment=demo_environment(), limits=full_limits(),
                actual_uid="...6168", open_count=0,
                equity=Decimal("984.39"), ticket_max_age_seconds=300,
                now=CREATED.replace(second=30))
    base.update(overrides)
    return base


def ticket(**overrides):
    base = dict(
        symbol="BTCUSDT", category="linear", side="Buy",
        entry=Decimal("108927"), stop=Decimal("107601"),
        target=Decimal("111579"),
        spec_sha256="eda017999da05b80f120d07ac865c44eba091e9f0ee64f64e7cac75400ab6a99")
    base.update(overrides)
    return Ticket(**base)


def plan_and_review(dry_run=True):
    plan = build_plan(ticket(), equity=Decimal("984.39"),
                      risk_frac=Decimal("0.005"), limits=limits(),
                      created_utc=CREATED)
    return plan, review(plan, dry_run=dry_run)


# -- kill switch ----------------------------------------------------------


def test_the_kill_switch_refuses_while_the_file_exists(tmp_path):
    halt = tmp_path / "HALT"
    halt.write_text("")
    check = make_kill_switch_check(halt)
    with pytest.raises(SubmitError, match="kill switch is engaged"):
        check(None)


def test_the_kill_switch_passes_when_the_file_is_absent(tmp_path):
    assert make_kill_switch_check(tmp_path / "HALT")(None) is True


def test_an_empty_kill_switch_file_still_halts(tmp_path):
    # Requiring content would mean a truncated write silently re-enables
    # trading.
    halt = tmp_path / "HALT"
    halt.write_text("")
    with pytest.raises(SubmitError):
        make_kill_switch_check(halt)(None)


# -- daily loss -----------------------------------------------------------


def test_the_daily_loss_check_refuses_at_the_cap():
    # 30 USDT on 984.39 equity at 0.5% risk is 6.1R.
    check = make_daily_loss_check(
        (TradeOutcome(r_multiple=Decimal("-7")),),
        equity=Decimal("984.39"), risk_frac=Decimal("0.005"), limits=limits())
    with pytest.raises(SubmitError, match="daily loss cap"):
        check(None)


def test_the_daily_loss_check_passes_below_the_cap():
    check = make_daily_loss_check(
        (TradeOutcome(r_multiple=Decimal("-1")),),
        equity=Decimal("984.39"), risk_frac=Decimal("0.005"), limits=limits())
    assert check(None) is True


def test_the_daily_loss_check_rejects_a_non_positive_equity():
    with pytest.raises(SubmitError):
        make_daily_loss_check((), equity=Decimal("0"),
                              risk_frac=Decimal("0.005"), limits=limits())


# -- open positions -------------------------------------------------------


def test_the_open_position_check_refuses_at_the_cap():
    check = make_open_position_check(limits(max_open_positions=2),
                                     open_count=2)
    with pytest.raises(SubmitError, match="MAX_POSITIONS"):
        check(None)


def test_the_open_position_check_passes_below_the_cap():
    assert make_open_position_check(limits(), open_count=1)(None) is True


def test_the_open_position_check_re_reads_the_count():
    state = {"count": 0}
    check = make_open_position_check(limits(max_open_positions=1),
                                     open_count=lambda: state["count"])
    assert check(None) is True
    state["count"] = 1
    with pytest.raises(SubmitError):
        check(None)


def test_the_open_position_check_refuses_when_the_count_is_unreadable():
    def broken():
        raise RuntimeError("position list unavailable")

    check = make_open_position_check(limits(), open_count=broken)
    with pytest.raises(SubmitError, match="cannot read"):
        check(None)


# -- submit ---------------------------------------------------------------


def test_submit_short_circuits_under_dry_run(tmp_path):
    from bybit_ai_exec.journal import Journal

    plan, shown = plan_and_review(dry_run=True)
    result = submit(
        plan=plan, review_result=shown, confirmation="CONFIRM",
        client=None, journal=Journal(tmp_path / "dry.db"), session_check=None,
        bias_check=None,
        setup_check=None, risk_check=None, final_risk_checks=None,
        **path_inputs(),
        validator=None, dry_run=True)
    assert result.submitted is False
    assert result.dry_run is True
    assert "DRY_RUN" in result.detail


def test_submit_refuses_a_wrong_confirmation_word(tmp_path):
    from bybit_ai_exec.journal import Journal

    plan, shown = plan_and_review(dry_run=False)
    with pytest.raises(Exception, match="exactly"):
        submit(
            plan=plan, review_result=shown, confirmation="yes",
            client=None, journal=Journal(tmp_path / "confirm.db"),
            session_check=None, bias_check=None,
            setup_check=None, risk_check=None, final_risk_checks=None,
            **path_inputs(),
            validator=None, dry_run=False)


def test_submit_refuses_a_plan_that_changed_after_review(tmp_path):
    from bybit_ai_exec.journal import Journal

    plan, shown = plan_and_review(dry_run=False)
    tampered = build_plan(ticket(stop=Decimal("107700")),
                          equity=Decimal("984.39"),
                          risk_frac=Decimal("0.005"), limits=limits(),
                          created_utc=CREATED)
    with pytest.raises(Exception, match="changed after it was reviewed"):
        submit(
            plan=tampered, review_result=shown, confirmation="CONFIRM",
            client=None, journal=Journal(tmp_path / "tampered.db"),
            session_check=None, bias_check=None,
            setup_check=None, risk_check=None, final_risk_checks=None,
            **path_inputs(),
            validator=None, dry_run=False)


def test_submit_reaches_the_workflow_and_sends_the_expected_parameters():
    # The one test that gets past every gate. The client is fake, so nothing
    # leaves the process, but the parameters are the real ones.
    plan, shown = plan_and_review(dry_run=False)
    sent = {}

    class FakeClient:
        def verify_margin_mode(self, symbol, category="linear"):
            return True

        def detect_position_mode(self, category, symbol):
            return 0

        def call(self, method, path, params=None, private=True, capability=None):
            sent["method"] = method
            sent["path"] = path
            sent["params"] = params
            return {"retCode": 0, "result": {"orderId": "abc"}}

    # A real journal: the workflow now refuses to submit without one, because
    # an unrecorded order becomes an orphan.
    import tempfile
    from pathlib import Path

    from bybit_ai_exec.journal import Journal

    journal = Journal(Path(tempfile.mkdtemp()) / "submit.db")
    result = submit(
        plan=plan, review_result=shown, confirmation="CONFIRM",
        client=FakeClient(), journal=journal,
        session_check=lambda p: True, bias_check=lambda p: True,
        setup_check=lambda p: True, risk_check=lambda p: True,
        final_risk_checks=(lambda p: True, lambda p: True, lambda p: True),
        **path_inputs(),
        validator=lambda p: True, dry_run=False)

    assert result.submitted is True
    # The order must be in the journal, or it is an orphan to reconcile.
    assert journal.get_by_order_link_id(plan.order_link_id) is not None
    assert sent["path"] == "/v5/order/create"
    params = sent["params"]
    assert params["orderType"] == "Limit"
    assert params["timeInForce"] == "PostOnly"
    assert params["slTriggerBy"] == "MarkPrice"
    assert params["tpTriggerBy"] == "LastPrice"
    assert params["tpslMode"] == "Full"
    assert params["stopLoss"] == plan.stop
    assert params["takeProfit"] == plan.target


def test_submit_refuses_when_a_final_risk_check_returns_none(tmp_path):
    # `execute` treats anything that is not literally True as a refusal.
    from bybit_ai_exec.journal import Journal

    plan, shown = plan_and_review(dry_run=False)

    class FakeClient:
        def verify_margin_mode(self, symbol, category="linear"):
            return True

        def detect_position_mode(self, category, symbol):
            return 0

        def call(self, method, path, params=None, private=True, capability=None):
            raise AssertionError("must not reach the exchange")

    with pytest.raises(SubmitError, match="submission refused"):
        submit(
            plan=plan, review_result=shown, confirmation="CONFIRM",
            client=FakeClient(), journal=Journal(tmp_path / "risk.db"),
            session_check=lambda p: True, bias_check=lambda p: True,
            setup_check=lambda p: True, risk_check=lambda p: True,
            final_risk_checks=(lambda p: True, lambda p: None, lambda p: True),
            **path_inputs(),
            validator=lambda p: True, dry_run=False)


def test_submit_refuses_when_a_staged_check_fails(tmp_path):
    from bybit_ai_exec.journal import Journal

    plan, shown = plan_and_review(dry_run=False)

    class FakeClient:
        def verify_margin_mode(self, symbol, category="linear"):
            return True

        def detect_position_mode(self, category, symbol):
            return 0

        def call(self, method, path, params=None, private=True, capability=None):
            raise AssertionError("must not reach the exchange")

    with pytest.raises(SubmitError, match="submission refused"):
        submit(
            plan=plan, review_result=shown, confirmation="CONFIRM",
            client=FakeClient(), journal=Journal(tmp_path / "staged.db"),
            session_check=lambda p: False, bias_check=lambda p: True,
            setup_check=lambda p: True, risk_check=lambda p: True,
            final_risk_checks=(lambda p: True, lambda p: True, lambda p: True),
            **path_inputs(),
            validator=lambda p: True, dry_run=False)


# -- the demo lock at the submit boundary --------------------------------


def test_submit_refuses_a_mainnet_environment(tmp_path):
    """The demo lock must hold at the last gate, not only at the first.

    `orderpath` refuses a mainnet environment, and `submit` requires the
    order-path checks, so this asserts the composition rather than the
    component: a caller that reaches submit with a mainnet environment is
    refused before the CONFIRM gate is even read.
    """
    from bybit_ai_exec.environment import Environment
    from bybit_ai_exec.journal import Journal
    from bybit_ai_exec.submit import SubmitError

    plan, shown = plan_and_review(dry_run=False)
    mainnet = Environment(name="mainnet", base_url="https://api.bybit.com",
                          auth_kind="hmac", expected_uid="...6168",
                          api_key_tail="abcd")
    with pytest.raises(SubmitError, match="requires the demo environment"):
        submit(
            plan=plan, review_result=shown, confirmation="CONFIRM",
            client=None, journal=Journal(tmp_path / "mainnet.db"),
            session_check=lambda p: True, bias_check=lambda p: True,
            setup_check=lambda p: True, risk_check=lambda p: True,
            final_risk_checks=(), validator=lambda p: True,
            dry_run=False,
            **path_inputs(environment=mainnet),
        )


def test_submit_refuses_a_wrong_uid_before_the_confirm_gate(tmp_path):
    """A wrong account is refused even with the correct confirmation word."""
    from bybit_ai_exec.journal import Journal
    from bybit_ai_exec.submit import SubmitError

    plan, shown = plan_and_review(dry_run=False)
    with pytest.raises(SubmitError, match="account mismatch"):
        submit(
            plan=plan, review_result=shown, confirmation="CONFIRM",
            client=None, journal=Journal(tmp_path / "uid.db"),
            session_check=lambda p: True, bias_check=lambda p: True,
            setup_check=lambda p: True, risk_check=lambda p: True,
            final_risk_checks=(), validator=lambda p: True,
            dry_run=False,
            **path_inputs(actual_uid="999999999"),
        )


def test_submit_refuses_a_symbol_outside_the_allowlist(tmp_path):
    from bybit_ai_exec.journal import Journal
    from bybit_ai_exec.submit import SubmitError

    plan, shown = plan_and_review(dry_run=False)
    with pytest.raises(SubmitError, match="not in ALLOWED_SYMBOLS"):
        submit(
            plan=plan, review_result=shown, confirmation="CONFIRM",
            client=None, journal=Journal(tmp_path / "symbol.db"),
            session_check=lambda p: True, bias_check=lambda p: True,
            setup_check=lambda p: True, risk_check=lambda p: True,
            final_risk_checks=(), validator=lambda p: True,
            dry_run=False,
            **path_inputs(limits=full_limits(allowed_symbols=("ETHUSDT",))),
        )


# -- duplicate submission (T-T1a, G4) -------------------------------------

def test_check_not_already_submitted_refuses_a_missing_journal():
    # With no journal there is nothing to look up; that case must refuse, not
    # skip, or the duplicate guard fails open.
    from bybit_ai_exec.submit import MissingJournalError, check_not_already_submitted

    plan, _ = plan_and_review(dry_run=False)
    with pytest.raises(MissingJournalError, match="requires a journal"):
        check_not_already_submitted(plan, None)


class RecordingClient:
    """A fake transport that records every call, reads included."""

    def __init__(self):
        self.calls = []

    def verify_margin_mode(self, symbol, category="linear"):
        self.calls.append(("verify_margin_mode", symbol))
        return True

    def detect_position_mode(self, category, symbol):
        self.calls.append(("detect_position_mode", symbol))
        return 0

    def call(self, method, path, params=None, private=True, capability=None):
        self.calls.append((method, path, (params or {}).get("orderLinkId")))
        return {"retCode": 0, "result": {"orderId": "abc"}}


def _submit_live(plan, shown, client, journal):
    return submit(
        plan=plan, review_result=shown, confirmation="CONFIRM",
        client=client, journal=journal,
        session_check=lambda p: True, bias_check=lambda p: True,
        setup_check=lambda p: True, risk_check=lambda p: True,
        final_risk_checks=(lambda p: True, lambda p: True, lambda p: True),
        **path_inputs(), validator=lambda p: True, dry_run=False)


def test_submit_without_journal_makes_no_exchange_call():
    # Fail closed before the client is touched: no margin read, no
    # position-mode read, no POST.
    from bybit_ai_exec.submit import MissingJournalError

    plan, shown = plan_and_review(dry_run=False)
    client = RecordingClient()
    with pytest.raises(MissingJournalError, match="requires a journal"):
        _submit_live(plan, shown, client, None)
    assert client.calls == []


def test_submit_without_journal_refuses_on_the_default_dry_run_path():
    # A-1 is written against the literal call: `submit(journal=None)` with the
    # declared default dry_run=True. A refusal that only holds when the caller
    # remembers to pass dry_run=False is the same fail-open shape this card
    # exists to remove, so the guard must precede the DRY_RUN return.
    from bybit_ai_exec.submit import MissingJournalError

    plan, shown = plan_and_review(dry_run=True)
    client = RecordingClient()
    with pytest.raises(MissingJournalError, match="requires a journal"):
        submit(
            plan=plan, review_result=shown, confirmation="CONFIRM",
            client=client, journal=None,
            session_check=None, bias_check=None, setup_check=None,
            risk_check=None, final_risk_checks=None, validator=None,
            **path_inputs())
    assert client.calls == []


def test_submit_without_journal_refuses_before_the_confirm_gate():
    # Ordering: the refusal is a precondition, so a wrong confirmation word is
    # not consulted first. That keeps the reason code honest — the caller
    # learns the journal is missing, not that they mistyped CONFIRM.
    from bybit_ai_exec.submit import MissingJournalError

    plan, shown = plan_and_review(dry_run=False)
    client = RecordingClient()
    with pytest.raises(MissingJournalError, match="requires a journal"):
        submit(
            plan=plan, review_result=shown, confirmation="yes",
            client=client, journal=None,
            session_check=None, bias_check=None, setup_check=None,
            risk_check=None, final_risk_checks=None, validator=None,
            **path_inputs(), dry_run=False)
    assert client.calls == []


def test_a_second_submission_of_the_same_plan_makes_no_exchange_call(tmp_path):
    from bybit_ai_exec.journal import Journal
    from bybit_ai_exec.submit import DuplicateSubmissionError

    plan, shown = plan_and_review(dry_run=False)
    journal = Journal(tmp_path / "dup.db")

    first = RecordingClient()
    assert _submit_live(plan, shown, first, journal).submitted is True
    posts = [c for c in first.calls if c[0] == "POST"]
    assert posts == [("POST", "/v5/order/create", plan.order_link_id)]

    second = RecordingClient()
    with pytest.raises(DuplicateSubmissionError, match="duplicate submission"):
        _submit_live(plan, shown, second, journal)
    assert second.calls == []


def test_a_rebuilt_identical_plan_is_also_refused(tmp_path):
    # Same ticket, same created time: same orderLinkId, so a re-run of the
    # ticket is the same submission.
    from bybit_ai_exec.journal import Journal
    from bybit_ai_exec.submit import DuplicateSubmissionError

    journal = Journal(tmp_path / "dup.db")
    plan, shown = plan_and_review(dry_run=False)
    _submit_live(plan, shown, RecordingClient(), journal)
    again, shown_again = plan_and_review(dry_run=False)
    assert again.order_link_id == plan.order_link_id
    client = RecordingClient()
    with pytest.raises(DuplicateSubmissionError):
        _submit_live(again, shown_again, client, journal)
    assert client.calls == []


def test_both_cli_submit_routes_go_through_submit():
    # ticket --submit and confirm --submit must share the guarded path, or the
    # duplicate check covers only one of them.
    import inspect

    from bybit_ai_exec import cli

    source = inspect.getsource(cli)
    assert source.count("submit as submit_order") == 2
    assert source.count("submit_order(") == 2
    assert "Workflow(" not in source
