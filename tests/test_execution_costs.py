"""Tests for measured execution costs.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-3 and defect D5.

The defect: every cost figure rested on assumed slippage. These tests assert
that a measurement is a measurement — that it needs a sample, that it reports
the fill rate separately from the slippage, and that it says when the model was
wrong in the direction that flatters a losing rule.
"""
from decimal import Decimal

import pytest

from bybit_ai_exec.execution_costs import (
    MIN_ORDERS_PER_PATH,
    CostMeasurementError,
    Fill,
    OrderType,
    compare_to_assumption,
    measure,
    measure_all,
    render,
)


def fill(**overrides):
    base = dict(
        symbol="BTCUSDT",
        order_type=OrderType.MAKER,
        intended_price=Decimal("100000"),
        fill_price=Decimal("100000"),
        qty=Decimal("0.01"),
        fee_paid=Decimal("0.20"),
    )
    base.update(overrides)
    return Fill(**base)


# -- a fill record ---------------------------------------------------------


def test_a_fill_at_the_intended_price_has_no_slippage():
    assert fill().slippage_frac == Decimal("0")


def test_a_buy_filled_higher_is_a_positive_cost():
    assert fill(fill_price=Decimal("100100")).slippage_frac == Decimal("0.001")


def test_a_buy_filled_lower_is_a_negative_cost():
    assert fill(fill_price=Decimal("99900")).slippage_frac == Decimal("-0.001")


def test_the_fee_fraction_is_fee_over_notional():
    # 0.20 on 1000 notional is 0.02%.
    assert fill().fee_frac == Decimal("0.0002")


def test_an_unfilled_order_has_no_slippage():
    assert fill(filled=False, fill_price=None).slippage_frac is None


def test_an_unfilled_order_must_not_carry_a_fill_price():
    with pytest.raises(CostMeasurementError, match="must not carry"):
        fill(filled=False, fill_price=Decimal("100000"))


def test_a_filled_order_needs_a_fill_price():
    with pytest.raises(CostMeasurementError, match="needs a fill_price"):
        fill(fill_price=None)


def test_a_fill_rejects_a_non_positive_price():
    with pytest.raises(CostMeasurementError, match="intended_price"):
        fill(intended_price=Decimal("0"))


def test_a_fill_rejects_a_non_positive_quantity():
    with pytest.raises(CostMeasurementError, match="qty"):
        fill(qty=Decimal("0"))


def test_a_fill_rejects_a_negative_fee():
    with pytest.raises(CostMeasurementError, match="fee_paid"):
        fill(fee_paid=Decimal("-1"))


def test_a_fill_requires_a_symbol():
    with pytest.raises(CostMeasurementError, match="symbol"):
        fill(symbol="")


# -- measuring a path ------------------------------------------------------


def test_an_empty_path_is_reported_not_raised():
    measurement = measure([])
    assert measurement.orders == 0
    assert measurement.slippage_p50 is None
    assert not measurement.usable


def test_the_fill_rate_is_filled_over_orders():
    fills = [fill()] * 3 + [fill(filled=False, fill_price=None)]
    measurement = measure(fills)
    assert measurement.orders == 4
    assert measurement.filled == 3
    assert measurement.fill_rate == Decimal("0.75")


def test_slippage_is_measured_only_over_filled_orders():
    # An unfilled order has no fill price. Treating its absence as zero
    # slippage would understate the cost of the path that matters.
    fills = [fill(fill_price=Decimal("100100"))] + \
            [fill(filled=False, fill_price=None)] * 9
    measurement = measure(fills)
    assert measurement.slippage_p50 == Decimal("0.001")


def test_the_percentiles_are_nearest_rank():
    fills = [fill(fill_price=Decimal("100000") + Decimal(i) * 10)
             for i in range(1, 11)]
    measurement = measure(fills)
    assert measurement.slippage_p50 is not None
    assert measurement.slippage_p90 is not None
    assert measurement.slippage_p90 >= measurement.slippage_p50


def test_the_measurement_is_not_usable_below_the_sample_floor():
    measurement = measure([fill()] * (MIN_ORDERS_PER_PATH - 1))
    assert not measurement.usable
    assert "floor" in measurement.describe()


