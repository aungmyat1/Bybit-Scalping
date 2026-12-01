"""Tests for the V0 setup-event detectors and the V0 summary.

The market-structure reading is patched to a fixed direction where a test is
about the sweep, MSS and retest geometry, and tested on its own separately.
"""
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from bybit_ai_exec.strategy.opening_range_fade import Bar

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import sweep_events as se  # noqa: E402

D = Decimal
T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
STEP = timedelta(minutes=5)


def bar(i, o, h, l, c, t0=T0):
    return Bar(t0 + STEP * i, D(str(o)), D(str(h)), D(str(l)), D(str(c)))


def flat(i, t0=T0):
    return bar(i, 100, 101, 99.5, 100, t0)


def m3_series(retest_at=22, drop_prev_bar=False):
    """Day 0: 288 bars, high 110, low 60. Day 1: swing low 95, sweep, MSS, retest."""
    day0 = [flat(i) for i in range(288)]
    day0[10] = bar(10, 100, 110, 99.5, 100)
    day0[20] = bar(20, 100, 101, 60, 100)
    if drop_prev_bar:
        del day0[100]
    n0 = 288
    day1 = {i: flat(n0 + i) for i in range(40)}
    day1[10] = bar(n0 + 10, 100, 101, 95, 100)            # swing low, known at 15
    day1[18] = bar(n0 + 18, 100, 101, 90, 100)            # swing low, known at 23
    day1[20] = bar(n0 + 20, 100, 111, 99.5, 105)          # sweep of 110, close back
    day1[21] = bar(n0 + 21, 105, 105, 93.5, 94)           # MSS close below 95
    for gap in (1, 2, 3, 4):
        i = 21 + gap
        touch = i == retest_at
        day1[i] = bar(n0 + i, 94, 95.5 if touch else 94.5, 93, 94.2)
    bars = day0 + [day1[i] for i in range(40)]
    if drop_prev_bar:
        # re-stamp is not needed: the missing bar leaves a gap, 287 bars remain
        pass
    return bars


@pytest.fixture
def bearish(monkeypatch):
    monkeypatch.setattr(se, "structure_states", lambda bars, k: [-1] * len(bars))


def test_m3_short_sweep_mss_retest_gives_one_event(bearish):
    events, counts = se.detect_m3(m3_series())
    assert len(events) == 1
    ev = events[0]
    assert ev.side == "Sell"
    assert ev.index == 288 + 22            # decided at the retest candle
    assert ev.entry == D("95")             # the broken swing, not the later 90 swing
    assert ev.stop == D("111")             # sweep candle high, zero buffer
    assert ev.stop_distance == D("16")
    assert ev.tp1 == D("85") and ev.tp2 == D("60")
    assert counts["sweep_candidates"] == 1 and counts["mss"] == 1


def test_m3_retest_after_three_candles_expires(bearish):
    events, counts = se.detect_m3(m3_series(retest_at=25))
    assert events == []
    assert counts["retest_expired"] == 1


def test_m3_incomplete_previous_day_gives_no_levels(bearish):
    bars = m3_series(drop_prev_bar=True)
    assert se.previous_day_levels(bars) == {}
    events, _ = se.detect_m3(bars)
    assert events == []


def test_m3_wrong_direction_is_ignored(monkeypatch):
    monkeypatch.setattr(se, "structure_states", lambda bars, k: [1] * len(bars))
    events, counts = se.detect_m3(m3_series())
    assert events == [] and counts["no_direction"] == 1


def test_m3_unresolved_h1_allows_no_direction(monkeypatch):
    monkeypatch.setattr(se, "structure_states", lambda bars, k: [0] * len(bars))
    events, _ = se.detect_m3(m3_series())
    assert events == []


@pytest.mark.parametrize("cut", [20, 21, 22, 30])
def test_m3_prefix_invariance_no_lookahead(bearish, cut):
    """Truncating after bar `cut` must not change any decision up to `cut`."""
    bars = m3_series()
    full, _ = se.detect_m3(bars)
    start = 288 + cut
    part, _ = se.detect_m3(bars[:start + 1])
    assert [e for e in full if e.index <= start] == part


def test_m3_event_needs_the_retest_bar_to_have_closed(bearish):
    """With the retest candle removed the series holds no event."""
    bars = m3_series()
    events, _ = se.detect_m3(bars[:288 + 22])
    assert events == []


