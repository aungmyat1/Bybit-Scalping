"""Tests for the ticket-to-CONFIRM path.

The gate is the last thing between a candidate and an order, so every test here
asserts a refusal. A gate that can be talked around is not a gate.
"""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.account import AccountLimits
from bybit_ai_exec.ticket import (
    Review,
    Ticket,
    TicketError,
    build_plan,
    confirm,
    plan_fingerprint,
    review,
    round_to_step,
    size_ticket,
)

CREATED = datetime(2026, 12, 1, 7, 0, tzinfo=timezone.utc)


def limits(**overrides):
    base = dict(
        expected_uid="557736168",
        allowed_symbols=("BTCUSDT",),
        max_order_usdt=Decimal("1000"),
        max_order_qty=Decimal("0.01"),
        max_open_positions=3,
        max_daily_loss_usdt=Decimal("30"),
    )
    base.update(overrides)
    return AccountLimits(**base)


def ticket(**overrides):
    base = dict(
        symbol="BTCUSDT", category="linear", side="Buy",
        entry=Decimal("108927"), stop=Decimal("107601"),
        target=Decimal("111579"),
        spec_sha256="eda017999da05b80f120d07ac865c44eba091e9f0ee64f64e7cac75400ab6a99",
        session_id="sess-1")
    base.update(overrides)
    return Ticket(**base)


# -- Ticket validation ----------------------------------------------------


def test_a_buy_ticket_needs_stop_below_entry_below_target():
    with pytest.raises(TicketError, match="stop < entry < target"):
        ticket(stop=Decimal("109000"))


def test_a_sell_ticket_needs_target_below_entry_below_stop():
    with pytest.raises(TicketError, match="target < entry < stop"):
        ticket(side="Sell", stop=Decimal("107601"), target=Decimal("111579"))


def test_a_ticket_requires_a_spec_hash():
    # A ticket that cannot be attributed to its rules cannot be audited.
    with pytest.raises(TicketError, match="spec_sha256"):
        ticket(spec_sha256="")


def test_a_ticket_rejects_an_unknown_side():
    with pytest.raises(TicketError, match="side"):
        ticket(side="Long")


def test_ticket_rr_is_computed_from_the_prices():
    assert ticket().rr == Decimal("2")


# -- sizing ---------------------------------------------------------------


def test_size_is_derived_from_the_risk_budget():
    # 0.5% of 984.39 over a 1326 stop is 0.00371 BTC.
    qty = size_ticket(ticket(), equity=Decimal("984.39"),
                      risk_frac=Decimal("0.005"), limits=limits())
    assert round(qty, 6) == Decimal("0.003712")


def test_size_is_refused_when_it_breaches_the_quantity_cap():
    with pytest.raises(TicketError, match="QTY_TOO_LARGE"):
        size_ticket(ticket(), equity=Decimal("984.39"),
                    risk_frac=Decimal("0.005"),
                    limits=limits(max_order_qty=Decimal("0.001")))


def test_size_is_refused_when_it_breaches_the_notional_cap():
    with pytest.raises(TicketError, match="ORDER_TOO_LARGE"):
        size_ticket(ticket(), equity=Decimal("984.39"),
                    risk_frac=Decimal("0.005"),
                    limits=limits(max_order_usdt=Decimal("100")))


def test_size_rejects_a_non_positive_equity():
    with pytest.raises(TicketError):
        size_ticket(ticket(), equity=Decimal("0"),
                    risk_frac=Decimal("0.005"), limits=limits())


# -- quantity step --------------------------------------------------------


def test_round_to_step_rounds_down():
    # Rounding up would exceed the risk budget, and the budget is the
    # constraint that must not be violated.
    assert round_to_step(Decimal("0.0064583"), Decimal("0.001")) == Decimal("0.006")


def test_round_to_step_is_exact_when_already_a_multiple():
    assert round_to_step(Decimal("0.007"), Decimal("0.001")) == Decimal("0.007")


def test_round_to_step_returns_zero_below_one_step():
    assert round_to_step(Decimal("0.0004"), Decimal("0.001")) == Decimal("0")


def test_round_to_step_rejects_a_non_positive_step():
    with pytest.raises(TicketError):
        round_to_step(Decimal("1"), Decimal("0"))


def test_size_is_rounded_to_the_instrument_step():
    qty = size_ticket(ticket(), equity=Decimal("984.39"),
                      risk_frac=Decimal("0.005"), limits=limits(),
                      qty_step=Decimal("0.001"))
    assert qty == Decimal("0.003")


def test_size_refuses_when_the_budget_is_below_one_step():
    with pytest.raises(TicketError, match="smaller than one quantity step"):
        size_ticket(ticket(), equity=Decimal("1"),
                    risk_frac=Decimal("0.0001"), limits=limits(),
                    qty_step=Decimal("0.001"))


# -- plan -----------------------------------------------------------------


