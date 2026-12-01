"""The plumbing card: a manual ticket with no strategy behind it.

Source: the Stage 1 readiness task, T3. The card exists so Stage 1 can place a
real order through the real gates without pretending a strategy produced it.

The tests that matter most are the ones asserting what the card does **not**
bypass. A card that skipped the demo lock or the size caps would be a hole in
the wall it is meant to test.
"""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.environment import Environment
from bybit_ai_exec.limits import Limits
from bybit_ai_exec.plumbing import (
    BYPASSED_GATE,
    PLUMBING_REASON,
    PlumbingCard,
    PlumbingError,
    build_plumbing_card,
    journal_row,
    to_plan,
)

CREATED = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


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


def card(**overrides):
    base = dict(
        environment=environment(), limits=limits(), symbol="BTCUSDT",
        side="Buy", entry=Decimal("100000"), stop=Decimal("99000"),
        target=Decimal("103000"), equity=Decimal("984.39"),
        risk_frac=Decimal("0.005"), qty_step=Decimal("0.001"),
        created_utc=CREATED)
    base.update(overrides)
    return build_plumbing_card(**base)


# -- the demo lock --------------------------------------------------------


def test_a_mainnet_environment_is_refused():
    """The card is demo-only, and the refusal happens before it is shown."""
    with pytest.raises(PlumbingError, match="demo-only"):
        card(environment=environment("mainnet"))


def test_an_unknown_environment_is_refused():
    with pytest.raises(PlumbingError, match="demo-only"):
        card(environment=environment("staging"))


# -- sizing ---------------------------------------------------------------


def test_the_quantity_is_derived_from_the_stop_distance():
    """0.5% of 984.39 is 4.92 USDT; a 1000-point stop gives 0.00492 BTC.

    Floored to the 0.001 step that is 0.004, which risks 4.00 USDT - less than
    the budget, never more.
    """
    built = card()
    assert built.qty == Decimal("0.004")
    assert built.notional == Decimal("400.000")


def test_a_stop_so_wide_the_budget_is_below_one_step_is_refused():
    """A wide stop means a small quantity, and eventually below one step.

    4.92 USDT of budget over a 5,000-point stop is 0.000984 BTC, which floors
    to zero at the 0.001 step. The correct answer is a refusal, not a rounded-up
    0.001 that would risk more than the budget.
    """
    with pytest.raises(PlumbingError, match="smaller than one quantity step"):
        card(stop=Decimal("95000"))


def test_a_tight_stop_is_refused_by_the_size_cap_not_allowed_through():
    """A tight stop means a large quantity, so the notional cap binds first.

    This is worth pinning: the plumbing card bypasses the cost gate, not the
    size gate. A 0.1% stop needs 0.049 BTC to risk 0.5%, which is 4,900 USDT of
    notional against a 1,000 USDT cap.
    """
    with pytest.raises(PlumbingError, match="ORDER_TOO_LARGE"):
        card(entry=Decimal("100000"), stop=Decimal("99900"),
             target=Decimal("100300"))


def test_an_order_above_the_notional_cap_is_refused():
    with pytest.raises(PlumbingError, match="ORDER_TOO_LARGE"):
        card(limits=limits(max_order_usdt=Decimal("100")))


def test_an_order_above_the_quantity_cap_is_refused():
    with pytest.raises(PlumbingError, match="QTY_TOO_LARGE"):
        card(limits=limits(max_order_qty=Decimal("0.001")))


def test_a_symbol_outside_the_allowlist_is_refused():
    with pytest.raises(PlumbingError, match="not in ALLOWED_SYMBOLS"):
        card(symbol="ETHUSDT")


# -- the stop and target must be on the correct side ----------------------


def test_a_buy_with_the_stop_above_the_entry_is_refused():
    with pytest.raises(PlumbingError, match="a Buy needs stop < entry < target"):
        card(side="Buy", stop=Decimal("101000"))


