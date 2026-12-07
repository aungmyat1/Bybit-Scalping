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


@pytest.fixture(autouse=True)
def collecting_funnel_accounting(monkeypatch):
    """Parity tests collect/no-write rather than using an unaccounted call."""
    original_run = funnel.run_funnel
    original_diagnose = funnel.diagnose

    def run_with_accounting(*args, **kwargs):
        kwargs.setdefault("on_evaluation", lambda *_args: None)
        return original_run(*args, **kwargs)

    def diagnose_with_accounting(*args, **kwargs):
        kwargs.setdefault("on_evaluation", lambda *_args: None)
        return original_diagnose(*args, **kwargs)

    monkeypatch.setattr(funnel, "run_funnel", run_with_accounting)
    monkeypatch.setattr(funnel, "diagnose", diagnose_with_accounting)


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
    built = rep.build(bars, "0" * 64,
                      on_evaluation=lambda *_a, **_k: None)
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


# ---------------------------------------------------------------------------
# T-E5: funnel metrics gap (selection effect, economics, outcome, labels)
# ---------------------------------------------------------------------------

def test_every_reason_maps_to_exactly_one_rule_id():
    # The EA exports these ids, so the vocabulary is a contract, not a label.
    assert set(funnel.RULE_IDS) == {funnel.IN_POSITION, funnel.HISTORY_NOT_READY,
                                    funnel.NO_BREAKOUT, funnel.AGAINST_EMA,
                                    funnel.NON_POSITIVE_RISK}
    assert len(set(funnel.RULE_IDS.values())) == len(funnel.RULE_IDS)
    assert funnel.PASS_ID not in funnel.RULE_IDS.values()
    assert funnel.EXECUTION_ID not in funnel.RULE_IDS.values()


def test_rule_id_is_pass_only_for_a_candidate_that_was_not_rejected():
    bars = _bars()
    cands, trades = funnel.run_funnel(bars, rt_cost=RT)
    passes = [c for c in cands if not c.rejected]
    assert len(passes) == len(trades)
    assert all(funnel.rule_id(c) == funnel.PASS_ID for c in passes)
    assert all(funnel.rule_id(c) in set(funnel.RULE_IDS.values())
               for c in cands if c.rejected)


def test_selection_effect_is_measurable_only_where_the_fail_side_traded():
    bars = _bars()
    cands, trades = funnel.run_funnel(bars, rt_cost=RT)
    rows = {r["rule"]: r for r in funnel.selection_effect(cands, trades)}
    ema = rows["EMA200_ALIGNED_V1"]
    assert ema["selection_effect_r"] is not None
    assert ema["fail_n"] > 0
    # Expectancy first, win rate second: both are reported, R leads.
    assert ema["selection_effect_pp"] is not None
    # A count-only reject never traded, so it has no R and must not invent one.
    for rule in ("FLAT_V1", "HISTORY_READY_V1", "DONCHIAN55_BREAKOUT_V1",
                 "STOP_POSITIVE_V1"):
        assert rows[rule]["selection_effect_r"] is None
        assert "count-only" in rows[rule]["not_measurable"]


def test_selection_effect_equals_pass_mean_minus_fail_mean():
    bars = _bars()
    cands, trades = funnel.run_funnel(bars, rt_cost=RT)
    for row in funnel.selection_effect(cands, trades):
        if row["selection_effect_r"] is None:
            continue
        assert row["selection_effect_r"] == pytest.approx(
            row["pass_mean_r"] - row["fail_mean_r"])


def test_delta_vs_parent_is_zero_where_the_pass_population_is_unchanged():
    # Only the EMA rule removes candidates that would otherwise have traded, so
    # every other gating rule keeps the same PASS set and a zero delta. That is
    # the finding, not a bug.
    bars = _bars()
    cands, trades = funnel.run_funnel(bars, rt_cost=RT)
    rows = {r["rule"]: r for r in funnel.selection_effect(cands, trades)}
    assert rows["EMA200_ALIGNED_V1"]["delta_expectancy_vs_parent_r"] == 0
    assert rows["DONCHIAN55_BREAKOUT_V1"]["delta_expectancy_vs_parent_r"] == 0


def test_economics_describe_the_pass_side_and_flag_the_counterfactual():
    # Seed 4 is the fixture that produces both winners and losers, so the
    # avg-win / avg-loss columns are both populated.
    bars = _bars(1500, 4)
    cands, trades = funnel.run_funnel(bars, rt_cost=RT)
    assert any(t["r"] > 0 for t in trades) and any(t["r"] < 0 for t in trades)
    rows = {r["rule"]: r for r in funnel.phase_rule_economics(cands, trades)}
    ema = rows["EMA200_ALIGNED_V1"]
    assert ema["pass_n"] == len(trades)
    assert ema["profit_factor"] is not None
    assert ema["max_drawdown_r"] >= 0
    assert ema["avg_win_r"] > 0 > ema["avg_loss_r"]
    assert ema["fail_is_counterfactual"] is True
    # A count-only reject has no FAIL outcome, so its fail columns stay empty.
    assert rows["FLAT_V1"]["fail_profit_factor"] is None
    assert rows["FLAT_V1"]["fail_is_counterfactual"] is False


