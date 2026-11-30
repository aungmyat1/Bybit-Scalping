"""Tests for state reconciliation and the flatten plan.

The behaviour that matters is the classification: an orphan is unmanaged
exposure and must be flagged as dangerous, while a phantom is only bookkeeping.
Conflating them would either cry wolf on every closed trade or hide the one
case that can lose money.
"""
from decimal import Decimal

import pytest

from bybit_ai_exec.reconcile import (
    Drift,
    Position,
    ReconcileError,
    flatten_plan,
    reconcile,
    summarise,
)


def pos(symbol, side="Buy", qty="1"):
    return Position(symbol=symbol, side=side, qty=Decimal(qty))


# -- Position -------------------------------------------------------------


def test_a_zero_qty_position_is_flat():
    assert pos("BTCUSDT", qty="0").is_flat


def test_a_position_rejects_a_negative_qty():
    with pytest.raises(ReconcileError):
        pos("BTCUSDT", qty="-1")


def test_a_position_rejects_an_unknown_side():
    with pytest.raises(ReconcileError):
        pos("BTCUSDT", side="Long")


# -- reconcile ------------------------------------------------------------


def test_matching_positions_are_clean():
    result = reconcile([pos("BTCUSDT")], [pos("BTCUSDT")])
    assert result.clean
    assert result.matched == ["BTCUSDT"]


def test_an_exchange_only_position_is_an_orphan():
    result = reconcile([], [pos("BTCUSDT")])
    assert not result.clean
    assert result.drift[0].kind == "orphan"
    assert result.drift[0].is_dangerous


def test_a_journal_only_position_is_a_phantom():
    result = reconcile([pos("BTCUSDT")], [])
    assert result.drift[0].kind == "phantom"
    assert not result.drift[0].is_dangerous


def test_a_size_difference_is_a_mismatch():
    result = reconcile([pos("BTCUSDT", qty="1")], [pos("BTCUSDT", qty="2")])
    assert result.drift[0].kind == "mismatch"


def test_a_side_difference_is_a_mismatch():
    result = reconcile([pos("BTCUSDT", "Buy")], [pos("BTCUSDT", "Sell")])
    assert result.drift[0].kind == "mismatch"


def test_a_flat_position_on_either_side_is_ignored():
    # A zero-qty row is a closed position. Comparing it to nothing would report
    # drift on every closed trade.
    result = reconcile([pos("BTCUSDT", qty="0")], [])
    assert result.clean


def test_duplicate_symbols_are_rejected():
    with pytest.raises(ReconcileError, match="duplicate"):
        reconcile([pos("BTCUSDT"), pos("BTCUSDT")], [])


def test_dangerous_lists_only_orphans():
    result = reconcile([pos("ETHUSDT")], [pos("BTCUSDT")])
    assert len(result.drift) == 2
    assert [d.symbol for d in result.dangerous] == ["BTCUSDT"]


# -- flatten plan ---------------------------------------------------------


def test_the_plan_cancels_before_closing():
    # A resting stop left behind can re-open exposure after the close.
    result = reconcile([], [pos("BTCUSDT")])
    plan = flatten_plan(result.drift)
    assert [s.action for s in plan] == ["cancel", "close"]
    assert [s.order for s in plan] == [1, 2]


def test_a_phantom_produces_no_steps():
    # The exchange has nothing to cancel or close; the journal is what is wrong.
    result = reconcile([pos("BTCUSDT")], [])
    assert flatten_plan(result.drift) == []


def test_the_plan_can_close_before_cancelling():
    result = reconcile([], [pos("BTCUSDT")])
    plan = flatten_plan(result.drift, cancel_first=False)
    assert [s.action for s in plan] == ["close", "cancel"]


def test_the_plan_rejects_a_non_drift():
    with pytest.raises(ReconcileError):
        flatten_plan(["not a drift"])


# -- summarise ------------------------------------------------------------


def test_summarise_reports_a_clean_result():
    assert "clean" in summarise(reconcile([pos("BTCUSDT")], [pos("BTCUSDT")]))


def test_summarise_flags_dangerous_drift():
    text = summarise(reconcile([], [pos("BTCUSDT")]))
    assert "DANGEROUS" in text
    assert "orphan" in text


def test_summarise_does_not_flag_a_phantom_as_dangerous():
    text = summarise(reconcile([pos("BTCUSDT")], []))
    assert "DANGEROUS" not in text
