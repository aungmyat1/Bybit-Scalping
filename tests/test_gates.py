"""Tests for the trial ledger and the validation gates.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S2-1 and S2-3.

Two properties matter most here:

1. The trial count must be the true count across every script, not one script's
   own loop. An understated count makes the Deflated Sharpe too generous, which
   manufactures a false positive.
2. An underpowered test returns UNDETERMINED, never PASS and never FAIL. The
   plan is explicit that a small sample is not a refutation.
"""
from decimal import Decimal

import pytest

from bybit_ai_exec.gates import (
    GateError,
    Verdict,
    evaluate_all,
    v0_feasibility,
    v1_sample,
    v2_net_expectancy,
    v3_plateau,
    v4_walk_forward,
    v5_concentration,
    v6_drawdown,
    v7_forward_demo,
)
from bybit_ai_exec.ledger import Ledger, LedgerError, Trial, dispersion


def trial(**overrides):
    base = dict(
        dataset_id="btcusdt-2025-2026",
        spec_sha256="a" * 64,
        cost_model_version="costs-v1",
        rule="fade",
        params=(("box_bars", "1"), ("target", "2")),
        setups=42,
        expectancy_r=Decimal("-0.5"),
    )
    base.update(overrides)
    return Trial(**base)


# -- the ledger ------------------------------------------------------------


def test_a_trial_round_trips_through_the_file(tmp_path):
    ledger = Ledger(tmp_path / "trials.jsonl")
    ledger.append(trial())
    entries = ledger.entries()
    assert len(entries) == 1
    assert entries[0].rule == "fade"
    assert entries[0].expectancy_r == Decimal("-0.5")
    assert entries[0].params == (("box_bars", "1"), ("target", "2"))


def test_the_ledger_is_append_only(tmp_path):
    ledger = Ledger(tmp_path / "trials.jsonl")
    ledger.append(trial(expectancy_r=Decimal("-0.5")))
    ledger.append(trial(expectancy_r=Decimal("-0.2")))
    assert len(ledger.entries()) == 2


def test_the_trial_count_is_distinct_across_scripts(tmp_path):
    # The defect: each script counted only its own cells, so the DSR used an
    # understated trial count and was too generous.
    ledger = Ledger(tmp_path / "trials.jsonl")
    ledger.append(trial(rule="fade", params=(("box_bars", "1"),)))
    ledger.append(trial(rule="fade", params=(("box_bars", "2"),)))
    ledger.append(trial(rule="continuation", params=(("box_bars", "1"),)))
    assert ledger.trial_count() == 3


def test_rerunning_the_same_cell_is_not_a_new_trial(tmp_path):
    # Counting a re-run as a new trial makes the deflation too harsh, which is
    # the opposite error but still an error.
    ledger = Ledger(tmp_path / "trials.jsonl")
    ledger.append(trial())
    ledger.append(trial())
    assert ledger.trial_count() == 1


def test_the_trial_count_can_be_filtered(tmp_path):
    ledger = Ledger(tmp_path / "trials.jsonl")
    ledger.append(trial(rule="fade", params=(("box_bars", "1"),)))
    ledger.append(trial(rule="continuation", params=(("box_bars", "1"),)))
    assert ledger.trial_count(rule="fade") == 1
    assert ledger.trial_count(rule="continuation") == 1


def test_a_missing_ledger_is_empty_not_an_error(tmp_path):
    ledger = Ledger(tmp_path / "absent.jsonl")
    assert ledger.entries() == ()
    assert ledger.trial_count() == 0
    assert ledger.sha256() is None


def test_the_ledger_hash_changes_when_a_trial_is_added(tmp_path):
    ledger = Ledger(tmp_path / "trials.jsonl")
    ledger.append(trial())
    first = ledger.sha256()
    ledger.append(trial(params=(("box_bars", "2"),)))
    assert ledger.sha256() != first


def test_a_trial_requires_a_dataset_and_spec(tmp_path):
    for field in ("dataset_id", "spec_sha256", "cost_model_version", "rule"):
        with pytest.raises(LedgerError, match=field):
            trial(**{field: ""})


def test_a_malformed_line_raises_rather_than_being_skipped(tmp_path):
    path = tmp_path / "trials.jsonl"
    path.write_text("{not json}\n", encoding="utf-8")
    with pytest.raises(LedgerError, match="line 1"):
        Ledger(path).entries()


def test_dispersion_needs_two_trials():
    assert dispersion([Decimal("1")]) is None
    assert dispersion([]) is None


