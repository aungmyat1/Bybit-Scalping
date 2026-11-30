from decimal import Decimal

import pytest

from bybit_ai_exec.execution import (
    CHASE_REJECTION_LIMIT,
    LAST_PRICE,
    MARK_PRICE,
    POST_ONLY,
    EntryStyle,
    ExecutionError,
    ExitStyle,
    chase_is_safe,
    plan_entry,
    plan_stalled_exit,
    plan_stop,
    plan_target,
    plan_trailing,
    round_to_tick,
    trailing_from_percent,
)


def test_zero_urgency_uses_a_static_post_only_entry():
    plan = plan_entry(Decimal("0"))
    assert plan.style is EntryStyle.STATIC_POST_ONLY
    assert plan.time_in_force == POST_ONLY
    assert plan.is_maker


def test_drift_below_the_maker_saving_stays_static():
    # 0.02% drift is below the 0.035% maker saving, so chasing loses money.
    plan = plan_entry(Decimal("0.0002"))
    assert plan.style is EntryStyle.STATIC_POST_ONLY
    assert plan.is_maker


def test_drift_above_the_maker_saving_with_precision_uses_a_conditional():
    plan = plan_entry(Decimal("0.001"), price_precision_matters=True)
    assert plan.style is EntryStyle.CONDITIONAL
    assert not plan.is_maker


def test_drift_above_the_maker_saving_without_precision_chases():
    plan = plan_entry(Decimal("0.001"), price_precision_matters=False,
                      max_chase_ticks=3)
    assert plan.style is EntryStyle.CHASE_LIMIT
    assert plan.is_maker
    assert plan.max_chase_ticks == 3


def test_plan_entry_rejects_negative_urgency():
    with pytest.raises(ExecutionError):
        plan_entry(Decimal("-0.001"))


def test_stop_is_a_market_order_on_mark_price():
    plan = plan_stop()
    assert plan.style is ExitStyle.MARKET
    assert not plan.is_maker
    assert plan.trigger_by == MARK_PRICE


def test_target_rests_as_a_maker_on_last_price():
    plan = plan_target(resting=True)
    assert plan.style is ExitStyle.REDUCE_ONLY_LIMIT
    assert plan.is_maker
    assert plan.trigger_by == LAST_PRICE


def test_target_can_be_a_market_order():
    plan = plan_target(resting=False)
    assert plan.style is ExitStyle.MARKET
    assert not plan.is_maker


def test_stalled_exit_is_a_maker_chase():
    plan = plan_stalled_exit(violent=False)
    assert plan.style is ExitStyle.CHASE_LIMIT
    assert plan.is_maker


def test_violent_exit_is_a_market_order():
    # A PostOnly exit can be cancelled after the rejection limit, leaving the
    # position open, so a violent move must pay the taker fee.
    plan = plan_stalled_exit(violent=True)
    assert plan.style is ExitStyle.MARKET
    assert not plan.is_maker
    assert str(CHASE_REJECTION_LIMIT) in plan.reason


def test_trailing_uses_a_usdt_distance_not_a_percentage():
    plan = plan_trailing(Decimal("90000"), Decimal("150"))
    assert plan.distance == Decimal("150")
    assert plan.trigger_by == MARK_PRICE


def test_trailing_from_percent_converts_to_usdt():
    # 0.15% of 90,000 is 135 USDT.
    assert trailing_from_percent(Decimal("90000"), Decimal("0.0015")) \
        == Decimal("135.000")


def test_trailing_rejects_a_non_positive_distance():
    with pytest.raises(ExecutionError):
        plan_trailing(Decimal("90000"), Decimal("0"))


def test_trailing_rejects_an_unknown_trigger():
    with pytest.raises(ExecutionError):
        plan_trailing(Decimal("90000"), Decimal("150"), trigger_by="MidPrice")


def test_trailing_accepts_an_activation_price():
    plan = plan_trailing(Decimal("90000"), Decimal("150"),
                         active_price=Decimal("90450"))
    assert plan.active_price == Decimal("90450")


def test_round_to_tick_rounds_half_up():
    assert round_to_tick(Decimal("90000.4"), Decimal("0.5")) == Decimal("90000.5")
    assert round_to_tick(Decimal("90000.2"), Decimal("0.5")) == Decimal("90000.0")


def test_chase_is_safe_within_ten_percent_of_the_stop():
    # 3 ticks of 0.5 is 1.5, against a 100-wide stop: safe.
    assert chase_is_safe(3, Decimal("0.5"), Decimal("90000"), Decimal("100"))


def test_chase_is_unsafe_beyond_ten_percent_of_the_stop():
    # 3 ticks of 5 is 15, against a 100-wide stop: 15% of risk surrendered.
    assert not chase_is_safe(3, Decimal("5"), Decimal("90000"), Decimal("100"))


def test_chase_is_safe_rejects_a_non_positive_stop():
    with pytest.raises(ExecutionError):
        chase_is_safe(3, Decimal("0.5"), Decimal("90000"), Decimal("0"))
