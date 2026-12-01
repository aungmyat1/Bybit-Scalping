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
    for name in ("README.md", "docs/OBJECTIVE.md", "docs/TWO_STAGE_STATUS.md"):
        text = (root / name).read_text(encoding="utf-8").lower()
        for phrase in required:
            assert phrase in text, f"{name} does not say {phrase!r}"


def test_the_cost_docs_record_the_fee_direction_correctly():
    """Measured fees are ABOVE the defaults, so the model understates cost.

    The earlier commit message said "below", which is the unsafe direction. The
    correction is recorded in COSTS.md and must not drift back.
    """
    root = Path(__file__).resolve().parents[1]
    text = (root / "docs" / "COSTS.md").read_text(encoding="utf-8")
    low = text.lower()
    assert "0.0220%" in text and "0.0605%" in text
    assert "understates" in low
    assert "below the vip0 defaults" in low, (
        "the correction must name the original error so it cannot recur")
