"""Preflight: the required first step of every session.

Source: the Stage 1 readiness task, T6. The command must exit non-zero unless
every condition holds, and it must fail on each fault *individually* - a
preflight that only fails when several things are wrong is a preflight that
passes a session it should have stopped.

Each test injects exactly one fault and asserts that check fails while the
others still report, so one failure cannot hide another.
"""
from decimal import Decimal
from pathlib import Path

import pytest

from bybit_ai_exec.environment import Environment
from bybit_ai_exec.limits import Limits
from bybit_ai_exec.preflight import (
    CLOCK_TOLERANCE_MS,
    check_clock,
    check_environment,
    check_halt,
    check_instrument,
    check_journal_writable,
    check_limits_hash,
    check_permissions,
    check_positions,
    check_uid,
    run_preflight,
)
from bybit_ai_exec.reconcile import Position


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


def api_info(scopes=None, read_only=0):
    return {"result": {
        "userID": "...6168",
        "readOnly": read_only,
        "permissions": scopes if scopes is not None else {
            "ContractTrade": ["Order", "Position"],
            "Spot": ["SpotTrade"],
            "Wallet": [],
        }}}


def instrument():
    return {"result": {"list": [{
        "symbol": "BTCUSDT",
        "lotSizeFilter": {"minOrderQty": "0.001", "qtyStep": "0.001"},
        "priceFilter": {"tickSize": "0.10"}}]}}


def preflight(**overrides):
    base = dict(
        environment=environment(), actual_uid="...6168", clock_offset_ms=100,
        api_info=api_info(), halt_path="HALT", journal_path="trades.db",
        limits=limits(), journal_positions=(), exchange_positions=(),
        instrument_info=instrument(), symbol="BTCUSDT")
    base.update(overrides)
    return run_preflight(**base)


# -- the clean case -------------------------------------------------------


def test_a_clean_session_passes_every_check(tmp_path):
    result = preflight(halt_path=tmp_path / "HALT",
                       journal_path=tmp_path / "trades.db")
    assert result.passed, result.render()
    assert len(result.checks) == 9


# -- each fault, injected individually ------------------------------------


def test_a_mainnet_environment_fails():
    check = check_environment(environment("mainnet"))
    assert not check.passed
    assert "orders require demo" in check.detail


def test_a_wrong_uid_fails():
    check = check_uid(environment(), "999999999")
    assert not check.passed
    assert "expected ...6168" in check.detail


def test_a_missing_uid_fails():
    check = check_uid(environment(), "")
    assert not check.passed


def test_a_large_clock_offset_fails():
    check = check_clock(CLOCK_TOLERANCE_MS + 1)
    assert not check.passed
    assert "exceeds" in check.detail


def test_a_negative_clock_offset_is_measured_by_magnitude():
    check = check_clock(-(CLOCK_TOLERANCE_MS + 1))
    assert not check.passed


def test_an_offset_at_the_tolerance_passes():
    assert check_clock(CLOCK_TOLERANCE_MS).passed


def test_a_withdraw_permission_fails():
    check = check_permissions(api_info(scopes={
        "ContractTrade": ["Order", "Position"],
        "Wallet": ["Withdraw"]}))
    assert not check.passed
    assert "can move funds" in check.detail


def test_a_transfer_permission_fails():
    check = check_permissions(api_info(scopes={
        "ContractTrade": ["Order"],
        "Wallet": ["AccountTransfer"]}))
    assert not check.passed


def test_a_read_only_key_fails():
    """A read-only key cannot place an order, so a session would fail later."""
    check = check_permissions(api_info(read_only=1))
    assert not check.passed
    assert "read-only" in check.detail


def test_a_trading_key_passes():
    assert check_permissions(api_info()).passed


def test_an_engaged_halt_fails(tmp_path):
    path = tmp_path / "HALT"
    path.write_text("", encoding="utf-8")
    check = check_halt(path)
    assert not check.passed
    assert "remove it to trade" in check.detail


def test_an_absent_halt_passes(tmp_path):
    assert check_halt(tmp_path / "HALT").passed


def test_an_unwritable_journal_fails(tmp_path):
    """A directory where the journal should be is not writable as a file."""
    target = tmp_path / "trades.db"
    target.mkdir()
    check = check_journal_writable(target)
    assert not check.passed


def test_a_writable_journal_passes(tmp_path):
    assert check_journal_writable(tmp_path / "trades.db").passed


def test_limits_that_do_not_resolve_fail():
    check = check_limits_hash({"risk_frac": "0.005"})
    assert not check.passed


def test_the_limits_hash_is_printed():
    check = check_limits_hash(limits())
    assert check.passed
    assert "sha256=" in check.detail


def test_an_orphan_position_fails():
    """Unmanaged exposure must be resolved before a session adds to it."""
    check = check_positions([], [Position("BTCUSDT", "Buy", Decimal("0.008"))])
    assert not check.passed
    assert "orphan" in check.detail


def test_a_phantom_position_fails():
    check = check_positions([Position("BTCUSDT", "Buy", Decimal("0.008"))], [])
    assert not check.passed
    assert "phantom" in check.detail


