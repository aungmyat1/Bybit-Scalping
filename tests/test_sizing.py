from decimal import Decimal

import pytest

from bybit_ai_exec.limits import DEFAULT_MAX_LEVERAGE
from bybit_ai_exec.sizing import (
    SizingError,
    assert_leverage,
    margin_utilisation,
    notional,
    required_margin,
    risk_based_qty,
    round_to_step,
    size_position,
    stop_out_distance,
)

# Worked examples from the source document, so the arithmetic is checked
# against the numbers it actually published rather than against itself.


def test_notional_matches_the_document_01_lot_at_80000():
    # 0.1 lot x 1 BTC x 80,000 = 8,000
    assert notional(Decimal("0.1"), Decimal("80000")) == Decimal("8000.0")


def test_required_margin_at_1_100_matches_the_document():
    # 8,000 / 100 = 80
    assert required_margin(Decimal("0.1"), Decimal("80000"), Decimal("100")) \
        == Decimal("80.0")


def test_required_margin_at_1_500_matches_the_document():
    # 8,000 / 500 = 16
    assert required_margin(Decimal("0.1"), Decimal("80000"), Decimal("500")) \
        == Decimal("16.0")


def test_margin_utilisation_matches_the_document():
    # 80 of 200 = 40%
    util = margin_utilisation(Decimal("0.1"), Decimal("80000"), Decimal("100"),
                              Decimal("200"))
    assert util == Decimal("0.4")


def test_leverage_does_not_change_risk():
    # The document's central point: same size, same stop, same loss, whatever
    # the leverage.
    entry, stop, qty = Decimal("80000"), Decimal("79000"), Decimal("0.1")
    loss = qty * abs(entry - stop)
    assert loss == Decimal("100.0")
    for lev in ("100", "500"):
        assert required_margin(qty, entry, Decimal(lev)) in (
            Decimal("80.0"), Decimal("16.0"))


def test_risk_based_qty_matches_the_document_1pct_of_200():
    # 1% of 200 is 2.00; a 200-wide stop gives 0.01 lots.
    qty = risk_based_qty(Decimal("200"), Decimal("0.01"),
                         Decimal("80000"), Decimal("79800"))
    assert qty == Decimal("0.01")


def test_risk_based_qty_matches_the_document_2pct_of_200():
    # 2% of 200 is 4.00; a 400-wide stop gives 0.01 lots.
    qty = risk_based_qty(Decimal("200"), Decimal("0.02"),
                         Decimal("80000"), Decimal("79600"))
    assert qty == Decimal("0.01")


def test_risk_based_qty_is_none_for_a_zero_distance_stop():
    assert risk_based_qty(Decimal("200"), Decimal("0.01"),
                          Decimal("80000"), Decimal("80000")) is None


def test_risk_based_qty_rejects_an_out_of_range_risk_pct():
    with pytest.raises(SizingError):
        risk_based_qty(Decimal("200"), Decimal("0"), Decimal("80000"),
                       Decimal("79000"))
    with pytest.raises(SizingError):
        risk_based_qty(Decimal("200"), Decimal("1"), Decimal("80000"),
                       Decimal("79000"))


def test_round_to_step_floors_and_never_rounds_up():
    assert round_to_step(Decimal("0.019"), Decimal("0.01")) == Decimal("0.01")
    assert round_to_step(Decimal("0.009"), Decimal("0.01")) == Decimal("0")


def test_round_to_step_rejects_a_non_positive_step():
    with pytest.raises(SizingError):
        round_to_step(Decimal("0.01"), Decimal("0"))


def test_stop_out_distance_matches_the_document_01_lot():
    # 200 equity, 0.1 BTC exposure -> 2,000 of adverse move exhausts equity.
    # The document says $1,100-$1,300 after margin is locked, which is the same
    # arithmetic once required margin is subtracted.
    assert stop_out_distance(Decimal("200"), Decimal("0.1")) == Decimal("2000")