def test_dispersion_is_the_sample_variance():
    assert dispersion([Decimal("1"), Decimal("3")]) == Decimal("2")


# -- V0 feasibility --------------------------------------------------------


def test_v0_passes_when_the_cost_is_a_minority_of_risk():
    result = v0_feasibility(Decimal("0.0008"), Decimal("0.0172"))
    assert result.verdict is Verdict.PASS
    assert result.measured == pytest.approx(Decimal("0.0465"),
                                            abs=Decimal("0.001"))


def test_v0_fails_at_the_measured_m15_stop():
    # The project's own numbers: 0.080% maker round trip against a 0.172%
    # median M15 stop is 0.465R, three times the cap.
    result = v0_feasibility(Decimal("0.0008"), Decimal("0.00172"))
    assert result.verdict is Verdict.FAIL
    assert "0.533%" in result.detail


def test_v0_passes_at_the_h4_stop():
    result = v0_feasibility(Decimal("0.0008"), Decimal("0.00955"))
    assert result.verdict is Verdict.PASS


def test_v0_rejects_a_non_positive_stop():
    with pytest.raises(GateError):
        v0_feasibility(Decimal("0.0008"), Decimal("0"))


# -- V1 sample -------------------------------------------------------------


def test_v1_passes_a_large_two_regime_sample():
    result = v1_sample(500, Decimal("4"), True, True)
    assert result.verdict is Verdict.PASS


def test_v1_is_undetermined_on_a_small_sample():
    # Not FAIL: the candidate was not tested, so it was not refuted.
    result = v1_sample(30, Decimal("1"), True, True)
    assert result.verdict is Verdict.UNDETERMINED
    assert "undetermined, not a refutation" in result.detail


def test_v1_is_undetermined_on_a_short_span():
    result = v1_sample(500, Decimal("1"), True, True)
    assert result.verdict is Verdict.UNDETERMINED


def test_v1_is_undetermined_without_both_regimes():
    result = v1_sample(500, Decimal("4"), True, False)
    assert result.verdict is Verdict.UNDETERMINED
    assert "regime-specific" in result.detail


# -- V2 net expectancy -----------------------------------------------------


def test_v2_passes_a_positive_deflated_result():
    result = v2_net_expectancy(Decimal("0.2"), Decimal("0.05"),
                               Decimal("0.97"), 40)
    assert result.verdict is Verdict.PASS


def test_v2_fails_a_negative_mean():
    result = v2_net_expectancy(Decimal("-0.1"), Decimal("-0.2"),
                               Decimal("0.99"), 40)
    assert result.verdict is Verdict.FAIL


def test_v2_fails_a_bootstrap_bound_that_straddles_zero():
    result = v2_net_expectancy(Decimal("0.2"), Decimal("-0.01"),
                               Decimal("0.99"), 40)
    assert result.verdict is Verdict.FAIL
    assert "bootstrap" in result.detail


def test_v2_fails_a_low_deflated_sharpe():
    result = v2_net_expectancy(Decimal("0.2"), Decimal("0.05"),
                               Decimal("0.40"), 40)
    assert result.verdict is Verdict.FAIL
    assert "Deflated Sharpe" in result.detail


def test_v2_is_undetermined_without_a_deflated_sharpe():
    # A number without a trial count is worse than no number.
    result = v2_net_expectancy(Decimal("0.2"), Decimal("0.05"), None, 40)
    assert result.verdict is Verdict.UNDETERMINED


def test_v2_rejects_a_cost_multiplier_below_one():
    with pytest.raises(GateError):
        v2_net_expectancy(Decimal("0.2"), Decimal("0.05"), Decimal("0.99"),
                          40, cost_multiplier=Decimal("0.5"))


# -- V3 plateau ------------------------------------------------------------


def test_v3_passes_a_plateau():
    result = v3_plateau([Decimal("0.1"), Decimal("0.2"), Decimal("0.05"),
                         Decimal("-0.01")])
    assert result.verdict is Verdict.PASS


def test_v3_fails_an_isolated_best_cell():
    result = v3_plateau([Decimal("0.5"), Decimal("-0.1"), Decimal("-0.2"),
                         Decimal("-0.3")])
    assert result.verdict is Verdict.FAIL
    assert "isolated" in result.detail


def test_v3_is_undetermined_without_neighbours():
    assert v3_plateau([]).verdict is Verdict.UNDETERMINED


# -- V4 walk-forward -------------------------------------------------------


