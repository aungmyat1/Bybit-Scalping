# Validation gates

Source of truth: `src/bybit_ai_exec/gates.py` (gate functions and constants), `src/bybit_ai_exec/report.py` (Deflated Sharpe), `scripts/backtest_trend.py` (bootstrap and gate wiring), `scripts/b1_grid.py`, `scripts/scalping_feasibility.py`

The gates are pure functions with no I/O. Each returns a `GateResult` with a gate name, a verdict, a detail string and the measured number and threshold. This document covers the research gates V0 to V7 (`gates.py`) and, at the end, the older stage 1 G-gates, which are not code.

## Verdicts

| Verdict | Meaning |
|---|---|
| pass | the test was run and met its threshold |
| fail | the test was run and the candidate lost |
| undetermined | the test could not be run or the sample cannot support it; never treated as a pass and not a refutation either |

## Stop at the first non-pass

`evaluate_all(results)` walks the supplied results in order and stops at the first verdict that is not `pass`, which includes `undetermined`. It returns `(verdicts, adopted)`: the verdicts up to and including the stopping one, and `adopted = True` only if every supplied result passed. Two properties follow:

- Gates after the stop are not evaluated, because their result would describe an already rejected candidate. Reports state which gates were skipped.
- `evaluate_all` only knows the list it is given. `adopted` means "every gate in the list passed", not "V0 to V7 passed". `backtest_trend.py` passes V0 to V5 only, and V8 (small live) is an owner decision outside the code.

## Threshold constants (`gates.py`)

| Constant | Value |
|---|---|
| `V0_MAX_COST_R` | 0.15 |
| `V1_MIN_TRADES` | 100 |
| `V1_MIN_YEARS` | 3 |
| `V2_COST_MULTIPLIER` | 1.5 |
| `V2_MIN_DSR` | 0.95 |
| `V3_MIN_NEIGHBOUR_SHARE` | 0.70 |
| `V4_MIN_POSITIVE_FOLD_SHARE` | 0.60 |
| `V5_TOP_TRADES_REMOVED` | 3 |
| `V7_MIN_DAYS` | 60 |
| `V7_MIN_SIGNALS` | 20 |
| `V7_MAX_COST_RATIO` | 1.25 |

All inputs are converted through `Decimal(str(x))`; a non-numeric or non-finite value raises `GateError` rather than producing a verdict.

## The gates

| Gate | Function | Inputs | Pass | Fail | Undetermined |
|---|---|---|---|---|---|
| V0 feasibility | `v0_feasibility(round_trip_cost, median_stop_frac)` | round-trip cost as a fraction of notional, median stop as a fraction of price | `cost / stop <= 0.15` | `cost / stop > 0.15` (detail states the minimum stop, `cost / 0.15`) | never |
| V1 sample | `v1_sample(trades, years, has_bull_leg, has_bear_leg)` | trade count, span in years, two booleans | `trades >= 100`, `years >= 3`, both legs true | never | fewer than 100 trades or fewer than 3 years; or either regime leg false |
| V2 net expectancy | `v2_net_expectancy(mean_r, bootstrap_lower_r, dsr, trials)` | mean net R, bootstrap lower bound of the mean, Deflated Sharpe (probability 0 to 1), trial count | mean > 0, lower bound > 0, DSR >= 0.95 | mean <= 0; else lower bound <= 0; else DSR < 0.95 (checked in that order) | `dsr is None` (checked first, before the mean) |
| V3 plateau | `v3_plateau(neighbour_expectancies)` | mean net R of neighbouring parameter cells | share of neighbours with expectancy strictly above 0 is >= 0.70 | share below 0.70 | empty list |
| V4 walk-forward | `v4_walk_forward(pooled_test_r, fold_results)` | pooled out-of-sample mean R, per-fold R values | pooled > 0 and share of folds with R > 0 is >= 0.60 | otherwise | no folds |
| V5 concentration | `v5_concentration(trade_results, side_results=None)` | per-trade R list, optional dict of side totals | mean after removing the 3 best trades is > 0 and every side total is > 0 | trimmed mean <= 0, or any side total <= 0 | no trades, or 3 or fewer trades (nothing left after trimming) |
| V6 drawdown | `v6_drawdown(p95_max_drawdown_r, tolerance_r)` | 95th-percentile max drawdown in R, owner tolerance in R | `p95 <= tolerance` | `p95 > tolerance` | never; the tolerance must be positive and has no default (it is to be chosen before results are seen) |
| V7 forward demo | `v7_forward_demo(days, signals, conformance_share, realised_cost_r, modelled_cost_r)` | demo days, signal count, R2 conformance share (0 to 1), realised and modelled cost in R | days >= 60, signals >= 20, conformance = 1, realised / modelled <= 1.25 | conformance below 1; or cost ratio above 1.25 | fewer than 60 days or fewer than 20 signals |

