from decimal import Decimal

import pytest

from bybit_ai_exec.exposure import (
    DEFAULT_GROUP_RISK_CAP,
    DEFAULT_TOTAL_RISK_CAP,
    Exposure,
    ExposureError,
    check,
    group_of,
    net_direction,
)


def exp(symbol, risk, side="Buy"):
    return Exposure(symbol, Decimal(str(risk)), side)


def test_btc_and_eth_share_a_group():
    assert group_of("BTCUSDT") == group_of("ETHUSDT") == "crypto_major"


def test_an_unknown_symbol_gets_its_own_group():
    assert group_of("EURUSD") == "unclassified:EURUSD"


def test_a_single_position_inside_the_cap_is_allowed():
    verdict = check(exp("BTCUSDT", "0.01"))
    assert verdict.allowed
    assert verdict.group == "crypto_major"


def test_three_correlated_positions_stack_into_one_bet():
    # The failure the source warns about: each is 1%, but together they are 3%
    # on the same direction, above the 2% group cap.
    existing = [exp("BTCUSDT", "0.01"), exp("ETHUSDT", "0.01")]
    verdict = check(exp("SOLUSDT", "0.01"), existing)
    assert not verdict.allowed
    assert "GROUP_CAP" in verdict.reason
    assert "one bet" in verdict.reason


def test_two_correlated_positions_inside_the_group_cap_are_allowed():
    verdict = check(exp("ETHUSDT", "0.01"), [exp("BTCUSDT", "0.01")])
    assert verdict.allowed
    assert verdict.group_risk == Decimal("0.02")


def test_the_group_cap_is_inclusive_at_the_boundary():
    verdict = check(exp("ETHUSDT", "0.01"), [exp("BTCUSDT", "0.01")])
    assert verdict.allowed


def test_a_hair_over_the_group_cap_is_rejected():
    verdict = check(exp("ETHUSDT", "0.0101"), [exp("BTCUSDT", "0.01")])
    assert not verdict.allowed


def test_uncorrelated_symbols_are_capped_only_by_the_total():
    # 1.5% + 2.0% = 3.5%, above the 3% total cap, while each group is fine.
    existing = [exp("BTCUSDT", "0.015")]
    verdict = check(exp("EURUSD", "0.02"), existing)
    assert not verdict.allowed
    assert "TOTAL_CAP" in verdict.reason


def test_the_group_cap_is_checked_before_the_total_cap():
    # Both would breach; the group cap is the more specific reason.
    existing = [exp("BTCUSDT", "0.02")]
    verdict = check(exp("ETHUSDT", "0.02"), existing)
    assert "GROUP_CAP" in verdict.reason


def test_custom_caps_are_honoured():
    verdict = check(exp("BTCUSDT", "0.05"), group_cap=Decimal("0.10"),
                    total_cap=Decimal("0.20"))
    assert verdict.allowed


def test_custom_groups_are_honoured():
    groups = {"BTCUSDT": "btc", "ETHUSDT": "eth"}
    verdict = check(exp("ETHUSDT", "0.015"), [exp("BTCUSDT", "0.015")],
                    groups=groups)
    assert verdict.allowed


def test_a_non_positive_cap_is_rejected():
    with pytest.raises(ExposureError, match="caps must be positive"):
        check(exp("BTCUSDT", "0.01"), group_cap=Decimal("0"))


def test_a_negative_risk_is_rejected():
    with pytest.raises(ExposureError, match="risk_frac"):
        Exposure("BTCUSDT", Decimal("-0.01"))


def test_a_bad_side_is_rejected():
    with pytest.raises(ExposureError, match="side"):
        Exposure("BTCUSDT", Decimal("0.01"), "Long")


def test_check_rejects_a_non_exposure():
    with pytest.raises(ExposureError, match="proposed must be an Exposure"):
        check("BTCUSDT")


def test_net_direction_separates_long_and_short():
    existing = [exp("BTCUSDT", "0.01", "Buy"), exp("ETHUSDT", "0.005", "Sell")]
    net = net_direction(existing)
    assert net["crypto_major"] == (Decimal("0.01"), Decimal("0.005"))


def test_the_default_caps_match_the_source():
    # 2% per correlated group, 3% total.
    assert DEFAULT_GROUP_RISK_CAP == Decimal("0.02")
    assert DEFAULT_TOTAL_RISK_CAP == Decimal("0.03")
