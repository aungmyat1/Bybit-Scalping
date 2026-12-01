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
from bybit_ai_exec.report import deflated_sharpe_ratio


def trial(**overrides):
    base = dict(
        dataset_id="btcusdt-2025-2026",
        spec_sha256="a" * 64,
        cost_model_version="costs-v1",
        rule="fade",
        params=(("box_bars", "1"), ("target", "2")),
        setups=42,
        expectancy_r=Decimal("-0.5"),
        sharpe_r=Decimal("-0.25"),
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

def test_a_plateau_found_by_a_grid_fails_deflation_at_the_grid_size():
    # The B1 grid found 26 of 26 neighbouring cells net-positive, which passes
    # V3. Those same 27 cells are 27 trials, so V2 must deflate against 27 and
    # not against the 3 symbols the rule was first run on. The two gates are in
    # tension by design: a plateau is found *by* a search, and the search is
    # what the deflation charges for. Measured on BTCUSDT H4: DSR 97.8% at 3
    # trials (pass) and 86.9% at 27 (fail).
    mean_r = Decimal("0.2210113263665109141569338903")
    lower = Decimal("0.031")
    spread = Decimal("0.003967338548999132607670112508")
    sample = 149

    at_three = deflated_sharpe_ratio(mean_r, 3, spread, sample)
    at_grid = deflated_sharpe_ratio(mean_r, 27, spread, sample)

    assert at_three > at_grid
    assert v2_net_expectancy(mean_r, lower, at_three, 3).verdict is Verdict.PASS
    assert v2_net_expectancy(mean_r, lower, at_grid, 27).verdict is Verdict.FAIL

def test_a_trial_records_its_sharpe_separately_from_its_expectancy(tmp_path):
    # Mean R and Sharpe differ by the return volatility, so a ledger that keeps
    # only mean R cannot deflate honestly: two candidates with the same mean R
    # and different volatility are not the same result.
    ledger = Ledger(tmp_path / "trials.jsonl")
    ledger.append(trial(expectancy_r=Decimal("0.20"),
                        sharpe_r=Decimal("0.14")))
    stored = ledger.entries()[0]
    assert stored.expectancy_r == Decimal("0.20")
    assert stored.sharpe_r == Decimal("0.14")


def test_a_trial_without_a_sharpe_still_loads_but_is_skipped_by_sharpes(
        tmp_path):
    # Older ledger lines predate the field. They must load, and they must not
    # be approximated from their expectancy, because a mean R is not a Sharpe.
    ledger = Ledger(tmp_path / "trials.jsonl")
    ledger.append(trial(params=(("box_bars", "1"),), sharpe_r=None))
    ledger.append(trial(params=(("box_bars", "2"),), sharpe_r=Decimal("0.3")))
    assert len(ledger.entries()) == 2
    assert ledger.sharpes() == (Decimal("0.3"),)


def test_the_sharpe_variance_is_across_trials_not_within_one():
    # The DSR's Var(SR_n) is the dispersion of the candidates' Sharpes. Feeding
    # it the variance of one candidate's trades is a different quantity and
    # makes the deflation too generous.
    from bybit_ai_exec.report import trial_sharpe_variance

    assert trial_sharpe_variance([Decimal("0.1")]) is None
    # Sample variance of (0.1, 0.3) is 0.02.
    assert trial_sharpe_variance([Decimal("0.1"), Decimal("0.3")]) == \
        Decimal("0.02")


def test_trade_moments_pairs_the_sharpe_with_its_own_skew_and_kurtosis():
    from bybit_ai_exec.report import trade_moments

    values = [Decimal("1"), Decimal("-1"), Decimal("1"), Decimal("-1")]
    moments = trade_moments(values)
    assert moments["count"] == 4
    assert moments["mean"] == 0
    assert moments["sharpe"] == 0
    # A symmetric two-point distribution has zero skew, and its kurtosis is
    # well below the normal value of 3. The exact figure depends on whether the
    # fourth moment is normalised by the sample or population stdev; what
    # matters here is that the moments come from the same series as the Sharpe
    # and are not the normal defaults.
    assert moments["skew"] == 0
    assert moments["kurtosis"] < Decimal("3")
    assert moments["kurtosis"] > 0

# -- an independent reference for the Deflated Sharpe ----------------------
#
# The module's implementation is checked against a second one written from the
# paper's formula using only `math`, with the normal quantile found by bisection
# on `math.erf` rather than by the module's own rational approximation. Two
# implementations that share no code and agree are evidence the formula is
# transcribed correctly; one implementation agreeing with itself is not.
#
# The tolerance is 1e-6, not 1e-9, and the reason is measured rather than
# guessed: the module's `_norm_ppf` is a rational approximation whose absolute
# error is about 3e-9 over (0, 1), and that error is amplified by the
# sqrt(variance) factor in E[max SR]. The observed worst-case disagreement
# across the cases below is 6.7e-8. A tighter tolerance would fail on the
# approximation, not on the formula, and loosening it silently would hide a real
# formula error of the same size. 1e-6 is two orders of magnitude above the
# measured approximation error and far below any error that would change a
# verdict at the 95% threshold.

import math


def _ref_norm_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _ref_norm_ppf(p):
    """Inverse standard normal by bisection on erf. Independent of the module."""
    lo, hi = -40.0, 40.0
    for _ in range(200):
        mid = (lo + hi) / 2.0
        if _ref_norm_cdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def _ref_expected_max_sharpe(trials, sr_variance):
    """Bailey & Lopez de Prado (2014), Appendix 1."""
    n = float(trials)
    g = 0.5772156649015329  # Euler-Mascheroni
    z1 = _ref_norm_ppf(1.0 - 1.0 / n)
    z2 = _ref_norm_ppf(1.0 - 1.0 / (n * math.e))
    return math.sqrt(sr_variance) * ((1.0 - g) * z1 + g * z2)


def _ref_deflated_sharpe(observed_sr, trials, sr_variance, sample_length,
                         skew=0.0, kurtosis=3.0):
    sr0 = _ref_expected_max_sharpe(trials, sr_variance)
    t = float(sample_length)
    var = (1.0 - skew * observed_sr
           + (kurtosis - 1.0) / 4.0 * observed_sr * observed_sr) / (t - 1.0)
    z = (observed_sr - sr0) / math.sqrt(var)
    return _ref_norm_cdf(z)


def test_the_deflated_sharpe_matches_an_independent_implementation():
    from bybit_ai_exec.report import deflated_sharpe_ratio

    cases = [
        # (observed_sr, trials, sr_variance, sample, skew, kurtosis)
        (0.1437, 3, 0.002487, 149, 0.0, 3.0),
        (0.1437, 27, 0.003967, 149, 0.0, 3.0),
        (0.1694, 27, 0.003967, 155, -0.4, 5.2),
        (0.0500, 2, 0.010000, 60, 0.8, 7.5),
        (0.3000, 100, 0.020000, 400, -1.2, 9.0),
    ]
    for sr, trials, var, sample, skew, kurt in cases:
        got = deflated_sharpe_ratio(
            Decimal(str(sr)), trials, Decimal(str(var)), sample,
            skew=Decimal(str(skew)), kurtosis=Decimal(str(kurt)))
        want = _ref_deflated_sharpe(sr, trials, var, sample, skew, kurt)
        assert got is not None
        assert abs(float(got) - want) < 1e-6, (sr, trials, var, sample)


def test_the_expected_max_sharpe_matches_an_independent_implementation():
    from bybit_ai_exec.report import expected_max_sharpe

    for trials, var in ((2, 0.01), (3, 0.002487), (27, 0.003967),
                        (100, 0.02)):
        got = expected_max_sharpe(trials, Decimal(str(var)))
        want = _ref_expected_max_sharpe(trials, var)
        assert abs(float(got) - want) < 1e-6, (trials, var)


def test_the_deflated_sharpe_falls_as_the_trial_count_rises():
    # The whole point of the adjustment: the same observed Sharpe is less
    # impressive when it is the best of more attempts.
    from bybit_ai_exec.report import deflated_sharpe_ratio

    sr = Decimal("0.1437")
    var = Decimal("0.003967")
    values = [deflated_sharpe_ratio(sr, n, var, 149) for n in (2, 3, 27, 100)]
    assert all(v is not None for v in values)
    assert values == sorted(values, reverse=True)

# -- PBO (CSCV) ------------------------------------------------------------

def test_pbo_is_undetermined_without_aligned_blocks():
    from bybit_ai_exec.gates import pbo_cscv

    # Ragged cells cannot be aligned, so a PBO from them would be meaningless.
    ragged = [[Decimal("0.1")] * 8, [Decimal("0.2")] * 6]
    assert pbo_cscv(ragged).verdict is Verdict.UNDETERMINED
    # A single cell has nothing to overfit against.
    assert pbo_cscv([[Decimal("0.1")] * 8]).verdict is Verdict.UNDETERMINED
    # Too few blocks for a stable estimate.
    assert pbo_cscv([[Decimal("0.1")] * 4,
                     [Decimal("0.2")] * 4]).verdict is Verdict.UNDETERMINED


def test_pbo_fails_when_the_in_sample_winner_is_noise():
    from bybit_ai_exec.gates import pbo_cscv

    # Cell 0 is best in the first half of the timeline and worst in the second;
    # cell 1 is the reverse. Whichever wins in sample loses out of sample, which
    # is exactly the overfitting signature.
    blocks = 8
    cell_a = [Decimal("1")] * 4 + [Decimal("-1")] * 4
    cell_b = [Decimal("-1")] * 4 + [Decimal("1")] * 4
    result = pbo_cscv([cell_a, cell_b])
    assert result.verdict is Verdict.FAIL
    assert result.measured is not None and result.measured >= Decimal("0.5")


def test_pbo_passes_when_one_cell_dominates_everywhere():
    from bybit_ai_exec.gates import pbo_cscv

    # A cell that is best in every block is not an overfit winner.
    good = [Decimal("1")] * 8
    bad = [Decimal("-1")] * 8
    result = pbo_cscv([good, bad])
    assert result.verdict is Verdict.PASS
    assert result.measured == 0