def test_matching_positions_pass():
    position = Position("BTCUSDT", "Buy", Decimal("0.008"))
    assert check_positions([position], [position]).passed


def test_a_missing_instrument_fails():
    check = check_instrument({"result": {"list": []}})
    assert not check.passed


def test_an_instrument_missing_a_filter_fails():
    check = check_instrument({"result": {"list": [{
        "symbol": "BTCUSDT",
        "lotSizeFilter": {"minOrderQty": "0.001"},
        "priceFilter": {"tickSize": "0.10"}}]}})
    assert not check.passed
    assert "qtyStep" in check.detail


def test_a_complete_instrument_passes():
    assert check_instrument(instrument()).passed


# -- one failure does not hide the others --------------------------------


def test_every_check_still_reports_when_several_fail(tmp_path):
    """A preflight that stops at the first failure hides the rest."""
    path = tmp_path / "HALT"
    path.write_text("", encoding="utf-8")
    result = preflight(
        environment=environment("mainnet"), actual_uid="999999999",
        clock_offset_ms=99999, halt_path=path,
        exchange_positions=[Position("BTCUSDT", "Buy", Decimal("0.008"))],
        instrument_info={"result": {"list": []}})
    assert not result.passed
    assert len(result.checks) == 9
    failed = {c.name for c in result.failures}
    assert failed == {"environment", "account_pin", "clock", "halt",
                      "positions", "instrument"}


def test_the_render_names_every_failure():
    result = preflight(environment=environment("mainnet"),
                       clock_offset_ms=99999)
    text = result.render()
    assert "PREFLIGHT FAIL" in text
    assert "environment" in text
    assert "clock" in text


# -- the docs must say what the code does --------------------------------


def test_the_three_status_documents_state_the_demo_only_position():
    """A reader must not have to infer the authorization state.

    The three documents a new reader opens first must each say, in words, that
    the plumbing is demo-ready, that live is not authorized, and that no
    strategy is approved. A doc that drifts from the code is the defect this
    project has already had once.
    """
    root = Path(__file__).resolve().parents[1]
    required = ("demo-ready plumbing", "live is not authorized",
                "no strategy is approved")
    for name in ("README.md", "docs/01-charter/OBJECTIVE.md", "docs/archive/TWO_STAGE_STATUS.md"):
        text = (root / name).read_text(encoding="utf-8").lower()
        for phrase in required:
            assert phrase in text, f"{name} does not say {phrase!r}"


def test_the_cost_docs_record_the_fee_direction_correctly():
    """Measured fees are ABOVE the defaults, so the model understates cost.

    The earlier commit message said "below", which is the unsafe direction. The
    correction is recorded in COSTS.md and must not drift back.
    """
    root = Path(__file__).resolve().parents[1]
    text = (root / "docs" / "evidence" / "COSTS.md").read_text(encoding="utf-8")
    low = text.lower()
    assert "0.0220%" in text and "0.0605%" in text
    assert "understates" in low
    assert "below the vip0 defaults" in low, (
        "the correction must name the original error so it cannot recur")


# -- the pass file --------------------------------------------------------


def test_a_pass_is_written_only_after_a_successful_preflight(tmp_path):
    from bybit_ai_exec.preflight import write_pass

    result = preflight(halt_path=tmp_path / "HALT",
                       journal_path=tmp_path / "trades.db")
    assert result.passed
    from bybit_ai_exec.preflight import risk_limits_sha256

    written = write_pass(result, limits=limits(), uid="...6168",
                         path=tmp_path / "pass")
    assert written["limits_sha256"] == risk_limits_sha256(limits())
    assert written["uid_tail"] == "6168"


def test_a_pass_is_refused_for_a_failed_preflight(tmp_path):
    """A pass file that can be written on failure is not a pass."""
    from bybit_ai_exec.preflight import PreflightError, write_pass

    result = preflight(environment=environment("mainnet"),
                       halt_path=tmp_path / "HALT",
                       journal_path=tmp_path / "trades.db")
    assert not result.passed
    with pytest.raises(PreflightError, match="failed preflight"):
        write_pass(result, limits=limits(), uid="...6168",
                   path=tmp_path / "pass")


def test_a_current_pass_authorises_an_order(tmp_path):
    from bybit_ai_exec.preflight import read_pass, write_pass

    result = preflight(halt_path=tmp_path / "HALT",
                       journal_path=tmp_path / "trades.db")
    path = tmp_path / "pass"
    write_pass(result, limits=limits(), uid="...6168", path=path)
    payload = read_pass(limits=limits(), uid="...6168", path=path)
    assert payload["uid_tail"] == "6168"


def test_a_missing_pass_is_refused(tmp_path):
    from bybit_ai_exec.preflight import PreflightError, read_pass

    with pytest.raises(PreflightError, match="no preflight pass"):
        read_pass(limits=limits(), uid="...6168", path=tmp_path / "absent")