def test_v4_passes_a_positive_pooled_result():
    result = v4_walk_forward(Decimal("0.3"),
                             [Decimal("0.1")] * 7 + [Decimal("-0.1")] * 3)
    assert result.verdict is Verdict.PASS


def test_v4_fails_a_negative_pooled_result():
    result = v4_walk_forward(Decimal("-0.5"), [Decimal("-0.1")] * 10)
    assert result.verdict is Verdict.FAIL


def test_v4_fails_too_few_positive_folds():
    result = v4_walk_forward(Decimal("0.1"),
                             [Decimal("0.1")] * 3 + [Decimal("-0.1")] * 7)
    assert result.verdict is Verdict.FAIL


def test_v4_is_undetermined_without_folds():
    assert v4_walk_forward(Decimal("0.1"), []).verdict is Verdict.UNDETERMINED


# -- V5 concentration ------------------------------------------------------


def test_v5_passes_a_broad_result():
    result = v5_concentration([Decimal("0.5")] * 20)
    assert result.verdict is Verdict.PASS


def test_v5_fails_when_three_trades_carry_the_result():
    trades = [Decimal("10"), Decimal("10"), Decimal("10")] + \
             [Decimal("-1")] * 20
    result = v5_concentration(trades)
    assert result.verdict is Verdict.FAIL
    assert "carried by those trades" in result.detail


def test_v5_fails_when_one_side_carries_the_result():
    result = v5_concentration([Decimal("0.5")] * 20,
                              side_results={"long": Decimal("-0.2"),
                                            "short": Decimal("1.2")})
    assert result.verdict is Verdict.FAIL
    assert "one side" in result.detail


def test_v5_is_undetermined_when_removing_the_best_leaves_nothing():
    result = v5_concentration([Decimal("1"), Decimal("2")])
    assert result.verdict is Verdict.UNDETERMINED


# -- V6 drawdown -----------------------------------------------------------


def test_v6_passes_within_tolerance():
    assert v6_drawdown(Decimal("8"), Decimal("10")).verdict is Verdict.PASS


def test_v6_fails_beyond_tolerance():
    assert v6_drawdown(Decimal("12"), Decimal("10")).verdict is Verdict.FAIL


def test_v6_requires_a_positive_tolerance():
    with pytest.raises(GateError):
        v6_drawdown(Decimal("8"), Decimal("0"))


# -- V7 forward demo -------------------------------------------------------


def test_v7_passes_a_matching_forward_run():
    result = v7_forward_demo(70, 25, Decimal("1"), Decimal("0.10"),
                             Decimal("0.09"))
    assert result.verdict is Verdict.PASS


def test_v7_is_undetermined_on_a_short_run():
    result = v7_forward_demo(10, 5, Decimal("1"), Decimal("0.10"),
                             Decimal("0.09"))
    assert result.verdict is Verdict.UNDETERMINED


def test_v7_fails_imperfect_conformance():
    result = v7_forward_demo(70, 25, Decimal("0.95"), Decimal("0.10"),
                             Decimal("0.09"))
    assert result.verdict is Verdict.FAIL


def test_v7_fails_a_cost_model_that_was_wrong():
    # A realised cost far above the model invalidates every earlier gate that
    # used the model.
    result = v7_forward_demo(70, 25, Decimal("1"), Decimal("0.20"),
                             Decimal("0.09"))
    assert result.verdict is Verdict.FAIL
    assert "invalid" in result.detail


# -- the sequence ----------------------------------------------------------


def test_the_sequence_stops_at_the_first_failure():
    results = [v0_feasibility(Decimal("0.0008"), Decimal("0.00172")),
               v1_sample(500, Decimal("4"), True, True)]
    verdicts, adopted = evaluate_all(results)
    assert not adopted
    assert len(verdicts) == 1
    assert verdicts[0].gate == "V0"


def test_the_sequence_adopts_only_when_every_gate_passes():
    results = [v0_feasibility(Decimal("0.0008"), Decimal("0.00955")),
               v1_sample(500, Decimal("4"), True, True)]
    verdicts, adopted = evaluate_all(results)
    assert adopted
    assert len(verdicts) == 2


def test_an_undetermined_gate_stops_the_sequence():
    # UNDETERMINED is not a pass. A candidate that was not tested cannot be
    # adopted.
    results = [v1_sample(30, Decimal("1"), True, True)]
    verdicts, adopted = evaluate_all(results)
    assert not adopted
    assert verdicts[0].verdict is Verdict.UNDETERMINED