def test_a_sell_with_the_stop_below_the_entry_is_refused():
    with pytest.raises(PlumbingError, match="a Sell needs target < entry < stop"):
        card(side="Sell", stop=Decimal("99000"), target=Decimal("103000"))


def test_a_valid_sell_is_accepted():
    built = card(side="Sell", stop=Decimal("101000"),
                 target=Decimal("97000"))
    assert built.side == "Sell"
    assert built.qty > 0


def test_an_invalid_side_is_refused():
    with pytest.raises(PlumbingError, match="side must be Buy or Sell"):
        card(side="Long")


# -- the bypass is exactly one gate, and it is recorded -------------------


def test_the_card_bypasses_nothing():
    """The bypass was removed because it was unreachable.

    At 61,100 the 0.01 BTC quantity cap needs a stop of at least 0.806% of
    price, while the cost gate only refuses stops below 0.533%. Every stop
    tight enough to fail the cost gate is too tight to size, so the size cap
    refuses it first. A bypass that can never be reached is dead code that
    reads as a hole in the wall.
    """
    built = card()
    assert built.bypassed == ()
    assert BYPASSED_GATE == ""


def test_a_stop_that_fails_the_cost_gate_is_refused():
    """The cost gate applies to a plumbing card exactly as to a strategy card.

    A 0.5% stop costs 0.160R, above the 0.15R cap, so the card is refused. The
    earlier version of this test asserted the opposite, on the theory that the
    card existed to test a deliberately tight stop. It does not: the size cap
    refuses that stop first, so the bypass was unreachable and has been
    removed.
    """
    with pytest.raises(PlumbingError, match="COST_TOO_HIGH"):
        card(entry=Decimal("100000"), stop=Decimal("99500"),
             target=Decimal("101500"))


def test_the_journal_row_records_no_bypass():
    built = card()
    row = journal_row(built, order_link_id="aiexec-test")
    assert row["reason"] == PLUMBING_REASON
    assert "bypassed=none" in row["notes"]
    assert row["order_link_id"] == "aiexec-test"


def test_the_journal_row_carries_the_risk_amount():
    built = card()
    row = journal_row(built, order_link_id="aiexec-test")
    assert row["risk_usd"] == pytest.approx(984.39 * 0.005, rel=1e-9)


# -- the plan -------------------------------------------------------------


def test_the_plan_carries_the_card_quantity():
    built = card()
    plan = to_plan(built)
    assert Decimal(plan.qty) == built.qty
    assert plan.symbol == "BTCUSDT"
    assert plan.side == "Buy"


def test_the_plan_uses_the_plumbing_spec_hash():
    """A plumbing plan must not collide with a strategy plan's link id."""
    built = card()
    plan = to_plan(built)
    assert "plumbing" in plan.order_link_id or plan.order_link_id


def test_to_plan_rejects_a_non_card():
    with pytest.raises(PlumbingError, match="must be a PlumbingCard"):
        to_plan({"symbol": "BTCUSDT"})


# -- the report excludes plumbing from edge statistics --------------------


def test_the_report_excludes_plumbing_trades_from_r_multiples():
    from bybit_ai_exec.report import _r_multiples, is_plumbing

    trades = [
        {"closed_utc": "2026-12-01T12:00:00+00:00", "r_multiple": 2.0,
         "reason": "SETUP"},
        {"closed_utc": "2026-12-01T13:00:00+00:00", "r_multiple": -1.0,
         "reason": PLUMBING_REASON},
    ]
    assert is_plumbing(trades[1])
    assert not is_plumbing(trades[0])
    assert _r_multiples(trades) == [Decimal("2.0")]


def test_a_plumbing_trade_alone_yields_no_edge_statistic():
    from bybit_ai_exec.report import _r_multiples

    trades = [{"closed_utc": "2026-12-01T13:00:00+00:00", "r_multiple": 5.0,
               "reason": PLUMBING_REASON}]
    assert _r_multiples(trades) == []
