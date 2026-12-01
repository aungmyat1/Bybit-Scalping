"""Tests for Sweep Continuation.

The rule is the mirror of the hourly box fade, so the tests that matter are the
ones proving the two are mutually exclusive: a bar that triggers one must not
trigger the other. If both could fire on the same bar, the comparison between
them would be meaningless.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.scan import Decision, ReasonCode
from bybit_ai_exec.strategy.hourly_box_sweep import scan as fade_scan
from bybit_ai_exec.strategy.opening_range_fade import Bar
from bybit_ai_exec.strategy.sweep_continuation import (
    build_setup,
    find_break,
    has_space,
    scan,
)

UTC = timezone.utc
T0 = datetime(2026, 12, 1, 7, 0, tzinfo=UTC)


def bar(i, o, h, l, c):
    return Bar(T0 + timedelta(minutes=15 * i), Decimal(str(o)),
               Decimal(str(h)), Decimal(str(l)), Decimal(str(c)))


def box_bars():
    """A completed box: high 100, low 90."""
    return [bar(0, 95, 100, 90, 95)]


def atr_of(value):
    return Decimal(str(value))


# -- find_break -----------------------------------------------------------


def test_a_close_above_the_box_is_a_buy():
    bars = box_bars() + [bar(1, 95, 103, 95, 102)]
    side, extreme = find_break(bars, _box(), atr_of(10))
    assert side == "Buy"
    assert extreme == Decimal("103")


def test_a_close_below_the_box_is_a_sell():
    bars = box_bars() + [bar(1, 95, 95, 87, 88)]
    side, extreme = find_break(bars, _box(), atr_of(10))
    assert side == "Sell"
    assert extreme == Decimal("87")


def test_a_wick_above_the_box_that_closes_inside_is_not_a_break():
    # This is the fade's trigger, not the continuation's.
    bars = box_bars() + [bar(1, 95, 103, 95, 98)]
    assert find_break(bars, _box(), atr_of(10)) is None


def test_a_close_beyond_the_box_without_enough_penetration_is_rejected():
    # 0.05 of penetration against a 0.10 ATR floor.
    bars = box_bars() + [bar(1, 99, 100.5, 99, 100.4)]
    assert find_break(bars, _box(), atr_of(10)) is None


def test_a_close_barely_beyond_the_edge_is_rejected():
    # Penetration is fine but the close is only 0.02 beyond, under the 0.05 floor.
    bars = box_bars() + [bar(1, 99, 102, 99, 100.2)]
    assert find_break(bars, _box(), atr_of(10)) is None


def test_find_break_returns_none_without_an_atr():
    bars = box_bars() + [bar(1, 95, 103, 95, 102)]
    assert find_break(bars, _box(), None) is None


# -- mutual exclusivity ---------------------------------------------------


def test_the_fade_and_the_continuation_cannot_both_fire_on_one_bar():
    # A bar either closes back inside the box or beyond it. If both rules could
    # fire, comparing them would be meaningless.
    cases = [
        box_bars() + [bar(1, 95, 103, 95, 102)],   # closes beyond: continuation
        box_bars() + [bar(1, 95, 103, 95, 98)],    # closes inside: fade
        box_bars() + [bar(1, 95, 95, 87, 88)],     # closes below: continuation
        box_bars() + [bar(1, 95, 95, 87, 92)],     # closes inside: fade
    ]
    for bars in cases:
        cont = scan(bars, atr_value=atr_of(10))
        fade = fade_scan(bars, atr_value=atr_of(10))
        cont_fired = cont.decision is Decision.TICKET
        fade_fired = fade.decision is Decision.TICKET
        assert not (cont_fired and fade_fired), (
            f"both fired on {bars[-1]}: cont={cont.detail} fade={fade.detail}")


# -- build_setup ----------------------------------------------------------


def test_a_buy_stop_sits_at_the_box_high_not_the_break_wick():
    # The continuation's invalidation is "price re-entered the range", which is
    # a tighter and more meaningful level than the wick extreme.
    bars = box_bars() + [bar(1, 95, 103, 95, 102)]
    setup, why = build_setup(bars, _box(), ("Buy", Decimal("103")), atr_of(10))
    assert why == "ok"
    assert setup.stop == Decimal("100")
    assert setup.entry == Decimal("102")
    assert setup.stop_distance == Decimal("2")


def test_a_sell_stop_sits_at_the_box_low():
    bars = box_bars() + [bar(1, 95, 95, 87, 88)]
    setup, why = build_setup(bars, _box(), ("Sell", Decimal("87")), atr_of(10))
    assert why == "ok"
    assert setup.stop == Decimal("90")
    assert setup.entry == Decimal("88")


def test_a_stop_wider_than_the_atr_cap_is_rejected():
    bars = box_bars() + [bar(1, 95, 130, 95, 129)]
    setup, why = build_setup(bars, _box(), ("Buy", Decimal("130")), atr_of(10))
    assert setup is None
    assert "stop_too_wide" in why


def test_the_target_is_one_r_by_default():
    bars = box_bars() + [bar(1, 95, 103, 95, 102)]
    setup, _ = build_setup(bars, _box(), ("Buy", Decimal("103")), atr_of(10))
    assert setup.target == Decimal("104")


# -- has_space ------------------------------------------------------------


def test_a_break_that_has_travelled_a_box_width_has_no_room():
    bars = box_bars() + [bar(1, 95, 115, 95, 114)]
    setup, _ = build_setup(bars, _box(), ("Buy", Decimal("115")), atr_of(20))
    assert setup is not None
    assert not has_space(setup, _box())


def test_a_fresh_break_has_room():
    bars = box_bars() + [bar(1, 95, 103, 95, 102)]
    setup, _ = build_setup(bars, _box(), ("Buy", Decimal("103")), atr_of(10))
    assert has_space(setup, _box())


# -- scan -----------------------------------------------------------------


def test_scan_blocks_without_enough_bars():
    result = scan([bar(0, 95, 100, 90, 95)])
    assert result.decision is Decision.BLOCKED
    assert result.reason_code is ReasonCode.DATA_STALE


def test_scan_reports_no_setup_when_nothing_breaks():
    bars = box_bars() + [bar(1, 95, 99, 91, 95)]
    result = scan(bars, atr_value=atr_of(10))
    assert result.decision is Decision.NO_SETUP


def test_scan_accepts_the_spec_parameter_vocabulary():
    # The runner spreads spec.params into the call, so unknown keys must not
    # raise.
    bars = box_bars() + [bar(1, 95, 103, 95, 102)]
    result = scan(bars, atr_value=atr_of(10), box_bars=1, min_rr=Decimal("1"),
                  min_break=Decimal("0.10"), min_close=Decimal("0.05"),
                  range_bars=1, max_bars=10)
    assert result is not None


# -- helpers --------------------------------------------------------------


def _box():
    from bybit_ai_exec.strategy.hourly_box_sweep import Box
    return Box(high=Decimal("100"), low=Decimal("90"),
               start_utc=T0 - timedelta(minutes=15), end_utc=T0)