def test_the_measurement_is_usable_at_the_sample_floor():
    measurement = measure([fill()] * MIN_ORDERS_PER_PATH)
    assert measurement.usable


def test_measuring_one_path_filters_the_other():
    fills = [fill(order_type=OrderType.MAKER),
             fill(order_type=OrderType.TAKER)]
    assert measure(fills, OrderType.MAKER).orders == 1
    assert measure(fills, OrderType.TAKER).orders == 1


def test_measure_all_reports_both_paths():
    fills = [fill(order_type=OrderType.MAKER),
             fill(order_type=OrderType.TAKER)]
    both = measure_all(fills)
    assert both[OrderType.MAKER].orders == 1
    assert both[OrderType.TAKER].orders == 1


# -- the hash a diff cites -------------------------------------------------


def test_the_hash_is_stable_for_the_same_measurement():
    fills = [fill()] * 60
    assert measure(fills).sha256() == measure(fills).sha256()


def test_the_hash_changes_when_the_measurement_changes():
    a = measure([fill()] * 60)
    b = measure([fill(fill_price=Decimal("100100"))] * 60)
    assert a.sha256() != b.sha256()


def test_the_hash_is_sixty_four_hex_characters():
    digest = measure([fill()] * 60).sha256()
    assert len(digest) == 64
    assert all(c in "0123456789abcdef" for c in digest)


# -- comparing to the assumption -------------------------------------------


def test_a_model_that_understates_slippage_is_named():
    # The direction that makes a losing rule look viable.
    measurement = measure([fill(fill_price=Decimal("100300"))] * 60)
    ratio, verdict = compare_to_assumption(measurement, Decimal("0.0010"))
    assert ratio == Decimal("3")
    assert "understates" in verdict


def test_a_model_that_overstates_slippage_is_named():
    measurement = measure([fill(fill_price=Decimal("100010"))] * 60)
    ratio, verdict = compare_to_assumption(measurement, Decimal("0.0010"))
    assert ratio == Decimal("0.1")
    assert "overstates" in verdict


def test_a_model_within_two_times_is_accepted():
    measurement = measure([fill(fill_price=Decimal("100100"))] * 60)
    _ratio, verdict = compare_to_assumption(measurement, Decimal("0.0010"))
    assert "within 2x" in verdict


def test_comparing_without_fills_says_so():
    ratio, verdict = compare_to_assumption(measure([]), Decimal("0.0010"))
    assert ratio is None
    assert "no fills" in verdict


def test_comparing_rejects_a_non_positive_assumption():
    with pytest.raises(CostMeasurementError):
        compare_to_assumption(measure([fill()]), Decimal("0"))


# -- rendering -------------------------------------------------------------


def test_the_report_names_both_paths_and_the_floor():
    text = render(list(measure_all([fill()]).values()))
    assert "maker" in text
    assert "taker" in text
    assert "Usable" in text


def test_the_report_states_what_it_does_not_measure():
    text = render([measure([fill()])])
    assert "Demo fills are not mainnet liquidity" in text
    assert "missed maker fill is not a random loss" in text


def test_the_report_includes_the_assumption_comparison():
    measurement = measure([fill(fill_price=Decimal("100300"))] * 60)
    text = render([measurement],
                  {"market slippage": compare_to_assumption(
                      measurement, Decimal("0.0010"))})
    assert "understates" in text


def test_zero_measured_slippage_does_not_divide_by_zero():
    # A limit order that filled at its own price has zero measured slippage.
    # That is a real outcome, and the reciprocal of the ratio must not be taken.
    measurement = measure([fill()] * 60)
    ratio, verdict = compare_to_assumption(measurement, Decimal("0.0010"))
    assert ratio == Decimal("0")
    assert "zero" in verdict
    assert "fill that never happened" in verdict


# -- a fill with no intended price -----------------------------------------


def test_a_market_fill_has_no_intended_price_and_no_slippage():
    # Bybit's `orderPrice` for a market close is the position's entry price,
    # not an intended exit price. Using it as one produced a 10x "slippage"
    # reading that was entirely an artefact of the field's meaning.
    market = fill(intended_price=None, order_type=OrderType.TAKER)
    assert market.slippage_frac is None
    assert market.fee_frac == Decimal("0.0002")


