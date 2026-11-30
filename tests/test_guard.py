from decimal import Decimal

import pytest

from bybit_ai_exec.guard import (
    DEFAULT_MAX_CONSECUTIVE_VIOLATIONS,
    DEFAULT_MAX_DAILY_LOSS_R,
    GuardError,
    HaltReason,
    TradeOutcome,
    evaluate,
    pre_trade_checklist,
)


def trade(r, violation=False):
    return TradeOutcome(Decimal(str(r)), violation)


def test_a_clean_day_can_continue():
    state = evaluate([trade(1), trade(-1), trade(0.5)])
    assert state.can_trade
    assert state.halt_reason is HaltReason.NONE
    assert state.total_r == Decimal("0.5")


def test_the_daily_loss_cap_halts_the_session():
    state = evaluate([trade(-1), trade(-1), trade(-1)])
    assert not state.can_trade
    assert state.halt_reason is HaltReason.DAILY_LOSS_CAP
    assert str(DEFAULT_MAX_DAILY_LOSS_R) in state.halt_detail


def test_the_loss_cap_is_inclusive_at_the_boundary():
    # Exactly -3R must halt, not -3.01R only.
    state = evaluate([trade(-3)])
    assert not state.can_trade
    assert state.halt_reason is HaltReason.DAILY_LOSS_CAP


def test_a_profit_after_losses_does_not_restore_the_cap():
    # The cap is on the day's total, so a recovery below the cap is fine.
    state = evaluate([trade(-2), trade(1)])
    assert state.can_trade
    assert state.total_r == Decimal("-1")


def test_two_consecutive_violations_halt_the_session():
    state = evaluate([trade(1), trade(0.5, True), trade(-0.2, True)])
    assert not state.can_trade
    assert state.halt_reason is HaltReason.CONSECUTIVE_VIOLATIONS


def test_a_clean_trade_resets_the_consecutive_count():
    # Two violations separated by a clean trade are not consecutive.
    state = evaluate([trade(1, True), trade(1), trade(1, True)])
    assert state.can_trade
    assert state.consecutive_violations == 1


def test_violations_are_counted_from_the_end_only():
    state = evaluate([trade(1, True), trade(1, True), trade(1)])
    assert state.consecutive_violations == 0
    assert state.violation_count == 2


def test_the_trade_count_cap_halts_the_session():
    state = evaluate([trade(0.1)] * 10)
    assert not state.can_trade
    assert state.halt_reason is HaltReason.MAX_TRADES


def test_a_manual_halt_outranks_every_other_reason():
    state = evaluate([trade(-5)], manual_halt=True, manual_reason="news")
    assert state.halt_reason is HaltReason.MANUAL
    assert state.halt_detail == "news"


def test_the_loss_cap_outranks_the_violation_cap():
    state = evaluate([trade(-3, True), trade(-0.1, True)])
    assert state.halt_reason is HaltReason.DAILY_LOSS_CAP


def test_evaluate_rejects_a_non_positive_loss_cap():
    with pytest.raises(GuardError):
        evaluate([], max_daily_loss_r=Decimal("0"))


def test_evaluate_rejects_a_violation_cap_below_one():
    with pytest.raises(GuardError):
        evaluate([], max_consecutive_violations=Decimal("0"))


def test_evaluate_rejects_a_non_outcome():
    with pytest.raises(GuardError):
        evaluate([1, 2, 3])


def test_trade_outcome_rejects_a_non_finite_r():
    with pytest.raises(GuardError):
        TradeOutcome(Decimal("NaN"))


def test_default_caps_match_the_plan():
    assert DEFAULT_MAX_DAILY_LOSS_R == Decimal("3")
    assert DEFAULT_MAX_CONSECUTIVE_VIOLATIONS == 2


def test_checklist_passes_when_every_item_passes():
    result = pre_trade_checklist(
        in_session_window=True, structure_aligned=True,
        cost_within_budget=True, post_only_entry=True,
        reduce_only_exit=True, within_daily_cap=True)
    assert result.allowed
    assert not result.failures


def test_checklist_blocks_on_any_single_failure():
    for field in ("in_session_window", "structure_aligned",
                  "cost_within_budget", "post_only_entry",
                  "reduce_only_exit", "within_daily_cap"):
        kwargs = dict(in_session_window=True, structure_aligned=True,
                      cost_within_budget=True, post_only_entry=True,
                      reduce_only_exit=True, within_daily_cap=True)
        kwargs[field] = False
        result = pre_trade_checklist(**kwargs)
        assert not result.allowed, field
        assert len(result.failures) == 1


def test_checklist_measures_the_cost_independently_of_the_assertion():
    # The caller asserts the cost is fine, but the measured value is over the
    # cap, so the trade is blocked. An asserted check is not a check.
    result = pre_trade_checklist(
        in_session_window=True, structure_aligned=True,
        cost_within_budget=True, post_only_entry=True,
        reduce_only_exit=True, within_daily_cap=True,
        cost_pct_of_risk=Decimal("0.40"))
    assert not result.allowed
    assert any(i.name == "cost_measured" for i in result.failures)


def test_checklist_accepts_a_measured_cost_within_the_cap():
    result = pre_trade_checklist(
        in_session_window=True, structure_aligned=True,
        cost_within_budget=True, post_only_entry=True,
        reduce_only_exit=True, within_daily_cap=True,
        cost_pct_of_risk=Decimal("0.10"))
    assert result.allowed


def test_checklist_rejects_a_negative_measured_cost():
    with pytest.raises(GuardError):
        pre_trade_checklist(
            in_session_window=True, structure_aligned=True,
            cost_within_budget=True, post_only_entry=True,
            reduce_only_exit=True, within_daily_cap=True,
            cost_pct_of_risk=Decimal("-0.1"))
