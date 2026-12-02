# Checker report: T-E0-audit (validation efficiency)

**Verdict: PASS WITH ONE CONDITION (A6). Measurements and proposed cards approved; no optimisation approved.**

Checker: temporary stand-in (D10/D12), not the maker. Subject:
[VALIDATION_EFFICIENCY.md](../06-plans/VALIDATION_EFFICIENCY.md) and its one
link line in [ROADMAP.md](../06-plans/ROADMAP.md) ("Validation efficiency audit
and cards T-E1..T-E8 (proposal, not approved)"). HEAD `4f7bcde`, same machine as
the maker (i5-12450H, 12 threads). Another Checker was reviewing `mt5/strategies`
at the same time, so the timings below may carry some CPU contention.
Scratch harness and scratch ledger under the session scratchpad (`chk_te0`), outside the repo. No
script `main()` was run.

| Check | Result | Evidence |
|---|---|---|
| A1 timings reproduce | PASS | See table. All within a factor of 1.0-1.6 of the maker's runs, except the slowest test (doc 43.8 s contended, Checker 15.7 s); the doc already labels the suite numbers contended upper bounds. Doc records hardware, HEAD, data sha256 prefixes, cache state and the word "preliminary". |
| A2 repeated work in code | PASS | `b1_walkforward._choose_cell` loops `itertools.product(ENTRY_GRID, EXIT_GRID, EMA_GRID)` and calls `_simulate` on each train window (27 cells per fold); b1_grid and PBO simulate the 27 cells separately. `three_methods_v0.evaluate_cell` calls `load_bars` + `verify_bars` per method (line 262-263). `robustness.causality_attacks` calls `signal_fn(bars[:k+1])` for every pick (A1), `signal_fn` on the full scrambled series per A2 cutoff and per A3 pick. The maker's caveat that a windowed EMA is not the full-history EMA is correct. |
| A3 ledger claim | PASS | Scratch ledger: same `Trial` appended twice -> 2 lines, `trial_count()` 1; same trial with `costs-v2` -> count stays 1, `sharpes()` keeps only 0.2. `Trial.key()` (ledger.py:100-111) hashes only `dataset_id`, `rule`, `params`, `spec_sha256`. `dataset_id` is `Path(...).stem` in `b1_grid.py:52` and `backtest_trend.py:308`. Real `trials.jsonl`: 121 lines, 49 distinct. |
| A4 no side effects | PASS | `git diff --quiet HEAD -- docs/evidence/trials.jsonl` exit 0. `git status docs/evidence data` shows only `HOLDOUT_EXPOSURE.md` (already modified by another session). During this check `docs/evidence/README.md` changed and `CHECK_MT5_STRATEGY_DB.md` appeared; both come from the concurrent MT5 Checker, not from this card or this check, and README now equals HEAD again. |
| A5 cards | PASS | Every card T-E1..T-E8 has files, dependencies and measurable acceptance. T-E2: per-trade equality (side, entry_utc, Decimal r) for 27 cells x 3 symbols x every fold; warm-up and fold boundaries unchanged. T-E3: subset stays 27 trials; a cache hit never appends a ledger row. T-E5: fields, tolerances and the action on disagreement are fixed before any comparison. T-E6 is separate and later, with a Checker-approved diff of rejection reasons and coverage. MT5 stays spec-only. Section 4 lowers no coverage, sample or threshold, and keeps savings separate from statistical power. Minor point: T-E8 "T-E5-style criteria" should name its own pass/fail strings (it does: same indices, seed, detail strings). |
| A6 MT5 pilot | CONDITIONAL | Consistent with D25 on not launching anything and on the window: spec only, the owner runs the Tester, model 4 with real ticks, and an exposed DEV window is correctly treated as not unseen. **Missing:** D25 and the ROADMAP T-X1 row say a B1 unit is BLOCKED (no EA). These must come before the pilot: (1) a B1 EA that matches the Python rules trade for trade (conformance card); (2) the B1 unit in `mt5/backtest/registry.json` with frozen .ini/.set; (3) the owner inputs in the T-X1 row (D0 csv path, money per R, server offset, market-state definition); (4) the T-E5 difference definitions; (5) an owner-approved named run. Also state that an MT5 broker symbol is a separate claim from the Bybit perpetual. Condition: add one line to section 3 "MT5 point" and to the section 5 row. |
| A7 suite and docs | PASS | `pytest tests -q -p no:cacheprovider`: 1356 passed in 88.4 s. The doc's 1346 is lower because untracked `tests/test_mt5_strategies.py` from another session was added since. `scripts/check_docs.py`: 0 broken links, 0 orphans. |

## A1 timings (wall s, CPU in parentheses; Checker run 1 / run 2 vs doc)

| Step | Checker | Doc |
|---|---|---|
| `b1_edgelab_report.build` BTC 240m | 65.9 (63.8) / 72.2 (69.8) | 100.1 / 68.7 |
| `walkforward.run` BTC | 12.8 / 13.6 | 9.9 / 10.4 |
| three_methods_v0 M1 Binance BTC cell | 18.6 / 14.3 | 11.4 / 10.8 |
| Slow tests (`--durations`, one suite run) | determinism 19.0, scanner 15.7, summary 8.2, never-scores 7.1 (sum 50 s) | 23.9, 43.8, 11.1, 12.9 (sum 92 s) |

The suite was run once. The function timings were run twice. The ranking of the
bottlenecks matches the doc: the build dominates, then walk-forward and the
per-method CSV parse.
