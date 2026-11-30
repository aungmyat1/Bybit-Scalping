"""Cost model tests. Ported from aungmyat1/simple-smc-ag-trading-bot tests/test_forex_cost.py."""
from decimal import Decimal

import pytest

from bybit_ai_exec.costs import (
    CostError,
    evaluate,
    fee_in_r,
    min_gross_move,
    net_ev_r,
    round_trip_fee,
)


def test_maker_round_trip_is_two_maker_fees():
    assert round_trip_fee(True, True) == Decimal("0.0004")


def test_taker_round_trip_is_two_taker_fees():
    assert round_trip_fee(False, False) == Decimal("0.0011")


def test_mixed_round_trip():
    assert round_trip_fee(True, False) == Decimal("0.00075")


def test_fee_in_r_scales_with_stop_distance():
    tight = fee_in_r(100, 99.9, Decimal("0.0004"))
    wide = fee_in_r(100, 99.0, Decimal("0.0004"))
    assert tight > wide
    assert tight == pytest.approx(Decimal("0.4"))


def test_fee_in_r_rejects_zero_stop_distance():
    with pytest.raises(CostError):
        fee_in_r(100, 100, Decimal("0.0004"))


def test_net_ev_r_subtracts_costs():
    ev = net_ev_r(Decimal("0.5"), Decimal("2"), Decimal("0.1"))
    assert ev == Decimal("0.4")


def test_net_ev_r_rejects_probability_out_of_range():
    with pytest.raises(CostError):
        net_ev_r(Decimal("1.5"), Decimal("2"), Decimal("0.1"))


def test_min_gross_move_is_three_times_round_trip():
    assert min_gross_move(Decimal("0.0004")) == Decimal("0.0012")


def test_evaluate_rejects_stop_too_tight_for_fee():
    # 0.01% stop on a 0.04% round trip => 4R of fee, far above the 0.15R floor.
    verdict = evaluate(100, 99.99, reward_r=2, win_prob=Decimal("0.6"))
    assert verdict.passed is False
    assert verdict.reason.startswith("FEE_FLOOR")


def test_evaluate_rejects_negative_net_ev():
    # Wide stop keeps the fee small, but a poor win rate still fails net EV.
    verdict = evaluate(100, 99, reward_r=1, win_prob=Decimal("0.3"))
    assert verdict.passed is False
    assert verdict.reason.startswith("NET_EV")


def test_evaluate_passes_a_viable_scalp():
    verdict = evaluate(100, 99.7, reward_r=2, win_prob=Decimal("0.55"))
    assert verdict.passed is True
    assert verdict.reason == "ok"


def test_taker_entry_costs_more_than_maker():
    maker = evaluate(100, 99.7, reward_r=2, win_prob=Decimal("0.55"))
    taker = evaluate(100, 99.7, reward_r=2, win_prob=Decimal("0.55"),
                     entry_is_maker=False)
    assert taker.fee_r > maker.fee_r
