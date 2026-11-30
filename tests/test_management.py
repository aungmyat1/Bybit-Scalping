from decimal import Decimal

import pytest

from bybit_ai_exec.management import (
    Action,
    ManagementError,
    Position,
    breakeven_price,
    breakeven_price_exact,
    evaluate,
    evaluate_bar,
    partial_trigger_price,
    realised_r,
)


def long_position(**overrides):
    base = dict(side="Buy", entry=Decimal("91200"), stop=Decimal("91050"),
                target=Decimal("91500"), qty=Decimal("0.1"))
    base.update(overrides)
    return Position(**base)


def short_position(**overrides):
    base = dict(side="Sell", entry=Decimal("91200"), stop=Decimal("91350"),
                target=Decimal("90900"), qty=Decimal("0.1"))
    base.update(overrides)
    return Position(**base)


# -- the walkthrough's own numbers ----------------------------------------


def test_the_walkthrough_long_has_a_150_point_risk():
    assert long_position().risk == Decimal("150")


def test_the_walkthrough_long_has_a_2r_target():
    assert long_position().rr == Decimal("2")


def test_the_partial_fires_at_the_walkthrough_price():
    # Entry 91,200, risk 150, so 1:1 is 91,350.
    assert partial_trigger_price(long_position()) == Decimal("91350")


def test_the_short_partial_fires_at_the_mirror_price():
    assert partial_trigger_price(short_position()) == Decimal("91050")


def test_r_at_the_walkthrough_prices():
    position = long_position()
    assert position.r_at(Decimal("91350")) == Decimal("1")
    assert position.r_at(Decimal("91500")) == Decimal("2")
    assert position.r_at(Decimal("91050")) == Decimal("-1")


# -- breakeven ------------------------------------------------------------


def test_breakeven_covers_the_round_trip_cost():
    # A stop at entry still loses the fee, so breakeven must sit above entry.
    price = breakeven_price(long_position(), Decimal("0.0008"))
    assert price > Decimal("91200")
    assert price == Decimal("91200") * (1 + Decimal("0.0008"))


def test_breakeven_for_a_short_sits_below_entry():
    price = breakeven_price(short_position(), Decimal("0.0008"))
    assert price < Decimal("91200")


def test_breakeven_with_zero_cost_is_the_entry():
    assert breakeven_price(long_position(), Decimal("0")) == Decimal("91200")


def test_breakeven_rejects_a_negative_cost():
    with pytest.raises(ManagementError):
        breakeven_price(long_position(), Decimal("-0.001"))


# -- exact breakeven ------------------------------------------------------


def test_exact_breakeven_matches_the_worked_example():
    # 100,000 entry, 0.02% maker open, 0.055% taker exit -> 100,075.04.
    position = Position(side="Buy", entry=Decimal("100000"),
                        stop=Decimal("99200"), target=Decimal("101600"),
                        qty=Decimal("0.20"))
    price = breakeven_price_exact(position, Decimal("0.0002"),
                                  Decimal("0.00055"))
    assert round(price, 2) == Decimal("100075.04")


def test_exact_breakeven_for_a_short_sits_below_entry():
    position = Position(side="Sell", entry=Decimal("100000"),
                        stop=Decimal("100800"), target=Decimal("98400"),
                        qty=Decimal("0.20"))
    price = breakeven_price_exact(position, Decimal("0.0002"),
                                  Decimal("0.00055"))
    assert round(price, 2) == Decimal("99925.04")


def test_exact_breakeven_is_stricter_than_the_approximation():
    # The exit fee is charged on a larger notional than the entry fee, so
    # adding the two rates understates the move required to break even.
    position = long_position()
    exact = breakeven_price_exact(position, Decimal("0.0002"),
                                  Decimal("0.00055"))
    approx = breakeven_price(position, Decimal("0.00075"))
    assert exact > approx


def test_exact_breakeven_with_zero_fees_is_the_entry():
    assert breakeven_price_exact(long_position(), Decimal("0"),
                                 Decimal("0")) == Decimal("91200")


def test_exact_breakeven_rejects_negative_fees():
    with pytest.raises(ManagementError):
        breakeven_price_exact(long_position(), Decimal("-0.001"),
                              Decimal("0.00055"))


def test_exact_breakeven_rejects_an_exit_fee_of_one():
    with pytest.raises(ManagementError):
        breakeven_price_exact(long_position(), Decimal("0.0002"),
                              Decimal("1"))


def test_evaluate_uses_the_exact_breakeven_when_fees_are_given():
    position = long_position(trigger_r=Decimal("1"))
    action, _, updated = evaluate(
        position, Decimal("91350"), Decimal("0.00075"),
        entry_fee=Decimal("0.0002"), exit_fee=Decimal("0.00055"))
    assert action is Action.TAKE_PARTIAL
    assert updated.stop == breakeven_price_exact(
        position, Decimal("0.0002"), Decimal("0.00055"))


# -- evaluate -------------------------------------------------------------


def test_a_price_below_the_stop_is_stopped():
    action, _, _ = evaluate(long_position(), Decimal("91000"))
    assert action is Action.STOPPED


def test_a_price_at_the_stop_is_stopped():
    # Fail-closed: touching the stop counts as stopped.
    action, _, _ = evaluate(long_position(), Decimal("91050"))
    assert action is Action.STOPPED


def test_a_price_between_entry_and_trigger_holds():
    action, _, _ = evaluate(long_position(), Decimal("91250"))
    assert action is Action.HOLD


