"""Tests for the R2 conformance harness.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-6 and defect D7.

The defect: R2 was claimed on the strength of a run that produced tickets, but
nothing recomputed those tickets from the same bars. These tests assert that a
ticket is re-derived and compared, that a mismatch is caught, and that a ticket
which cannot be checked is reported as such rather than counted as agreement.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.conformance import (
    MIN_TICKETS,
    Comparison,
    ConformanceError,
    ConformanceResult,
    RecordedTicket,
    Verdict,
    check,
    compare_ticket,
    render,
)
from bybit_ai_exec.strategy.opening_range_fade import (
    Bar,
    ScanResult,
    Setup,
    finalise,
)
from bybit_ai_exec.scan import Decision, ReasonCode

START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def bars(count=10):
    out = []
    for i in range(count):
        stamp = START + timedelta(minutes=15 * i)
        p = Decimal("100") + Decimal(i)
        out.append(Bar(stamp, p, p + 1, p - 1, p))
    return out


def ticket(**overrides):
    base = dict(
        symbol="BTCUSDT",
        side="Buy",
        entry=Decimal("100"),
        stop=Decimal("99"),
        target=Decimal("102"),
        decided_utc=START,
    )
    base.update(overrides)
    return RecordedTicket(**base)


def rule_returning(setup):
    """A rule that returns the given setup, through the real finalise gate.

    Building a TICKET ScanResult directly raises, because the guard requires
    `finalise()` to be the only path to a ticket. Using the real gate here means
    the fixture cannot construct a state the production code forbids.
    """
    def _rule(_bars):
        if setup is None:
            return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP, "none")
        return finalise(setup)
    return _rule


def setup(**overrides):
    base = dict(side="Buy", entry=Decimal("100"), stop=Decimal("99"),
                target=Decimal("102"), sweep_extreme=Decimal("99"),
                range_high=Decimal("101"), range_low=Decimal("99"),
                bars_to_reversal=1)
    base.update(overrides)
    return Setup(**base)


# -- a ticket record -------------------------------------------------------


def test_a_ticket_requires_a_symbol():
    with pytest.raises(ConformanceError, match="symbol"):
        ticket(symbol="")


def test_a_ticket_requires_a_valid_side():
    with pytest.raises(ConformanceError, match="side"):
        ticket(side="Long")


def test_a_ticket_requires_a_timezone_aware_instant():
    with pytest.raises(ConformanceError, match="timezone-aware"):
        ticket(decided_utc=datetime(2026, 1, 1))


# -- comparison ------------------------------------------------------------


def test_an_identical_setup_agrees():
    comparison = compare_ticket(ticket(), bars(), rule_returning(setup()))
    assert comparison.verdict is Verdict.AGREE
    assert comparison.agreed


def test_a_different_side_disagrees():
    comparison = compare_ticket(ticket(), bars(),
                                rule_returning(setup(side="Sell")))
    assert comparison.verdict is Verdict.DISAGREE
    assert "side" in comparison.detail


def test_a_different_entry_disagrees():
    comparison = compare_ticket(ticket(), bars(),
                                rule_returning(setup(entry=Decimal("100.5"))))
    assert comparison.verdict is Verdict.DISAGREE
    assert "entry" in comparison.detail


def test_a_different_stop_disagrees():
    comparison = compare_ticket(ticket(), bars(),
                                rule_returning(setup(stop=Decimal("98"))))
    assert comparison.verdict is Verdict.DISAGREE
    assert "stop" in comparison.detail


def test_a_different_target_disagrees():
    comparison = compare_ticket(ticket(), bars(),
                                rule_returning(setup(target=Decimal("103"))))
    assert comparison.verdict is Verdict.DISAGREE
    assert "target" in comparison.detail


def test_a_price_within_one_tick_agrees():
    # A rule that rounds to the tick and a journal that stored the rounded
    # value must agree at that precision.
    comparison = compare_ticket(
        ticket(), bars(), rule_returning(setup(entry=Decimal("100.4"))),
        tick=Decimal("0.5"))
    assert comparison.verdict is Verdict.AGREE


def test_a_price_beyond_one_tick_disagrees():
    comparison = compare_ticket(
        ticket(), bars(), rule_returning(setup(entry=Decimal("100.6"))),
        tick=Decimal("0.5"))
    assert comparison.verdict is Verdict.DISAGREE


def test_a_ticket_with_no_matching_bar_is_reported_not_agreed():
    # A ticket that cannot be checked must never count as agreement.
    comparison = compare_ticket(
        ticket(decided_utc=START + timedelta(days=30)), bars(),
        rule_returning(setup()))
    assert comparison.verdict is Verdict.NO_BAR
    assert not comparison.agreed


def test_a_rule_that_produces_no_setup_disagrees():
    comparison = compare_ticket(ticket(), bars(), rule_returning(None))
    assert comparison.verdict is Verdict.DISAGREE
    assert "no setup" in comparison.detail


def test_a_rule_that_raises_is_reported_as_no_rule():
    def _boom(_bars):
        raise RuntimeError("kaboom")

    comparison = compare_ticket(ticket(), bars(), _boom)
    assert comparison.verdict is Verdict.NO_RULE
    assert "kaboom" in comparison.detail


def test_the_rule_sees_only_bars_up_to_the_decision():
    # Point-in-time: a rule that could see the future would agree with any
    # ticket, which would make the check worthless.
    seen = {}

    def _rule(context):
        seen["last"] = context[-1].open_utc
        return finalise(setup())

    compare_ticket(ticket(decided_utc=START + timedelta(minutes=30)),
                   bars(), _rule)
    assert seen["last"] == START + timedelta(minutes=30)


# -- the run ---------------------------------------------------------------


def test_a_run_of_twenty_agreements_meets_r2():
    tickets = [ticket(decided_utc=START + timedelta(minutes=15 * i))
               for i in range(MIN_TICKETS)]
    result = check(tickets, bars(MIN_TICKETS + 1),
                   lambda _t: rule_returning(setup()))
    assert result.total == MIN_TICKETS
    assert result.agreed == MIN_TICKETS
    assert result.meets_r2


def test_nineteen_agreements_do_not_meet_r2():
    tickets = [ticket(decided_utc=START + timedelta(minutes=15 * i))
               for i in range(MIN_TICKETS - 1)]
    result = check(tickets, bars(MIN_TICKETS + 1),
                   lambda _t: rule_returning(setup()))
    assert not result.meets_r2


def test_one_disagreement_fails_r2():
    # 100% agreement is the gate, not 95%.
    tickets = [ticket(decided_utc=START + timedelta(minutes=15 * i))
               for i in range(MIN_TICKETS)]
    calls = {"n": 0}

    def _rule(_bars):
        calls["n"] += 1
        if calls["n"] == 5:
            return finalise(setup(entry=Decimal("999")))
        return finalise(setup())

    result = check(tickets, bars(MIN_TICKETS + 1), lambda _t: _rule)
    assert result.agreed == MIN_TICKETS - 1
    assert not result.meets_r2
    assert len(result.disagreements()) == 1


def test_an_unresolvable_rule_is_not_a_silent_skip():
    def _rule_for(_ticket):
        raise KeyError("unknown strategy")

    result = check([ticket()], bars(), _rule_for)
    assert result.total == 1
    assert result.by_verdict()["no_rule"] == 1
    assert not result.meets_r2


def test_an_empty_run_does_not_meet_r2():
    result = check([], bars(), lambda _t: rule_returning(setup()))
    assert result.total == 0
    assert result.agreement is None
    assert not result.meets_r2
    assert "no tickets" in result.describe()


def test_the_verdict_counts_add_up():
    tickets = [ticket(decided_utc=START + timedelta(minutes=15 * i))
               for i in range(3)]
    result = check(tickets, bars(), lambda _t: rule_returning(setup()))
    assert sum(result.by_verdict().values()) == result.total


# -- rendering -------------------------------------------------------------


def test_the_report_states_the_gate_and_the_result():
    tickets = [ticket(decided_utc=START + timedelta(minutes=15 * i))
               for i in range(MIN_TICKETS)]
    result = check(tickets, bars(MIN_TICKETS + 1),
                   lambda _t: rule_returning(setup()))
    text = render(result)
    assert "Meets R2 | yes" in text
    assert "100.0%" in text


def test_the_report_lists_disagreements():
    result = check([ticket()], bars(),
                   lambda _t: rule_returning(setup(entry=Decimal("999"))))
    text = render(result)
    assert "Disagreements" in text
    assert "entry" in text


def test_the_report_says_what_it_does_not_prove():
    text = render(check([], bars(), lambda _t: rule_returning(setup())))
    assert "does not prove the" in text
    assert "conformance gate, not a viability gate" in text