def test_stop_out_distance_subtracts_maintenance_margin():
    assert stop_out_distance(Decimal("200"), Decimal("0.1"),
                             maintenance_margin=Decimal("80")) \
        == Decimal("1200")


def test_stop_out_distance_is_zero_when_equity_is_exhausted():
    assert stop_out_distance(Decimal("100"), Decimal("0.1"),
                             maintenance_margin=Decimal("100")) == Decimal("0")


def test_size_position_accepts_a_placeable_trade():
    verdict = size_position(Decimal("200"), Decimal("80000"),
                            Decimal("79800"), Decimal("100"),
                            step=Decimal("0.01"))
    assert verdict.allowed
    assert verdict.qty == Decimal("0.01")
    assert verdict.risk_amount == Decimal("2.00")


def test_size_position_rejects_a_size_below_the_exchange_step():
    # 1% of 200 is 2.00; a 4,000-wide stop needs 0.0005 lots, below 0.01.
    verdict = size_position(Decimal("200"), Decimal("80000"),
                            Decimal("76000"), Decimal("100"),
                            step=Decimal("0.01"))
    assert not verdict.allowed
    assert "SIZE_BELOW_STEP" in verdict.reason


def test_size_position_rejects_a_size_below_min_order_qty():
    verdict = size_position(Decimal("200"), Decimal("80000"),
                            Decimal("79800"), Decimal("100"),
                            step=Decimal("0.01"), min_qty=Decimal("0.1"))
    assert not verdict.allowed
    assert "SIZE_BELOW_MIN" in verdict.reason


def test_size_position_rejects_a_notional_below_the_minimum():
    verdict = size_position(Decimal("200"), Decimal("80000"),
                            Decimal("79800"), Decimal("100"),
                            step=Decimal("0.01"), min_notional=Decimal("1000"))
    assert not verdict.allowed
    assert "NOTIONAL_BELOW_MIN" in verdict.reason


def test_size_position_rejects_excessive_margin_utilisation():
    # 0.1 lots at 1:100 locks 80 of 200, which is 40% and above the 30% cap.
    verdict = size_position(Decimal("200"), Decimal("80000"),
                            Decimal("79000"), Decimal("100"),
                            risk_pct=Decimal("0.5"), step=Decimal("0.01"))
    assert not verdict.allowed
    assert "MARGIN_TOO_HIGH" in verdict.reason


def test_size_position_rejects_a_stop_beyond_the_stop_out_distance():
    # A hand-proposed 0.5 BTC on 200 equity: free equity covers only 400 of
    # adverse move, so a 1,000-wide stop is a liquidation, not a stop. The
    # utilisation cap is raised so the stop-out check is the one that fires.
    verdict = size_position(Decimal("200"), Decimal("80000"),
                            Decimal("79000"), Decimal("500"),
                            qty=Decimal("0.5"),
                            max_utilisation=Decimal("1"))
    assert not verdict.allowed
    assert "STOP_BEYOND_STOP_OUT" in verdict.reason


def test_risk_derived_size_can_never_breach_the_stop_out_check():
    # With qty = equity * risk_pct / d, stop_out = d / risk_pct > d for any
    # risk_pct < 1, so the guard is unreachable on the derived path. This is a
    # property of the arithmetic, not a coincidence.
    for pct in ("0.01", "0.02", "0.05", "0.5"):
        verdict = size_position(Decimal("200"), Decimal("80000"),
                                Decimal("79000"), Decimal("100"),
                                risk_pct=Decimal(pct))
        assert "STOP_BEYOND_STOP_OUT" not in verdict.reason


def test_size_position_accepts_a_hand_proposed_size_that_fits():
    verdict = size_position(Decimal("200"), Decimal("80000"),
                            Decimal("79800"), Decimal("100"),
                            qty=Decimal("0.01"))
    assert verdict.allowed
    assert verdict.risk_amount == Decimal("2.00")


def test_size_position_raises_on_a_zero_distance_stop():
    with pytest.raises(SizingError):
        size_position(Decimal("200"), Decimal("80000"), Decimal("80000"),
                      Decimal("100"))