def test_reaching_1r_takes_the_partial_and_moves_the_stop():
    action, detail, updated = evaluate(long_position(), Decimal("91350"),
                                       Decimal("0.0008"))
    assert action is Action.TAKE_PARTIAL
    assert updated.partial_taken
    assert updated.stop_moved
    assert updated.stop > Decimal("91200")
    assert "close 50%" in detail


def test_the_remainder_is_half_the_original_size():
    _, _, updated = evaluate(long_position(), Decimal("91350"))
    assert updated.remaining_qty == Decimal("0.05")


def test_the_target_closes_the_remainder_once_the_partial_is_taken():
    _, _, updated = evaluate(long_position(), Decimal("91350"))
    action, _, _ = evaluate(updated, Decimal("91500"))
    assert action is Action.CLOSE_REMAINDER


def test_the_target_does_not_fire_before_the_partial():
    # A gap straight to target must still take the partial first, or the
    # management step is skipped entirely.
    action, _, _ = evaluate(long_position(), Decimal("91500"))
    assert action is Action.TAKE_PARTIAL


def test_the_moved_stop_protects_the_remainder():
    _, _, updated = evaluate(long_position(), Decimal("91350"),
                             Decimal("0.0008"))
    action, _, _ = evaluate(updated, Decimal("91200"))
    assert action is Action.STOPPED


def test_a_short_reaching_1r_takes_the_partial():
    action, _, updated = evaluate(short_position(), Decimal("91050"),
                                  Decimal("0.0008"))
    assert action is Action.TAKE_PARTIAL
    assert updated.stop < Decimal("91200")


def test_a_short_above_its_stop_is_stopped():
    action, _, _ = evaluate(short_position(), Decimal("91400"))
    assert action is Action.STOPPED


def test_a_contested_bar_resolves_stop_before_target():
    position = long_position()
    action, detail, _ = evaluate_bar(
        position, high=Decimal("91600"), low=Decimal("90900"),
        close=Decimal("91200"), round_trip_cost=Decimal("0.0008"))
    assert action is Action.STOPPED
    assert "precedence" in detail


def test_a_gap_straight_to_target_still_takes_the_partial():
    position = long_position()
    action, _, updated = evaluate_bar(
        position, high=Decimal("91600"), low=Decimal("91400"),
        close=Decimal("91550"), round_trip_cost=Decimal("0.0008"))
    assert action is Action.TAKE_PARTIAL
    assert updated.partial_taken
    assert updated.remaining_qty == Decimal("0.05")


def test_an_intrabar_1r_touch_takes_partial_even_if_bar_closes_below_1r():
    action, _, updated = evaluate_bar(
        long_position(), high=Decimal("91360"), low=Decimal("91210"),
        close=Decimal("91250"), round_trip_cost=Decimal("0.0008"))
    assert action is Action.TAKE_PARTIAL
    assert updated.partial_taken


def test_short_intrabar_1r_touch_takes_partial_even_if_bar_closes_above_1r():
    action, _, updated = evaluate_bar(
        short_position(), high=Decimal("91190"), low=Decimal("91040"),
        close=Decimal("91150"), round_trip_cost=Decimal("0.0008"))
    assert action is Action.TAKE_PARTIAL
    assert updated.partial_taken


def test_short_contested_bar_resolves_stop_before_target():
    position = short_position()
    action, _, _ = evaluate_bar(
        position, high=Decimal("91400"), low=Decimal("90800"),
        close=Decimal("91100"))
    assert action is Action.STOPPED


# -- realised R -----------------------------------------------------------


def test_realised_r_for_the_walkthrough_trade():
    # Partial at 1R, remainder at 2R, 0.08% round-trip on each leg.
    position = long_position()
    cost = Decimal("0.0008")
    total = realised_r(position, Decimal("91350"), Decimal("91500"), cost)
    # Each leg pays cost/stop_frac = 0.0008/0.001645 = 0.486R.
    assert total < Decimal("1.5")
    assert total > Decimal("0.5")


def test_realised_r_charges_the_cost_on_both_legs():
    position = long_position()
    free = realised_r(position, Decimal("91350"), Decimal("91500"), Decimal("0"))
    paid = realised_r(position, Decimal("91350"), Decimal("91500"),
                      Decimal("0.0008"))
    assert free > paid


def test_realised_r_with_no_cost_is_the_weighted_average():
    position = long_position()
    # 0.5 * 1R + 0.5 * 2R = 1.5R
    assert realised_r(position, Decimal("91350"), Decimal("91500"),
                      Decimal("0")) == Decimal("1.5")


# -- validation -----------------------------------------------------------


def test_a_bad_side_is_rejected():
    with pytest.raises(ManagementError, match="side"):
        Position(side="Long", entry=Decimal("1"), stop=Decimal("2"),
                 target=Decimal("3"), qty=Decimal("1"))


def test_a_zero_risk_position_is_rejected():
    with pytest.raises(ManagementError, match="stop must differ"):
        Position(side="Buy", entry=Decimal("100"), stop=Decimal("100"),
                 target=Decimal("110"), qty=Decimal("1"))


def test_a_partial_fraction_of_one_is_rejected():
    with pytest.raises(ManagementError, match="partial_fraction"):
        long_position(partial_fraction=Decimal("1"))


def test_a_non_positive_trigger_is_rejected():
    with pytest.raises(ManagementError, match="trigger_r"):
        long_position(trigger_r=Decimal("0"))
