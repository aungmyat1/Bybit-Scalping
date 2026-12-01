"""Sweep Continuation — the sign-inverted sibling of every other rule here.

Rule source: the research finding recorded in `docs/evidence/BACKTEST.md`. Every rule
family built in this project **fades** a sweep: price pierces a level, closes
back inside, and the rule bets on the reversal. Three independent detectors
across 65 of 66 folds found the opposite — a swept level predicts
*continuation*, not reversal. Osler (2003, 2006) supplies the mechanism: stop
clusters sit just beyond obvious levels, a sweep triggers them, and the
resulting order flow carries price further in the direction of the break.

This module tests that claim. It is deliberately the mirror image of
`hourly_box_sweep`:

| | `hourly_box_sweep` | this module |
|---|---|---|
| Trigger | pierce and **close back inside** | pierce and **close beyond** |
| Side | against the sweep | with the sweep |
| Stop | beyond the sweep wick | back inside the box |
| Thesis | trapped breakout traders | stop cascade continues |

The two rules are mutually exclusive by construction: a bar cannot both close
back inside the box and close beyond it. That makes this a clean test of the
sign rather than a variation on the same bet.

Pure functions only. Bars are passed in; no clock, no network, no I/O.
"""
from __future__ import annotations

from decimal import Decimal

from ..scan import Decision, ReasonCode
from .opening_range_fade import ScanResult, Setup, StrategyError, atr, finalise
from .hourly_box_sweep import Box, previous_box

# A break must clear the box edge by a real margin, not by a tick. The same
# threshold the fade uses, so the two rules see the same events and differ only
# in which side they take.
MIN_BREAK_ATR = Decimal("0.10")
# The close must be beyond the edge, not merely at it.
MIN_CLOSE_ATR = Decimal("0.05")
MIN_RR = Decimal("1")
# A stop wider than this is not a scalp, whatever the thesis.
MAX_STOP_ATR = Decimal("2.0")


def find_break(bars, box, atr_value, min_break=MIN_BREAK_ATR,
               min_close=MIN_CLOSE_ATR):
    """The last bar breaks a box edge and closes beyond it.

    Returns (side, break_extreme) or None. `side` is the trade direction, which
    here is the same as the break direction: a close above the box is a Buy.

    The mirror of `find_reclaim`: that rule requires the close back inside, this
    one requires the close outside. A bar cannot satisfy both.
    """
    if atr_value is None or atr_value <= 0:
        return None
    bar = bars[-1]
    break_floor = atr_value * min_break
    close_floor = atr_value * min_close

    if bar.high > box.high and bar.close > box.high:
        if (bar.high - box.high) >= break_floor and \
                (bar.close - box.high) >= close_floor:
            return "Buy", bar.high
    if bar.low < box.low and bar.close < box.low:
        if (box.low - bar.low) >= break_floor and \
                (box.low - bar.close) >= close_floor:
            return "Sell", bar.low
    return None


def build_setup(bars, box, broken, atr_value, min_rr=MIN_RR,
                max_stop_atr=MAX_STOP_ATR):
    """Stop back inside the box, target `min_rr` times the risk.

    The stop goes on the far side of the box edge, not beyond the break wick.
    That is the structural difference from the fade: the fade's invalidation is
    "price came back", the continuation's invalidation is "price re-entered the
    range", which is a tighter and more meaningful level.
    """
    side, extreme = broken
    entry = bars[-1].close
    if side == "Buy":
        stop = box.high
        risk = entry - stop
        if risk <= 0:
            return None, "stop_not_below_entry"
        target = entry + risk * min_rr
    else:
        stop = box.low
        risk = stop - entry
        if risk <= 0:
            return None, "stop_not_above_entry"
        target = entry - risk * min_rr
    if atr_value is not None and atr_value > 0 and risk > atr_value * max_stop_atr:
        return None, f"stop_too_wide ({risk / atr_value:.2f} ATR)"
    setup = Setup(side=side, entry=entry, stop=stop, target=target,
                  sweep_extreme=extreme, range_high=box.high,
                  range_low=box.low, bars_to_reversal=1)
    if setup.rr < min_rr:
        return None, f"rr_below_min ({setup.rr:.2f} < {min_rr})"
    return setup, "ok"


def has_space(setup, box):
    """There must be room to reach 1R before the next obvious obstacle.

    For a continuation the obstacle is the *next* box, which this rule does not
    know. The honest proxy is the box width: a break that has already travelled
    more than one box width has spent its move.
    """
    if setup.side == "Buy":
        return (setup.entry - box.high) <= box.width
    return (box.low - setup.entry) <= box.width


def scan(bars, *, bid=None, ask=None, win_prob=None, atr_period=14,
         box_bars=1, min_rr=MIN_RR, min_break=MIN_BREAK_ATR,
         min_close=MIN_CLOSE_ATR, atr_value=None, **_ignored):
    """Run the full rule set over the bars closed so far.

    Returns a `ScanResult` carrying the same Decision/ReasonCode vocabulary the
    scan layer records, so a verdict is journaled without translation.
    """
    bars = list(bars)
    if len(bars) < 2:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "not enough closed bars")

    box = previous_box(bars, box_bars)
    if box is None:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "no completed previous box")

    if atr_value is None:
        atr_value = atr(bars, atr_period)
    if atr_value is None:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "insufficient_data")

    broken = find_break(bars, box, atr_value, min_break, min_close)
    if broken is None:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          "no break and close beyond the box")

    setup, why = build_setup(bars, box, broken, atr_value, min_rr)
    if setup is None:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP, why)

    if not has_space(setup, box):
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          "the break has already travelled a box width")

    return finalise(setup, bid=bid, ask=ask, win_prob=win_prob)