Notes on exact semantics:

- V2 takes `cost_multiplier` (default 1.5, must be at least 1) and validates it, but does not use it in any computation; it appears only in the pass detail text. The 1.5x cost stress has to be applied by the caller to the `mean_r` and bootstrap values it passes in. V2 also raises `GateError` if `trials < 1`.
- V1 never returns fail by design: an underpowered sample is undetermined, not a refutation.
- V3 does not look at the best cell itself, only the neighbours supplied; callers are responsible for excluding the cell under test. Zero counts as not positive.
- V5 with `side_results` fails on the first non-positive side; a side with no trades has a total of 0 and therefore fails.
- V7's `modelled_cost_r` must be positive.

## PBO (CSCV), report-only

`gates.pbo_cscv(block_returns)` implements the Probability of Backtest
Overfitting from Bailey, Borwein, Lopez de Prado & Zhu, `10.21314/JCF.2016.322`.

It is **not** part of the V0-V7 sequence and cannot adopt or reject a candidate.
It answers a different question: was the search that produced the winner capable
of producing one from noise?

| Input | Requirement |
|---|---|
| `block_returns` | one sequence per cell, each the per-block mean return, all aligned to the same blocks |

Alignment is the whole requirement. A PBO computed from per-trial summaries
rather than aligned per-block returns is not a PBO, so the function returns
UNDETERMINED for ragged input, fewer than 8 blocks, or an odd block count.

`b1_walkforward.aligned_block_returns` produces the aligned input by bucketing
trades on their **entry bar index**, not on trade count. Bucketing by trade
count would assume trades are uniformly distributed in time; a trend follower
clusters them in trending periods, and that clustering is what a PBO is meant to
see.

A high PBO is bad: it means the in-sample winner usually disappoints out of
sample. The gate fails at 0.5 or above.

## Deflated Sharpe (`report.py`)

Used as the `dsr` input of V2. Bailey and Lopez de Prado (2014).

- `expected_max_sharpe(trials, sr_variance)`: `SR0 = sqrt(Var) * [(1 - g) * Z^-1(1 - 1/N) + g * Z^-1(1 - 1/(N*e))]`, with `g = 0.5772156649` (Euler-Mascheroni) and `Z^-1` Acklam's inverse normal approximation. Returns None if `trials < 2` or the variance is missing or not positive.
- `deflated_sharpe_ratio(observed_sr, trials, sr_variance, sample_length, skew=0, kurtosis=3)`: `z = (SR - SR0) / sqrt((1 - skew*SR + (kurtosis - 1)/4 * SR^2) / (T - 1))`, result `Phi(z)`, a probability in 0 to 1. `kurtosis` is the non-excess value. Returns None if the observed Sharpe is missing, `T < 2`, SR0 is None, or the variance term is not positive. `Phi` uses an Abramowitz-Stegun erf (error below 1.5e-7).
- Inputs in `backtest_trend.py`: observed Sharpe, skew, kurtosis and `T` (trade count) from `report.trade_moments` over the candidate's own trade R values (per-trade Sharpe, not annualised); `trials = ledger.trial_count(rule="trend_following")`; `sr_variance = report.trial_sharpe_variance(ledger.sharpes(rule="trend_following"))`, the sample variance (n - 1) of the per-trade Sharpes across distinct ledger trials, None below two trials. DSR is computed only if variance is not None, trials >= 2 and the Sharpe exists; otherwise it is None and V2 is undetermined.
- The trial filter is by rule only, so BTCUSDT, ETHUSDT and SOLUSDT trend-following trials all enter the count and the variance. See [TRIAL_LEDGER.md](TRIAL_LEDGER.md).

