"""Tests for the account identity and order-size guards.

These guards exist because the project could previously run against any
account, on any symbol, at any size. Each test asserts a refusal, because the
value of a guard is entirely in what it stops.
"""
from decimal import Decimal

import pytest

from bybit_ai_exec.account import (
    AccountError,
    AccountLimits,
    check_open_positions,
    check_order_size,
    check_symbol,
    daily_loss_limit_r,
    effective_max_notional,
    verify_account,
)

ENV = {
    "BYBIT_EXPECTED_DEMO_UID": "557736168",
    "ALLOWED_SYMBOLS": "BTCUSDT,ETHUSDT,SOLUSDT",
    "MAX_ORDER_USDT": "500",
    "MAX_ORDER_QTY_BTC": "0.001",
    "MAX_OPEN_POSITIONS": "3",
    "MAX_DAILY_LOSS_USDT": "100.0",
    "DRY_RUN": "true",
}


def limits(**overrides):
    base = dict(
        expected_uid="557736168",
        allowed_symbols=("BTCUSDT", "ETHUSDT", "SOLUSDT"),
        max_order_usdt=Decimal("500"),
        max_order_qty=Decimal("0.001"),
        max_open_positions=3,
        max_daily_loss_usdt=Decimal("100"),
    )
    base.update(overrides)
    return AccountLimits(**base)


# -- from_env -------------------------------------------------------------


def test_from_env_reads_every_limit():
    parsed = AccountLimits.from_env(ENV)
    assert parsed.expected_uid == "557736168"
    assert parsed.allowed_symbols == ("BTCUSDT", "ETHUSDT", "SOLUSDT")
    assert parsed.max_order_usdt == Decimal("500")
    assert parsed.max_order_qty == Decimal("0.001")
    assert parsed.max_open_positions == 3
    assert parsed.max_daily_loss_usdt == Decimal("100.0")
    assert parsed.dry_run is True


def test_from_env_accepts_the_alternate_uid_name():
    env = dict(ENV)
    env.pop("BYBIT_EXPECTED_DEMO_UID")
    env["EXPECTED_DEMO_UID"] = "557736168"
    assert AccountLimits.from_env(env).expected_uid == "557736168"


def test_from_env_refuses_without_a_uid_pin():
    env = dict(ENV)
    env.pop("BYBIT_EXPECTED_DEMO_UID")
    with pytest.raises(AccountError, match="account identity pin"):
        AccountLimits.from_env(env)


def test_from_env_refuses_without_a_symbol_allowlist():
    env = dict(ENV)
    env.pop("ALLOWED_SYMBOLS")
    with pytest.raises(AccountError, match="symbol allowlist"):
        AccountLimits.from_env(env)


@pytest.mark.parametrize("name", ["MAX_ORDER_USDT", "MAX_ORDER_QTY_BTC",
                                  "MAX_DAILY_LOSS_USDT"])
def test_from_env_refuses_to_guess_a_missing_limit(name):
    # These three have no defensible default: any number would be a guess about
    # how much money is at risk.
    env = dict(ENV)
    env.pop(name)
    with pytest.raises(AccountError, match="refusing to guess"):
        AccountLimits.from_env(env)


def test_a_missing_position_cap_falls_back_to_the_stricter_default():
    # The two old risk modules disagreed (1 position vs 3). The plan's rule is
    # to default to the stricter of the pair, so a missing declaration means 1,
    # not "unlimited" and not the looser 3.
    env = dict(ENV)
    env.pop("MAX_OPEN_POSITIONS")
    assert AccountLimits.from_env(env).max_open_positions == 1


def test_an_explicit_position_cap_wins_over_the_default():
    # The owner's declaration is a decision; a default is not.
    assert AccountLimits.from_env(ENV).max_open_positions == 3


def test_from_env_strips_quotes():
    env = dict(ENV)
    env["BYBIT_EXPECTED_DEMO_UID"] = '"557736168"'
    assert AccountLimits.from_env(env).expected_uid == "557736168"


# -- AccountLimits validation --------------------------------------------


def test_limits_reject_an_empty_uid():
    with pytest.raises(AccountError, match="expected_uid"):
        limits(expected_uid="")


def test_limits_reject_an_empty_allowlist():
    with pytest.raises(AccountError, match="allowed_symbols"):
        limits(allowed_symbols=())


def test_limits_reject_a_non_positive_cap():
    with pytest.raises(AccountError, match="must be positive"):
        limits(max_order_usdt=Decimal("0"))


def test_limits_reject_a_zero_position_cap():
    with pytest.raises(AccountError, match="at least 1"):
        limits(max_open_positions=0)


def test_limits_normalise_symbols_to_upper_case():
    assert limits(allowed_symbols=("btcusdt",)).allowed_symbols == ("BTCUSDT",)


# -- verify_account -------------------------------------------------------