def test_size_position_rejects_non_positive_equity():
    with pytest.raises(SizingError):
        size_position(Decimal("0"), Decimal("80000"), Decimal("79000"),
                      Decimal("100"))


def test_leverage_above_the_isolated_cap_is_refused():
    # The one check that survived from the deleted risk/engine.py. It lives in
    # sizing because leverage is margin arithmetic, and because two risk
    # modules with disagreeing constants is how a limit gets changed in the
    # wrong file.
    assert assert_leverage(10) == Decimal("10")
    assert assert_leverage(1) == Decimal("1")
    with pytest.raises(SizingError, match="exceeds"):
        assert_leverage(11)
    with pytest.raises(SizingError, match="positive"):
        assert_leverage(0)
    with pytest.raises(SizingError, match="positive"):
        assert_leverage(-3)


def test_the_leverage_cap_comes_from_the_limits_module():
    # Not redefined here: a second definition is how the two risk modules
    # drifted apart in the first place.
    assert DEFAULT_MAX_LEVERAGE == Decimal("10")


# -- Step rounding against the live instrument filters ---------------------
#
# These are the real Bybit linear filters, read from
# /v5/market/instruments-info on demo. They are pinned here because a change to
# them changes whether a strategy is tradeable at all, which is not something
# that should be discovered at order time.

BTC_STEP = Decimal("0.001")
ETH_STEP = Decimal("0.01")
SOL_STEP = Decimal("0.1")


def test_round_to_step_never_rounds_up():
    """Rounding up would risk more than the budget, which is the unsafe side."""
    assert round_to_step(Decimal("0.00082"), BTC_STEP) == Decimal("0.000")
    assert round_to_step(Decimal("0.0019"), BTC_STEP) == Decimal("0.001")
    assert round_to_step(Decimal("0.021494"), ETH_STEP) == Decimal("0.02")


def test_a_budget_below_one_step_floors_to_zero_rather_than_over_risking():
    """The BTCUSDT case on a 984 USDT account at 0.5% risk.

    One step at a 9.792% stop risks 6.00 USDT. A 0.5% budget on 984.39 USDT is
    4.92 USDT, which is less than one step, so the correct answer is zero and a
    refusal, not a rounded-up 0.001 that risks 1.22x the budget.
    """
    equity = Decimal("984.388855")
    price = Decimal("61276.30")
    stop = price * (1 - Decimal("0.09792"))
    verdict = size_position(equity, price, stop, leverage=Decimal("1"),
                            risk_pct=Decimal("0.005"), step=BTC_STEP)
    assert verdict.qty == 0
    assert not verdict.allowed
    assert "SIZE_BELOW_STEP" in verdict.reason


def test_the_same_budget_is_tradeable_once_equity_clears_the_step():
    """The threshold is arithmetic: 6.00 USDT of step risk / 0.005 = 1,200."""
    price = Decimal("61276.30")
    stop = price * (1 - Decimal("0.09792"))
    verdict = size_position(Decimal("1200.04"), price, stop,
                            leverage=Decimal("1"),
                            risk_pct=Decimal("0.005"), step=BTC_STEP)
    assert verdict.qty == Decimal("0.001")
    assert verdict.allowed


def test_flooring_keeps_realised_risk_at_or_below_the_budget():
    """Flooring can only under-risk, never over-risk."""
    for equity, price, stop_frac, step in (
            (Decimal("984.388855"), Decimal("1710.71"), Decimal("0.13386"),
             ETH_STEP),
            (Decimal("984.388855"), Decimal("73.64"), Decimal("0.17567"),
             SOL_STEP),
            (Decimal("5000"), Decimal("61276.30"), Decimal("0.09792"),
             BTC_STEP)):
        stop = price * (1 - stop_frac)
        verdict = size_position(equity, price, stop, leverage=Decimal("1"),
                                risk_pct=Decimal("0.005"), step=step)
        assert verdict.allowed
        assert verdict.risk_amount <= equity * Decimal("0.005")