## Bootstrap (`scripts/backtest_trend.py`)

`bootstrap_lower(values, draws=2000, seed=7)`: resample the trade R list with replacement 2000 times using `random.Random(7)`, compute the mean of each resample, sort, and return the element at index `int(0.05 * (draws - 1))` (index 99), the 5th percentile of the mean. Returns None for fewer than 2 values. The seed is fixed so a report is reproducible. A 5th percentile is a one-sided 95% bound, which the V2 text calls the "90% bootstrap lower bound" (two-sided 90% interval). The caller passes `lower or Decimal("-1")`, so a missing bound becomes -1 and fails V2.

## Which script produces which gate

| Gate | Script | Notes |
|---|---|---|
| V0 | `backtest_trend.py`; `scalping_feasibility.py` | `scalping_feasibility.py` applies V0 only, to the best cell per timeframe; it imports `v1_sample` and `v2_net_expectancy` but does not call them |
| V1 | `backtest_trend.py` | `years = bars * 4 / 24 / 365` (assumes H4 bars) and `has_bull_leg=True, has_bear_leg=True` are hard-coded, so the regime condition is asserted, not measured |
| V2 | `backtest_trend.py` | mean R at 1.0x modelled cost, so the 1.5x stress is not applied |
| V3 | `b1_grid.py`; `backtest_trend.py` | `b1_grid.py` passes the mean R of all 26 other cells of its 27-cell grid (entry 40/55/70, exit 10/20/30, EMA 150/200/250, base 55/20/200). `backtest_trend.py` reads same-dataset, same-rule ledger entries whose params differ from the current cell, without removing duplicate lines |
| V4 | `b1_walkforward.py` | `scripts/b1_walkforward.py` runs `b1_walkforward.run` (anchored splits, cell frozen on train, scored on test) and passes the pooled out-of-sample mean and per-fold totals to `v4_walk_forward`. `backtest_trend.py` still passes `()`, so its own sequence stops at V4; the walk-forward is a separate report |
| V5 | `backtest_trend.py` | sides are `long_r` and `short_r`, the summed R per side |
| V6 | none | implemented and unit-testable, not called by any script |
| V7 | none | not called by any script; needs forward Demo data |

Generated reports land in `docs/evidence/` (for example `BACKTEST_TREND*.md`, `B1_GRID.md`). Where gates sit in the research process: [RESEARCH_WORKFLOW.md](RESEARCH_WORKFLOW.md).

Report-only EdgeLab diagnostics (funnel, pre-OOS robustness gate, sealed holdout registry) and how they map to V0-V7: [EDGELAB_PORT.md](EDGELAB_PORT.md).

## Older G-gates (stage 1)

The G-gates (G1.0 to G1.6) are the stage 1 readiness gates of the earlier two-stage plan: baseline and environment, one limits file, lifecycle scenarios, cost defaults traced to measurement, data verification, kill drill, owner sign-off. They are not implemented in `gates.py`; they exist as a table in [TWO_STAGE_STATUS.md](../archive/TWO_STAGE_STATUS.md) and as references in the evidence documents (G1.2 in `lifecycle_scenarios.py`, G1.5 in the kill drill scripts). The V gates are the stage 2 research gates and are the only gates implemented as code.

Last verified against code: 2026-12-02