def test_economics_seen_and_rejected_account_for_every_candidate():
    bars = _bars()
    cands, trades = funnel.run_funnel(bars, rt_cost=RT)
    for row in funnel.phase_rule_economics(cands, trades):
        assert row["seen_n"] == row["passed_n"] + row["rejected_n"]
    first = funnel.phase_rule_economics(cands, trades)[0]
    assert first["seen_n"] == len(cands)


def test_outcome_metrics_split_the_exits_and_sum_to_the_trade_count():
    bars = _bars()
    cands, trades = funnel.run_funnel(bars, rt_cost=RT)
    out = funnel.outcome_metrics(cands, trades)
    assert out["stop_n"] + out["trail_n"] == len(trades)
    assert out["stop_share"] == pytest.approx(
        Decimal(out["stop_n"]) / Decimal(len(trades)))
    assert sum(r["n"] for r in out["by_exit_type"]) == len(trades)
    for row in out["by_exit_type"]:
        assert row["mean_r"] is not None


def test_outcome_metrics_on_no_trades_does_not_divide_by_zero():
    out = funnel.outcome_metrics([], [])
    assert out["stop_share"] is None
    assert out["by_exit_type"] == []


def _selection_row(rule, pass_n, fail_n, effect):
    return {"rule": rule, "phase": "TRIGGER", "pass_n": pass_n,
            "fail_n": fail_n, "selection_effect_r": effect,
            "not_measurable": None if effect is not None else "count-only"}


def _config():
    return {"config_id": "test", "status": "PROPOSED",
            "sample_floor": 200,
            "selection_effect_r": {"improving_min": 0.10, "weak_max": -0.05}}


def test_diagnose_labels_from_the_thresholds():
    rows = [_selection_row("A", 300, 300, Decimal("0.20")),
            _selection_row("B", 300, 300, Decimal("0.00")),
            _selection_row("C", 300, 300, Decimal("-0.10"))]
    labels = {r["rule"]: r["label"] for r in funnel.diagnose(rows,
                                                             config=_config())}
    assert labels == {"A": "IMPROVING", "B": "NEUTRAL",
                      "C": "WEAK_FUNNEL_CANDIDATE"}


def test_diagnose_refuses_to_label_below_the_sample_floor():
    rows = [_selection_row("A", 100, 99, Decimal("0.90"))]
    out = funnel.diagnose(rows, config=_config())
    assert out[0]["label"] == "INSUFFICIENT_SAMPLE"
    assert out[0]["n"] == 199


def test_diagnose_labels_an_unmeasurable_rule_insufficient():
    rows = [_selection_row("A", 300, 300, None)]
    out = funnel.diagnose(rows, config=_config())
    assert out[0]["label"] == "INSUFFICIENT_SAMPLE"
    assert out[0]["reason"] == "count-only"


def test_the_shipped_config_is_proposed_and_uses_the_edgelab_floor():
    import b1_edgelab_report as rep

    config = funnel.load_config(rep.FUNNEL_CONFIG)
    assert config["sample_floor"] == 200
    assert config["status"].startswith("PROPOSED")
    assert "owner" in config["status"]


def test_the_report_renders_the_new_sections_without_moving_the_totals():
    import b1_edgelab_report as rep

    bars = _bars()
    built = rep.build(bars, "0" * 64,
                      on_evaluation=lambda *_a, **_k: None)
    text = rep.render(bars, "0" * 64, *built)
    for heading in ("## 2a. Selection effect", "## 2b. Per phase and rule",
                    "## 2c. OUTCOME: exits", "## 2d. Diagnostic labels"):
        assert heading in text
    # The new sections are additive: the pooled totals still describe the same
    # trade list the backtest produced.
    _rt, ref, _cands, trades, _same, res, _relaxed, *_rest = built
    assert res.pooled.n == len(ref) == len(trades)
    assert f"Pooled: n={len(ref)}" in text
    assert "V6 not evaluated" not in text  # V6 is not this report's business


def test_the_report_labels_every_rule_and_never_claims_a_verdict():
    import b1_edgelab_report as rep

    bars = _bars()
    built = rep.build(bars, "0" * 64,
                      on_evaluation=lambda *_a, **_k: None)
    text = rep.render(bars, "0" * 64, *built)
    labels = built[-1]
    assert {row["rule"] for row in labels} == set(funnel.RULE_IDS.values()) | {
        "EXIT_STOP_OR_TRAIL20_V1", "COST_WITHIN_V0_CAP"}
    assert "No gate, " in text and "ledger row or B1 status depends" in text
    assert "hypothetical, never trades" in text