def m1_series(choch_at=32):
    bars = [flat(i) for i in range(60)]
    bars[20] = bar(20, 100, 101, 98, 100)       # swing low, known at 22
    bars[24] = bar(24, 100, 103, 99.5, 100)     # swing high, known at 26
    bars[30] = bar(30, 100, 101, 97, 100)       # wick below 98, closes back
    bars[choch_at] = bar(choch_at, 100, 104, 99.5, 104)
    return bars


@pytest.fixture
def bullish(monkeypatch):
    monkeypatch.setattr(se, "structure_states", lambda bars, k: [1] * len(bars))


def test_m1_sweep_then_choch_gives_event_with_contract_stop(bullish):
    bars = m1_series()
    events, counts = se.detect_m1(bars, "BTCUSDT")
    assert len(events) == 1
    ev = events[0]
    assert ev.side == "Buy" and ev.index == 32
    assert ev.entry == D("104")                      # CHOCH candle close
    atr = se.atr_series(bars, 14)[32]
    buffer = max(D("1.5") * D("1.0"), D("0.35") * atr)
    assert ev.stop == D("97") - buffer
    assert ev.flag("near_poi_fvg") is False          # no H1 history to form a gap
    assert counts["sweeps"] == 1 and counts["choch"] == 1


def test_m1_choch_after_the_window_is_not_an_event(bullish):
    events, counts = se.detect_m1(m1_series(choch_at=44))
    assert events == [] and counts["choch_window_passed"] == 1


def test_m1_bias_against_the_sweep_blocks_it(monkeypatch):
    monkeypatch.setattr(se, "structure_states", lambda bars, k: [-1] * len(bars))
    events, counts = se.detect_m1(m1_series())
    assert events == [] and counts["no_bias"] == 1


@pytest.mark.parametrize("cut", [29, 30, 31, 32, 40])
def test_m1_prefix_invariance_no_lookahead(bullish, cut):
    bars = m1_series()
    full, _ = se.detect_m1(bars)
    part, _ = se.detect_m1(bars[:cut + 1])
    assert [e for e in full if e.index <= cut] == part


def test_m1_swing_confirmed_after_the_sweep_is_not_used(bullish):
    """A swing low at bar 28 (known at 30) cannot be the level bar 30 sweeps."""
    bars = m1_series()
    bars[28] = bar(28, 100, 101, 96.5, 100)
    # bar 30's low 97 is above 96.5, so against the late swing it is no sweep;
    # against the earlier known swing (98) it still is one.
    events, _ = se.detect_m1(bars)
    assert len(events) == 1 and events[0].index == 32


def test_structure_state_is_causal_and_needs_a_break():
    k = 2
    bars = [bar(i, 100, 101, 99, 100) for i in range(12)]
    bars[3] = bar(3, 100, 103, 99, 100)           # swing high, known at 5
    bars[8] = bar(8, 100, 105, 99, 104)           # close above 103
    states = se.structure_states(bars, k)
    assert states[:8] == [0] * 8 and states[8] == 1
    assert se.structure_states(bars[:8], k) == states[:8]


def test_aggregate_drops_buckets_with_gaps():
    bars = [flat(i) for i in range(24)]
    assert len(se.aggregate(bars, 60)) == 2
    del bars[5]
    out = se.aggregate(bars, 60)
    assert len(out) == 1 and out[0].open_utc == T0 + timedelta(hours=1)


def test_v0_summary_uses_the_project_cost_model():
    import three_methods_v0 as v0
    from bybit_ai_exec.costs import round_trip_cost

    rt_m = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    rt_t = round_trip_cost(entry_is_maker=False, exit_is_maker=False)

    def ev(frac):
        return se.SweepEvent("M3", "BTCUSDT", 0, T0, "Sell", D("100"),
                             D("100") * (1 + D(frac)), None, None, ())

    wide = v0.summarise([ev("0.006")] * 3, rt_m, rt_t)
    assert wide["v0"].verdict.value == "pass" and wide["share"] == 1
    narrow = v0.summarise([ev("0.002")] * 3, rt_m, rt_t)
    assert narrow["v0"].verdict.value == "fail" and narrow["share"] == 0
    assert narrow["maker_r"] == rt_m / D("0.002")
    assert v0.summarise([], rt_m, rt_t) is None