def test_verify_account_accepts_the_pinned_uid():
    assert verify_account(limits(), actual_uid="557736168")


def test_verify_account_rejects_a_different_uid():
    # Every subsequent risk decision would be computed against the wrong
    # equity, so this is not recoverable.
    with pytest.raises(AccountError, match="wrong account"):
        verify_account(limits(), actual_uid="999999999")


def test_verify_account_rejects_a_missing_uid():
    with pytest.raises(AccountError, match="did not report a UID"):
        verify_account(limits(), actual_uid="")


# -- check_symbol ---------------------------------------------------------


def test_check_symbol_accepts_a_listed_symbol():
    assert check_symbol(limits(), "BTCUSDT")


def test_check_symbol_is_case_insensitive():
    assert check_symbol(limits(), "btcusdt")


def test_check_symbol_rejects_an_unlisted_symbol():
    with pytest.raises(AccountError, match="not in ALLOWED_SYMBOLS"):
        check_symbol(limits(), "DOGEUSDT")


# -- check_order_size -----------------------------------------------------


def test_order_size_accepts_an_order_inside_both_caps():
    verdict = check_order_size(limits(), price=Decimal("100000"),
                               qty=Decimal("0.001"))
    assert verdict.allowed
    assert verdict.notional == Decimal("100")


def test_order_size_rejects_a_notional_above_the_cap():
    verdict = check_order_size(limits(), price=Decimal("100000"),
                               qty=Decimal("0.01"))
    assert not verdict.allowed
    assert "ORDER_TOO_LARGE" in verdict.reason


def test_order_size_rejects_a_quantity_above_the_cap():
    # A cheap asset can pass the notional cap and still breach the qty cap.
    verdict = check_order_size(limits(), price=Decimal("1"),
                               qty=Decimal("0.002"))
    assert not verdict.allowed
    assert "QTY_TOO_LARGE" in verdict.reason


def test_order_size_rejects_a_non_positive_price():
    with pytest.raises(AccountError):
        check_order_size(limits(), price=Decimal("0"), qty=Decimal("0.001"))


def test_order_size_rejects_a_non_positive_qty():
    with pytest.raises(AccountError):
        check_order_size(limits(), price=Decimal("100"), qty=Decimal("0"))


# -- check_open_positions -------------------------------------------------


def test_open_positions_accepts_below_the_cap():
    assert check_open_positions(limits(), open_count=2).allowed


def test_open_positions_rejects_at_the_cap():
    verdict = check_open_positions(limits(), open_count=3)
    assert not verdict.allowed
    assert "MAX_POSITIONS" in verdict.reason


def test_open_positions_rejects_a_negative_count():
    with pytest.raises(AccountError):
        check_open_positions(limits(), open_count=-1)


# -- daily_loss_limit_r ---------------------------------------------------


def test_daily_loss_limit_converts_usdt_to_r():
    # 100 USDT on 10,000 equity is 1% of equity. At 1% risk that is 1R.
    assert daily_loss_limit_r(limits(), equity=Decimal("10000"),
                              risk_frac=Decimal("0.01")) == Decimal("1")


def test_daily_loss_limit_scales_with_the_risk_fraction():
    # The same USDT cap is more R when each R is smaller.
    tight = daily_loss_limit_r(limits(), equity=Decimal("10000"),
                               risk_frac=Decimal("0.005"))
    loose = daily_loss_limit_r(limits(), equity=Decimal("10000"),
                               risk_frac=Decimal("0.01"))
    assert tight == loose * 2


def test_daily_loss_limit_rejects_non_positive_equity():
    with pytest.raises(AccountError):
        daily_loss_limit_r(limits(), equity=Decimal("0"),
                           risk_frac=Decimal("0.01"))


def test_daily_loss_limit_rejects_a_non_positive_risk():
    with pytest.raises(AccountError):
        daily_loss_limit_r(limits(), equity=Decimal("10000"),
                           risk_frac=Decimal("0"))


# -- effective_max_notional ----------------------------------------------


def test_effective_max_notional_reports_the_binding_cap():
    # 0.001 BTC at 93,000 is 93 USDT, far below the 500 USDT notional cap.
    info = effective_max_notional(limits(), price=Decimal("93000"))
    assert info["binding"] == "MAX_ORDER_QTY_BTC"
    assert info["max_notional"] == Decimal("93.000")
    assert info["by_notional"] == Decimal("500")


def test_effective_max_notional_reports_the_notional_cap_when_it_binds():
    # At 1,000,000 per BTC the quantity cap implies 1,000 USDT, above 500.
    info = effective_max_notional(limits(), price=Decimal("1000000"))
    assert info["binding"] == "MAX_ORDER_USDT"
    assert info["max_notional"] == Decimal("500")


def test_effective_max_notional_rejects_a_non_positive_price():
    with pytest.raises(AccountError):
        effective_max_notional(limits(), price=Decimal("0"))
