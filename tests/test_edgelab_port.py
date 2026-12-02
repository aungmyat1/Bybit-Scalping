"""Tests for the EdgeLab port (funnel, robustness, holdout). Report-only code."""
from __future__ import annotations

import random
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import backtest_trend  # noqa: E402
from backtest_trend import backtest  # noqa: E402
from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.edgelab import funnel, robustness  # noqa: E402
from bybit_ai_exec.edgelab.holdout import (  # noqa: E402
    OPENED, SEEN, UNSEEN, HoldoutError, HoldoutRegistry)
from stop_distribution import Bar, load_bars  # noqa: E402

T0 = datetime(2020, 1, 1, tzinfo=timezone.utc)
RT = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
REAL = ROOT / "data" / "BTCUSDT_240m_bars.csv"


def _bars(n=1500, seed=3):
    rng = random.Random(seed)
    price = Decimal("100")
    out = []
    for i in range(n):
        drift = Decimal("0.003") if (i // 300) % 2 == 0 else Decimal("-0.003")
        move = drift + Decimal(str(rng.gauss(0, 0.01)))
        o = price
        c = (o * (1 + move)).quantize(Decimal("0.0001"))
        h = max(o, c) * Decimal("1.004")
        lo = min(o, c) * Decimal("0.996")
        out.append(Bar(T0 + timedelta(hours=4 * i), o, h, lo, c))
        price = c
    return out


def _key(trades):
    return [(t["side"], t["r"], t["entry_utc"], t["bars_held"]) for t in trades]


def test_funnel_trades_equal_backtest_synthetic():
    bars = _bars()
    _c, trades = funnel.run_funnel(bars, rt_cost=RT)
    ref = backtest(bars, rt_cost=RT)
    assert ref and _key(trades) == _key(ref)


@pytest.mark.skipif(not REAL.exists(), reason="real H4 data not present")
def test_funnel_trades_equal_backtest_real():
    bars = load_bars(REAL)
    _c, trades = funnel.run_funnel(bars, rt_cost=RT)
    assert _key(trades) == _key(backtest(bars, rt_cost=RT))


def test_every_scanned_bar_logged_once_with_first_reject():
    bars = _bars()
    cands, trades = funnel.run_funnel(bars, rt_cost=RT)
    start = 210
    idx = [c.index for c in cands]
    assert len(idx) == len(set(idx))
    assert set(idx) == set(range(start, len(bars) - 1))
    assert sum(1 for c in cands if not c.rejected) == len(trades)
    flow = funnel.flow_table(cands)
    assert flow[0]["input"] == len(cands)
    assert flow[-1]["passed"] == len(trades)
    for c in cands:
        if c.rejected:
            assert c.reason in {funnel.IN_POSITION, funnel.HISTORY_NOT_READY,
                                funnel.NO_BREAKOUT, funnel.AGAINST_EMA,
                                funnel.NON_POSITIVE_RISK}


def test_signal_series_matches_funnel_entries():
    bars = _bars()
    sig = funnel.signal_series(bars)
    _c, trades = funnel.run_funnel(bars, rt_cost=RT)
    by_time = {b.open_utc: i for i, b in enumerate(bars)}
    for t in trades:
        assert sig[by_time[t["entry_utc"]]] == t["side"]


def test_causality_attacks_pass_on_b1_and_catch_a_leak():
    bars = _bars(400)
    ok = robustness.causality_attacks(bars, funnel.signal_series, cutoffs=5)
    assert all(passed for _n, passed, _d in ok)

    def leaky(bs):
        out = [None] * len(bs)
        for i in range(len(bs) - 1):
            out[i] = "Buy" if bs[i + 1].close > bs[i].close else "Sell"
        return out

    bad = robustness.causality_attacks(bars, leaky, cutoffs=5)
    assert not all(passed for _n, passed, _d in bad)
    res = robustness.evaluate(_trades([Decimal("0.5")] * 120), causality=bad)
    assert res.decision == robustness.FAIL
    assert res.primary == robustness.CAUSALITY_VIOLATION


def _trades(rs, sides=None, years=None, symbols=None):
    out = []
    for k, r in enumerate(rs):
        out.append({"r": Decimal(r), "side": (sides[k] if sides else "Buy"),
                    "symbol": (symbols[k] if symbols else "BTCUSDT"),
                    "entry_utc": datetime((years[k] if years else 2021), 1, 1,
                                          tzinfo=timezone.utc)})
    return out


def test_insufficient_sample():
    res = robustness.evaluate(_trades(["1"] * 50))
    assert res.decision == robustness.INSUFFICIENT_EVIDENCE
    assert res.primary == robustness.INSUFFICIENT_SAMPLE


def test_side_sign_flip_hidden_by_pooled_mean_fails():
    rs = ["1.0", "0.5"] * 60 + ["-0.3"] * 80
    sides = ["Buy"] * 120 + ["Sell"] * 80
    years = [2020 + (k % 5) for k in range(200)]
    res = robustness.evaluate(_trades(rs, sides, years), mode=robustness.RELAXED)
    assert res.pooled.mean > 0
    assert res.decision == robustness.FAIL
    assert robustness.SIDE_DEPENDENCY in [res.primary] + res.secondary


def test_one_year_carries_everything_fails():
    rs = ["-0.1"] * 160 + ["5"] * 10
    years = [2020 + (k % 4) for k in range(160)] + [2025] * 10
    res = robustness.evaluate(_trades(rs, None, years), mode=robustness.RELAXED)
    diags = [res.primary] + res.secondary
    assert res.decision == robustness.FAIL
    assert robustness.PERIOD_DEPENDENCY in diags
    assert robustness.TEMPORAL_CONCENTRATION in diags


def test_bootstrap_matches_backtest_trend():
    vals = [Decimal(str(random.Random(k).uniform(-1, 2))) for k in range(150)]
    assert robustness.bootstrap_lower(vals) == backtest_trend.bootstrap_lower(vals)


def test_holdout_open_once_and_chain(tmp_path):
    reg = HoldoutRegistry(tmp_path / "h.jsonl", clock=lambda: "2026-12-02T00:00:00Z")
    reg.register("W1")
    reg.register("HIST", initial=SEEN)
    assert reg.status("W1") == UNSEEN
    ev = reg.open("W1", spec_sha256="a" * 64, opener="test")
    assert ev["spec_sha256"] == "a" * 64 and ev["at_utc"]
    assert reg.status("W1") == OPENED
    with pytest.raises(HoldoutError):
        reg.open("W1", spec_sha256="a" * 64, opener="test")
    with pytest.raises(HoldoutError):
        reg.open("HIST", spec_sha256="a" * 64, opener="test")
    with pytest.raises(HoldoutError):
        reg.register("W1")
    with pytest.raises(HoldoutError):
        reg.status("NOPE")
    text = (tmp_path / "h.jsonl").read_text(encoding="utf-8")
    (tmp_path / "h.jsonl").write_text(text.replace('"W1"', '"W2"', 1),
                                      encoding="utf-8")
    with pytest.raises(HoldoutError):
        reg.events()


def test_report_build_does_not_touch_ledger(tmp_path):
    import b1_edgelab_report as rep

    ledger = ROOT / "docs" / "evidence" / "trials.jsonl"
    before = ledger.read_bytes() if ledger.exists() else None
    bars = _bars()
    built = rep.build(bars, "0" * 64)
    text = rep.render(bars, "0" * 64, *built)
    assert "REPORT-ONLY" in text
    assert "NON-EDGELAB" in text
    assert (ledger.read_bytes() if ledger.exists() else None) == before


def _balanced(n, symbols=("BTCUSDT", "ETHUSDT")):
    rs = ["0.6", "-0.3", "0.5", "-0.2"] * (n // 4)
    sides = ["Buy", "Buy", "Sell", "Sell"] * (n // 4)
    # Each 4-trade block (one of every outcome) goes to one year and symbol,
    # so no year or symbol is systematically better than another.
    years = [2020 + (k // 4) % 4 for k in range(n)]
    syms = [symbols[(k // 16) % len(symbols)] for k in range(n)]
    return _trades(rs, sides, years, syms)


def test_edgelab_default_blocks_b1_shape():
    t = _balanced(160, symbols=("BTCUSDT",))
    res = robustness.evaluate(t)
    assert res.mode == robustness.EDGELAB
    assert res.decision == robustness.INSUFFICIENT_EVIDENCE
    assert res.primary == robustness.INSUFFICIENT_SAMPLE
    assert robustness.SYMBOL_AXIS_NOT_EVALUABLE in res.secondary
    relaxed = robustness.evaluate(t, mode=robustness.RELAXED)
    assert relaxed.decision == robustness.PASS


def test_edgelab_single_symbol_alone_is_insufficient():
    res = robustness.evaluate(_balanced(400, symbols=("BTCUSDT",)))
    assert res.decision == robustness.INSUFFICIENT_EVIDENCE
    assert res.primary == robustness.SYMBOL_AXIS_NOT_EVALUABLE


def test_edgelab_passes_well_distributed_two_symbol_sample():
    res = robustness.evaluate(_balanced(400))
    assert res.decision == robustness.PASS, (res.primary, res.secondary)


def test_edgelab_thin_year_blocks():
    t = _balanced(400) + _trades(["0.1"] * 5, None, [2024] * 5, ["BTCUSDT"] * 5)
    res = robustness.evaluate(t)
    assert res.decision == robustness.INSUFFICIENT_EVIDENCE
    assert res.primary == robustness.YEAR_AXIS_NOT_EVALUABLE


def test_edgelab_leave_one_year_out_cap():
    t = _balanced(400) + _trades(["3"] * 40, None, [2024] * 40,
                                 ["BTCUSDT", "ETHUSDT"] * 20)
    res = robustness.evaluate(t)
    assert res.leave_one_year_out_delta["2024"] > robustness.MAX_LEAVE_ONE_OUT_RELATIVE_DELTA
    assert res.decision == robustness.FAIL
    assert robustness.YEAR_DEPENDENCY in [res.primary] + res.secondary


def test_attack_sample_covers_signal_bars_and_catches_sparse_peek():
    bars = _bars(600)

    def sparse_peek(bs):
        out = funnel.signal_series(bs)
        for i in range(len(bs) - 1):
            if out[i] is not None and bs[i + 1].close < bs[i].close:
                out[i] = None  # peeks only on signal bars
        return out

    assert any(funnel.signal_series(bars))
    res = robustness.causality_attacks(bars, sparse_peek, cutoffs=20)
    assert not all(ok for _n, ok, _d in res)