def test_a_fill_without_an_intended_price_still_measures_its_fee():
    measurement = measure([fill(intended_price=None,
                                order_type=OrderType.TAKER)] * 60)
    assert measurement.orders == 60
    assert measurement.fee_frac is not None
    assert measurement.slippage_p50 is None


def test_no_intended_price_is_not_the_same_as_zero_slippage():
    # Zero means the fill was at the intended price. None means the question
    # cannot be asked. Collapsing them would report a market order as free.
    at_price = measure([fill()] * 60)
    no_price = measure([fill(intended_price=None)] * 60)
    assert at_price.slippage_p50 == Decimal("0")
    assert no_price.slippage_p50 is None


# -- per-symbol measurement ------------------------------------------------


def test_a_fee_tier_is_measured_per_symbol():
    # Averaging across symbols is meaningless: a symbol with a zero-fee record
    # drags the average down and reports a fee the account never paid. The
    # first run of this measurement averaged BTCUSDT at 0.0605% with XAUUSDT
    # records at 0% and reported 0.0167%.
    from bybit_ai_exec.execution_costs import measure_by_symbol

    fills = ([fill(symbol="BTCUSDT", fee_paid=Decimal("0.60"))] * 10
             + [fill(symbol="XAUUSDT", fee_paid=Decimal("0"))] * 10)
    grouped = measure_by_symbol(fills)
    assert grouped["BTCUSDT"][OrderType.MAKER].fee_frac == Decimal("0.0006")
    assert grouped["XAUUSDT"][OrderType.MAKER].fee_frac == Decimal("0")


def test_the_per_symbol_report_names_each_symbol():
    from bybit_ai_exec.execution_costs import measure_by_symbol

    fills = [fill(symbol="BTCUSDT"), fill(symbol="ETHUSDT")]
    text = render([measure([fill()])], by_symbol=measure_by_symbol(fills))
    assert "BTCUSDT" in text
    assert "ETHUSDT" in text
    assert "By symbol" in text


# -- the fee comparison is computed, not described -------------------------


def test_a_measured_fee_above_the_default_is_named_as_understating_cost():
    # The direction matters and is easy to get backwards. A commit message in
    # this project's history claimed the measured fees were below the defaults
    # when both were above, which is the unsafe direction to be wrong in.
    from bybit_ai_exec.execution_costs import compare_to_default

    measurement = measure([fill(fee_paid=Decimal("0.22"))] * 60)
    ratio, verdict = compare_to_default(measurement, Decimal("0.0002"))
    assert ratio == Decimal("1.1")
    assert "UNDERSTATES" in verdict
    assert "unsafe" in verdict


def test_a_measured_fee_below_the_default_is_named_as_conservative():
    from bybit_ai_exec.execution_costs import compare_to_default

    measurement = measure([fill(fee_paid=Decimal("0.10"))] * 60)
    ratio, verdict = compare_to_default(measurement, Decimal("0.0002"))
    assert ratio == Decimal("0.5")
    assert "overstates" in verdict
    assert "conservative" in verdict


def test_a_matching_fee_says_so():
    from bybit_ai_exec.execution_costs import compare_to_default

    measurement = measure([fill(fee_paid=Decimal("0.20"))] * 60)
    _ratio, verdict = compare_to_default(measurement, Decimal("0.0002"))
    assert "matches" in verdict


def test_comparing_a_fee_without_fills_says_so():
    from bybit_ai_exec.execution_costs import compare_to_default

    ratio, verdict = compare_to_default(measure([]), Decimal("0.0002"))
    assert ratio is None
    assert "no fills" in verdict


def test_the_report_states_the_measured_direction():
    from bybit_ai_exec.execution_costs import compare_to_default

    measurement = measure([fill(fee_paid=Decimal("0.22"))] * 60)
    text = render([measurement],
                  fee_defaults={"BTCUSDT maker": compare_to_default(
                      measurement, Decimal("0.0002"))})
    assert "UNDERSTATES" in text
    assert "No default was changed" in text