def test_an_expired_pass_is_refused(tmp_path):
    from datetime import datetime, timedelta, timezone

    from bybit_ai_exec.preflight import PreflightError, read_pass, write_pass

    result = preflight(halt_path=tmp_path / "HALT",
                       journal_path=tmp_path / "trades.db")
    path = tmp_path / "pass"
    now = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    write_pass(result, limits=limits(), uid="...6168", path=path, now=now,
               ttl_seconds=60)
    later = now + timedelta(seconds=61)
    with pytest.raises(PreflightError, match="expired"):
        read_pass(limits=limits(), uid="...6168", path=path, now=later)


def test_a_pass_taken_under_different_limits_is_refused(tmp_path):
    """A pass from before a limit change must not authorise an order after it."""
    from bybit_ai_exec.preflight import PreflightError, read_pass, write_pass

    result = preflight(halt_path=tmp_path / "HALT",
                       journal_path=tmp_path / "trades.db")
    path = tmp_path / "pass"
    write_pass(result, limits=limits(), uid="...6168", path=path)
    with pytest.raises(PreflightError, match="different limits"):
        read_pass(limits=limits(max_order_usdt=Decimal("500")),
                  uid="...6168", path=path)


def test_a_pass_taken_against_another_account_is_refused(tmp_path):
    from bybit_ai_exec.preflight import PreflightError, read_pass, write_pass

    result = preflight(halt_path=tmp_path / "HALT",
                       journal_path=tmp_path / "trades.db")
    path = tmp_path / "pass"
    write_pass(result, limits=limits(), uid="...6168", path=path)
    with pytest.raises(PreflightError, match="different account"):
        read_pass(limits=limits(), uid="...9999", path=path)


def test_the_pass_ttl_is_short():
    """A pass from this morning must not authorise an order this evening."""
    from bybit_ai_exec.preflight import PASS_TTL_SECONDS

    assert PASS_TTL_SECONDS <= 3600


def test_a_pass_accepts_an_integer_uid(tmp_path):
    """The exchange reports the UID as an integer, not a string.

    Found live: the pass stored `str(uid)[-4:]` from an int and the read
    compared against a string, so every real account failed the check.
    """
    from bybit_ai_exec.preflight import read_pass, write_pass

    result = preflight(halt_path=tmp_path / "HALT",
                       journal_path=tmp_path / "trades.db")
    path = tmp_path / "pass"
    write_pass(result, limits=limits(), uid=557736168, path=path)
    payload = read_pass(limits=limits(), uid=557736168, path=path)
    assert payload["uid_tail"] == "6168"


def test_a_pass_survives_flipping_dry_run(tmp_path):
    """A pass taken with DRY_RUN=true must authorise a DRY_RUN=false submit.

    Found live: `Limits.sha256()` covers `dry_run`, so the pass never matched
    once the flag was flipped, and the operator was pushed into flipping the
    flag before running preflight - the wrong order.
    """
    from bybit_ai_exec.preflight import read_pass, write_pass

    result = preflight(halt_path=tmp_path / "HALT",
                       journal_path=tmp_path / "trades.db")
    path = tmp_path / "pass"
    write_pass(result, limits=limits(dry_run=True), uid="...6168", path=path)
    payload = read_pass(limits=limits(dry_run=False), uid="...6168", path=path)
    assert payload["uid_tail"] == "6168"


def test_a_pass_still_refuses_a_real_risk_limit_change(tmp_path):
    """Excluding dry_run must not make the pass insensitive to risk limits."""
    from bybit_ai_exec.preflight import PreflightError, read_pass, write_pass

    result = preflight(halt_path=tmp_path / "HALT",
                       journal_path=tmp_path / "trades.db")
    path = tmp_path / "pass"
    write_pass(result, limits=limits(), uid="...6168", path=path)
    with pytest.raises(PreflightError, match="different limits"):
        read_pass(limits=limits(risk_frac=Decimal("0.01")), uid="...6168",
                  path=path)


# -- a resting order is not a position ------------------------------------


def test_a_resting_order_is_not_a_phantom_position():
    """Found live: an accepted-but-unfilled order was called a phantom.

    The journal records an open trade when the order is accepted. The exchange
    reports no position until it fills. Comparing the two directly makes every
    resting order look like drift, which is wrong - resting is a normal state.
    """
    from bybit_ai_exec.reconcile import Position

    journal = [Position("BTCUSDT", "Buy", Decimal("0.008"),
                        order_link_id="aiexec-resting")]
    check = check_positions(journal, [], exchange_orders=["aiexec-resting"])
    assert check.passed, check.detail
    assert "still resting" in check.detail


def test_a_journal_trade_with_no_order_and_no_position_is_still_a_phantom():
    """The exclusion must not hide a genuinely lost record."""
    from bybit_ai_exec.reconcile import Position

    journal = [Position("BTCUSDT", "Buy", Decimal("0.008"),
                        order_link_id="aiexec-gone")]
    check = check_positions(journal, [], exchange_orders=["aiexec-other"])
    assert not check.passed
    assert "phantom" in check.detail


def test_a_filled_position_still_reconciles_normally():
    from bybit_ai_exec.reconcile import Position

    position = Position("BTCUSDT", "Buy", Decimal("0.008"),
                        order_link_id="aiexec-filled")
    check = check_positions([position], [position], exchange_orders=[])
    assert check.passed