def test_build_plan_carries_the_ticket_prices():
    plan = build_plan(ticket(), equity=Decimal("984.39"),
                      risk_frac=Decimal("0.005"), limits=limits(),
                      created_utc=CREATED)
    assert plan.symbol == "BTCUSDT"
    assert plan.side == "Buy"
    assert Decimal(plan.price) == Decimal("108927")
    assert Decimal(plan.stop) == Decimal("107601")
    assert Decimal(plan.target) == Decimal("111579")


def test_build_plan_rejects_a_naive_timestamp():
    with pytest.raises(TicketError, match="timezone-aware"):
        build_plan(ticket(), equity=Decimal("984.39"),
                   risk_frac=Decimal("0.005"), limits=limits(),
                   created_utc=datetime(2026, 12, 1, 7, 0))


def test_the_fingerprint_changes_when_a_price_changes():
    a = build_plan(ticket(), equity=Decimal("984.39"),
                   risk_frac=Decimal("0.005"), limits=limits(),
                   created_utc=CREATED)
    b = build_plan(ticket(stop=Decimal("107700")), equity=Decimal("984.39"),
                   risk_frac=Decimal("0.005"), limits=limits(),
                   created_utc=CREATED)
    assert plan_fingerprint(a) != plan_fingerprint(b)


def test_the_fingerprint_ignores_the_timestamp():
    a = build_plan(ticket(), equity=Decimal("984.39"),
                   risk_frac=Decimal("0.005"), limits=limits(),
                   created_utc=CREATED)
    b = build_plan(ticket(), equity=Decimal("984.39"),
                   risk_frac=Decimal("0.005"), limits=limits(),
                   created_utc=datetime(2026, 12, 2, 7, 0, tzinfo=timezone.utc))
    assert plan_fingerprint(a) == plan_fingerprint(b)


# -- review ---------------------------------------------------------------


def test_review_renders_the_card_and_pins_the_fingerprint():
    plan = build_plan(ticket(), equity=Decimal("984.39"),
                      risk_frac=Decimal("0.005"), limits=limits(),
                      created_utc=CREATED)
    result = review(plan)
    assert "BTCUSDT" in result.card
    assert result.fingerprint == plan_fingerprint(plan)
    assert result.notional > 0


def test_a_dry_run_card_says_so():
    plan = build_plan(ticket(), equity=Decimal("984.39"),
                      risk_frac=Decimal("0.005"), limits=limits(),
                      created_utc=CREATED)
    assert "DRY RUN" in review(plan, dry_run=True).card
    assert "DRY RUN" not in review(plan, dry_run=False).card


# -- confirm --------------------------------------------------------------


def _reviewed(dry_run=True):
    plan = build_plan(ticket(), equity=Decimal("984.39"),
                      risk_frac=Decimal("0.005"), limits=limits(),
                      created_utc=CREATED)
    return plan, review(plan, dry_run=dry_run)


def test_confirm_accepts_the_literal_string():
    plan, shown = _reviewed(dry_run=False)
    returned, submitted = confirm(plan, shown, "CONFIRM", dry_run=False)
    assert returned is plan
    assert submitted is True


@pytest.mark.parametrize("word", ["confirm", "CONFIRM ", "yes", "true", "", "CONFIRMED"])
def test_confirm_refuses_anything_but_the_literal_string(word):
    plan, shown = _reviewed(dry_run=False)
    with pytest.raises(TicketError, match="exactly"):
        confirm(plan, shown, word, dry_run=False)


def test_confirm_refuses_a_non_string():
    plan, shown = _reviewed(dry_run=False)
    with pytest.raises(TicketError, match="exactly"):
        confirm(plan, shown, True, dry_run=False)


def test_confirm_refuses_a_plan_that_changed_after_review():
    # This is the failure the gate exists to prevent.
    plan, shown = _reviewed(dry_run=False)
    tampered = build_plan(ticket(stop=Decimal("107700")),
                          equity=Decimal("984.39"),
                          risk_frac=Decimal("0.005"), limits=limits(),
                          created_utc=CREATED)
    with pytest.raises(TicketError, match="changed after it was reviewed"):
        confirm(tampered, shown, "CONFIRM", dry_run=False)


def test_dry_run_never_reports_a_submission():
    plan, shown = _reviewed(dry_run=True)
    _, submitted = confirm(plan, shown, "CONFIRM", dry_run=True)
    assert submitted is False


def test_dry_run_on_the_review_also_blocks_submission():
    # Either flag being set must be enough; a caller that forgets one still
    # cannot submit.
    plan, shown = _reviewed(dry_run=True)
    _, submitted = confirm(plan, shown, "CONFIRM", dry_run=False)
    assert submitted is False


def test_confirm_rejects_a_non_review():
    plan, _ = _reviewed()
    with pytest.raises(TicketError, match="Review"):
        confirm(plan, "not a review", "CONFIRM")
