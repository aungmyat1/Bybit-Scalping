"""Cost model tests. Ported from aungmyat1/simple-smc-ag-trading-bot tests/test_forex_cost.py."""
from decimal import Decimal

import pytest

from bybit_ai_exec.costs import (
    CostError,
    check_spread_gate,
    check_stop_viability,
    cost_in_r,
    evaluate,
    fee_in_r,
    min_gross_move,
    min_viable_stop,
    net_ev_r,
    round_trip_cost,
    round_trip_fee,
)


def test_maker_round_trip_is_two_maker_fees():
    assert round_trip_fee(True, True) == Decimal("0.0004")


def test_taker_round_trip_is_two_taker_fees():
    assert round_trip_fee(False, False) == Decimal("0.0011")


def test_mixed_round_trip():
    assert round_trip_fee(True, False) == Decimal("0.00075")


def test_round_trip_cost_adds_slippage_both_sides():
    # maker in (0.0002 + 0.0002 slip) + taker out (0.00055 + 0.0010 slip)
    assert round_trip_cost(True, False) == Decimal("0.00195")


def test_maker_round_trip_cost_is_cheaper_than_taker():
    assert round_trip_cost(True, False) < round_trip_cost(False, False)


def test_cost_in_r_does_not_clamp_a_tight_stop():
    # A 0.01% stop is the case where cost is largest. Clamping it to a floor
    # would report a smaller cost than the trade really has, so the unclamped
    # value is the honest one.
    tight = cost_in_r(100, 99.99, Decimal("0.0004"))
    assert tight == fee_in_r(100, 99.99, Decimal("0.0004"))
    assert tight == pytest.approx(Decimal("4.0"))


def test_cost_in_r_matches_fee_in_r_above_the_floor():
    assert cost_in_r(100, 99.7, Decimal("0.0004")) == fee_in_r(100, 99.7, Decimal("0.0004"))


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


def test_evaluate_marks_maker_entry_as_an_upper_bound():
    maker = evaluate(100, 99.7, reward_r=2, win_prob=Decimal("0.55"))
    taker = evaluate(100, 99.7, reward_r=2, win_prob=Decimal("0.55"),
                     entry_is_maker=False)
    assert maker.maker_upper_bound is True
    assert taker.maker_upper_bound is False


def test_evaluate_rejects_negative_net_ev():
    # Wide stop keeps the fee small, but a poor win rate still fails net EV.
    verdict = evaluate(100, 99, reward_r=1, win_prob=Decimal("0.3"))
    assert verdict.passed is False
    assert verdict.reason.startswith("NET_EV")


def test_evaluate_passes_a_viable_scalp():
    # 1.5% stop keeps the round-trip cost near 0.13R, under the 0.15R floor.
    verdict = evaluate(100, 98.5, reward_r=2, win_prob=Decimal("0.55"))
    assert verdict.passed is True
    assert verdict.reason == "ok"


def test_taker_entry_costs_more_than_maker():
    maker = evaluate(100, 98.5, reward_r=2, win_prob=Decimal("0.55"))
    taker = evaluate(100, 98.5, reward_r=2, win_prob=Decimal("0.55"),
                     entry_is_maker=False)
    assert taker.fee_r > maker.fee_r


def test_spread_gate_allows_a_tight_book():
    verdict = check_spread_gate(bid=61490, ask=61500, sl_distance=150)
    assert verdict.allowed is True
    assert verdict.reason == "ok"
    assert verdict.spread == Decimal("10")


def test_spread_gate_blocks_a_wide_book():
    # 20-point spread on a 100-point stop is 20% of R, above the 15% gate.
    verdict = check_spread_gate(bid=61490, ask=61510, sl_distance=100)
    assert verdict.allowed is False
    assert verdict.reason == "spread_too_wide"
    assert verdict.spread_pct_of_sl == Decimal("20")


def test_spread_gate_rejects_crossed_book():
    verdict = check_spread_gate(bid=61510, ask=61490, sl_distance=100)
    assert verdict.allowed is False
    assert verdict.reason == "invalid_book"


def test_spread_gate_rejects_zero_stop_distance():
    verdict = check_spread_gate(bid=61490, ask=61500, sl_distance=0)
    assert verdict.allowed is False
    assert verdict.reason == "invalid_sl_distance"


def test_min_viable_stop_is_derived_from_the_cost_cap():
    # cost_R = c/s, so s >= c/cap. With c=0.0031 and cap=0.15 -> 2.067%.
    assert min_viable_stop(Decimal("0.0031")) == pytest.approx(
        Decimal("0.020667"), abs=Decimal("0.000001"))


def test_min_viable_stop_rejects_a_non_positive_cap():
    with pytest.raises(CostError):
        min_viable_stop(Decimal("0.0031"), Decimal("0"))


def test_check_stop_viability_rejects_a_tight_stop():
    # A 0.05% stop against a 0.31% round-trip is 3.1R of cost.
    verdict = check_stop_viability(Decimal("90000"), Decimal("89955"),
                                   Decimal("0.0031"))
    assert not verdict.allowed
    assert "STOP_TOO_TIGHT" in verdict.reason
    assert verdict.cost_r == pytest.approx(Decimal("6.2"), abs=Decimal("0.01"))


def test_check_stop_viability_accepts_a_wide_stop():
    # A 2.5% stop against a 0.31% round-trip is 0.124R of cost.
    verdict = check_stop_viability(Decimal("90000"), Decimal("87750"),
                                   Decimal("0.0031"))
    assert verdict.allowed
    assert verdict.cost_r < Decimal("0.15")


def test_check_stop_viability_is_fail_closed_at_the_boundary():
    # A stop a hair tighter than the required width must be rejected, because
    # the cost in R is then above the cap.
    rt = Decimal("0.0031")
    required = min_viable_stop(rt)
    entry = Decimal("100")
    stop = entry * (1 - required * Decimal("0.99"))
    verdict = check_stop_viability(entry, stop, rt)
    assert not verdict.allowed
    assert verdict.cost_r > Decimal("0.15")


def test_check_stop_viability_rejects_identical_prices():
    with pytest.raises(CostError):
        check_stop_viability(Decimal("100"), Decimal("100"), Decimal("0.0031"))


def test_cost_in_r_is_not_clamped_at_a_tight_stop():
    # The audit found the clamp made a tight stop report a SMALLER cost than it
    # has. A 0.048% stop against a 0.310% round-trip is 6.46R, not 3.10R.
    entry = Decimal("90000")
    stop = entry * (1 - Decimal("0.00048"))
    rt = Decimal("0.0031")
    assert cost_in_r(entry, stop, rt) == pytest.approx(
        Decimal("6.4583"), abs=Decimal("0.001"))


def test_cost_in_r_equals_fee_in_r_for_every_stop_width():
    rt = Decimal("0.0031")
    for frac in ("0.0001", "0.00048", "0.001", "0.01", "0.05"):
        entry = Decimal("90000")
        stop = entry * (1 - Decimal(frac))
        assert cost_in_r(entry, stop, rt) == fee_in_r(entry, stop, rt)
