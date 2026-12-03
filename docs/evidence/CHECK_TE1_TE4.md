VERDICT: FAIL (checks 2 and 3)

## Round 2 recheck ? 2026-12-03

Latest verdict: **FAIL (checks 2 and 3)**. This is the narrow recheck requested
by `DEEPSEEK_REWORK_T-E1-E4.md`; round 1's detailed record is retained below.
Checker: Codex. Baseline HEAD: `644eaa9159912659c511676569b901062fcfd294`.
Nine subject-file hashes were captured before checking and rechecked afterwards.
Scratch artifacts: `C:\Users\aungp\AppData\Local\Temp\codex_te_round2_84034e755b` (`scope.json`, `probes.py`, `probes.json`,
`mutate.py`, mutation logs, scratch ledgers/reports/cache and `suite.log`).
No implementation fixes, network access, MetaTrader, orders, credentials,
commits, merges or pushes were performed.

### 1. Result identity ? prior PASS retained; narrow recheck

The simulation/fold function ASTs (`_simulate`, `aligned_block_returns`,
`_choose_cell`, `run`) match HEAD. The first scan remains
`max(entry_lookback, ema_period) + 10` in `scripts/backtest_trend.py:161`.
The cold/warm grid reports were byte-identical. Round 1's 81 full-history and
1,458 fold/window/cell comparisons were not repeated in this narrow recheck;
no new exhaustive parity claim is made.

### 2. T-E1 identity and statistical inputs ? FAIL

Legacy `key()` and filename-independent `content_key()` are now separate
(`src/bybit_ai_exec/ledger.py:119-174`). However, `_replay_aliases()` at
`:247-274` aliases by dataset stem, rule, parameters and spec without proving
old data content or respecting the recorded cost model. Calling this
"conservative" is incorrect for deflation: merging genuinely different trials
can understate search effort.

Independent scratch probe: one legacy row followed by a replay, changed data
hash, and changed cost version returned counts **1, 1, 1** after those three
appends. Changed data and costs should remain distinguishable. The corresponding
`sharpes()` lengths were **2, 3, 4**, because `sharpes()` and `expectancies()`
still use raw `trial.key()` instead of the reconciled identity (`:301-328`).

Actual known-grid replay, using a copy of the real ledger:

| State | Rows | Distinct all | Trend count | Trend Sharpes |
|---|---:|---:|---:|---:|
| Original | 121 | 49 | 29 | 27 |
| Cold grid replay | 148 | 49 | 29 | 54 |
| Warm identical replay | 148 | 49 | 29 | 54 |

The nominal trend count now stays 29, but its Sharpe dispersion changes from
`0.0006000826342778655158106877985` to
`0.0005887603204235661664557691606`. These are actual Deflated Sharpe inputs:
`scripts/backtest_trend.py:331-336` reads both count and Sharpe variance.
Thus the Maker's unchanged-count test passes while the acceptance requirement
of unchanged statistical inputs fails. Use explicit provenance-backed legacy
reconciliation and one consistent identity policy across the statistical
readers; do not rewrite old rows or infer missing history from a stem.

### 3. T-E2/T-E3 cache ? FAIL, partial integration improved

`b1_grid.py:88-115` now uses the cache. Independent instrumented calls observed
**cold 0 hits / 27 misses; warm 27 hits / 0 misses**. The warm run appended
zero rows and produced the same report bytes. This fixes grid integration.
Non-mapping corrupt JSON now produces a miss, and the source hash includes
`scripts/backtest_trend.py`; the added tests pass.

Remaining blockers:

- No `RunCache` integration exists in `b1_walkforward.py` (including PBO) or
  `scripts/b1_edgelab_report.py`. The card's cross-workload reuse is incomplete.
- The grid caches summary statistics, not canonical per-trade records, so it
  does not supply the required reusable per-trade payload to those consumers.
- Full-history indicator reuse is still bypassed by `CACHE_MAX_SERIES=4000`
  (`b1_walkforward.py:139-159`). Two EMA(200) requests on BTC's **13,999 bars**
  yielded **0 hits, 2 misses, 0 stored entries**.
- `SEARCH_SIZE=27` remains metadata; the added search-size test does not exercise
  an actual subset against trial accounting. No new independent subset
  integration proof was supplied by this rework.

### 4. T-E4 parsing, verification and freshness ? PASS for reworked findings

The content hash is now part of the loader key
(`scripts/stop_distribution.py:73-94`); verification is memoized by content in
`three_methods_v0.py:261-288`. Instrumenting both M1/M3 evaluations against the
Binance BTC proxy recorded **1 parse and 1 verification**. The new same-size,
same-mtime replacement test passes and returns the new close. Existing
round-1 byte-parity evidence is retained; the complete rendered report was
not regenerated for both versions in this narrow recheck.

### 5. Timings ? narrow measurements, not a new full benchmark

Same laptop as round 1. Application result cache was empty for the cold grid
and reused for the warm run; OS caches and other machine load were uncontrolled.
Grid including parsing, ledger and report I/O: **6.397 s cold / 0.231 s warm**.
M1/M3 instrumented evaluation: **54.537 s**. These are single observations
and are not comparable to round 1's grid simulation-only timings. The new suite
run is correctness evidence, not a controlled speed claim. The prior before/
after suite, walk-forward and EdgeLab measurements remain in the round-1 record.

### 6. Scratch mutations ? PASS; loader gap repaired

Each mutation was made only in a separate scratch source copy:

| Card | Mutation | Existing test that failed |
|---|---|---|
| T-E1 | Remove data hash from trial key | `test_the_key_includes_the_data_content_not_just_the_name` |
| T-E2 | Constant indicator content key | `test_a_different_window_does_not_reuse_a_cached_series` |
| T-E3 | Constant result-cache code hash | `test_the_cache_key_changes_with_every_component` |
| T-E4 | Remove CSV content hash from loader key | `test_the_bars_cache_rereads_a_same_size_same_mtime_replacement` |

Each final mutation run returned **1 failed, 29 deselected**. The initial
T-E2 scratch run skipped because its data fixture was absent; after copying
the BTC fixture it failed as intended. These successful mutation checks do
not cover the legacy-alias/Sharpe inconsistency found by the independent probe.

### 7. Scope and protected evidence ? PASS

The subject diff remains confined to the nine files in the card. Protected
specs/order-path files and the real trial ledger have no diff against HEAD.
Real ledger SHA256 remained
`ae301c399c50633b88083c95e47dd04fde32adf058d2c1aef8ff6f5e57a9b8c2`.
Only this Checker report was edited by the Checker. All generated probe reports,
ledgers, caches and mutation copies were outside the repository.

### 8. Test and documentation results

Focused tests: **30 passed in 36.19s**.
Full suite: **1,386 passed in 348.76s (0:05:48)**.
Documentation checker: **0 broken links, 0 orphan documents**.

### Round 2 handoff

FAIL: checks 2 and 3 remain open; return only these blockers to the Maker.
Fixed: grid cache hits, non-mapping cache errors, CSV verification reuse and stale-content mutation coverage.
Not fixed: provenance-safe legacy identity, consistent Sharpe inputs, full-workload caching.
Grid cold/warm: 6.397/0.231s; timings are uncontrolled single observations.
No implementation fixes or commits were made.

---

## Round 1 record (retained)

# Checker report: T-E1 to T-E4

Checker: Codex, not the Maker of this batch. Date: 2026-12-02.
Scope: [Checker card](../06-plans/cards/CODEX_CHECK_T-E1-E4.md) and
[Maker acceptance criteria](../06-plans/cards/T-E1-E4_DEEPSEEK.md).
No production code, tests, frozen specs, thresholds or ledger rows were edited.
No network, broker, MetaTrader, order or credential access was used.

## Reproduction environment

- Baseline: `ee173df3a8c15c8535b40534e391a2c9e51dd593`.
- Candidate: that baseline plus the nine subject files named in the Checker card.
- HEAD advanced to `20faeb5` during checking (D27 approval of the trial-key change).
  All nine subject-file SHA256 values stayed unchanged throughout this check.
- Windows 11 Home Single Language, build 26300; Intel i5-12450H, 8 cores,
  12 logical processors; 8,074,104 KiB visible RAM; Python 3.13.17, project `.venv`.
- Scratch root: `C:\Users\aungp\AppData\Local\Temp\codex_te1_te4_6mz4221x`.
  `scope.json`, `suite_results.json`, `head_results.json`, `candidate_results.json`,
  `probes.json`, `mutations.json`, `grid_reruns.json`, the scripts and per-run logs
  preserve the reproduction details. Scratch artifacts are local, not committed.
- Source snapshots were made offline. Immutable spec/MT5 manifest inputs and
  datasets were copied byte-for-byte from the working checkout to preserve
  Windows line endings. Existing local lifecycle evidence was also supplied.
- Application caches were cleared before the first timed function invocation;
  its repeat ran in the same interpreter. OS disk caches were not flushed.
  Each suite invocation used a fresh interpreter. Benchmarks ran sequentially,
  not concurrently with each other. Other machine load was not controlled.

## 1. Result identity: PASS

Independent cross-version comparisons matched exactly:

| Population | Compared | Result |
|---|---|---|
| Full BTC, ETH, SOL history | All 27 cells per symbol, all fields of each `backtest()` trade in order | 81 of 81 equal |
| BTC anchored walk-forward | All 27 cells on train and test windows of all 10 folds | Equal |
| ETH anchored walk-forward | All 27 cells on train and test windows of all 9 folds | Equal |
| SOL anchored walk-forward | All 27 cells on train and test windows of all 8 folds | Equal |
| BTC selected folds and pooled returns | Actual `run()` result, both timing runs in each version | Equal |
| EdgeLab report | Entire rendered report, both runs in each version | Byte-identical |

The 1,458 fold/cell/window comparisons traced the original `_simulate()` body
with only its returned observation expanded: side, entry index/time/price,
stop, exit index/time/price, initial risk and exact Decimal R. No decision or
calculation was replaced. Canonical serialization preserved Decimal strings,
timestamps and sequence order. Baseline and candidate hashes matched for every
symbol's complete trace, not merely aggregate profit.

`scripts/backtest_trend.py:161` still begins at
`max(entry_lookback, ema_period) + 10`; that code was not changed.
`b1_walkforward.py:64` retains its existing 210-bar warm-up convention;
the split/window logic and boundaries are unchanged. This verifies parity with
the baseline, not an upgrade of the strategy's economic evidence.

## 2. T-E1 identity and migration: FAIL

Relevant code: `src/bybit_ai_exec/ledger.py:119-147`, `:156-164`, `:240-261`;
`scripts/b1_grid.py:64-71`; `scripts/backtest_trend.py:325-329`.

Passing independent probes:

- New-format identical trials: two appended rows, one distinct trial.
- Changing cost version, content hash or parameters changes the new-format key.
- Malformed data digests are covered by the added tests.
- The real ledger remained byte-identical: 121 rows, 49 distinct trials,
  29 in `trend_following`, all 121 rows lacking `data_sha256`.

Blocking findings:

1. **Legacy keys are not preserved.** All 121 row keys differ from HEAD because
   the new implementation unconditionally inserts `cost_model_version` and
   `data_sha256: null` into the hashed object. The fallback promised by the
   docstrings is not implemented. The aggregate count happens to remain 49;
   that does not mean the identities are stable. The test named
   `test_a_row_without_a_data_hash_still_loads_and_keeps_its_old_key` checks only
   loading and a count of one, not equality with the old key.
2. **Replaying existing evidence increases the deflation population.** On a
   scratch copy of the real ledger, `b1_grid.main()` ran twice with explicit
   scratch `--ledger` and `--out` paths and the unchanged BTC H4 dataset:

   | State | Rows | All distinct trials | Trend trials |
   |---|---:|---:|---:|
   | Original history | 121 | 49 | 29 |
   | First current-code replay of the known grid | 148 | 76 | 56 |
   | Identical repeat | 175 | 76 | 56 |

   A one-cell reproduction likewise changes the trend count from 29 to 30.
   The newly hashed representation and the legacy representation are counted
   as separate searches. An explicit, provenance-backed migration/alias policy
   is needed; do not guess the content of unproven legacy data or rewrite rows.
3. **The name remains part of identity.** With identical content hash, costs,
   parameters and spec, changing only `dataset_id` changes the key. The writers
   supply the CSV stem. A renamed copy therefore remains a distinct trial,
   contrary to a content-based identity independent of the file name.

`migration_table()` reports counts but does not supply the old-to-new key
mapping or resolve replay double-counting. Until that is resolved, do not claim
unchanged Deflated Sharpe trial populations after rerunning current scripts.

## 3. T-E2/T-E3 cache integration and invalidation: FAIL

### Partial indicator-cache success

`b1_walkforward.py:174-234` preserves indicator values and short-window reuse.
The BTC walk-forward measurements improved, and every compared trade stayed
identical (checks 1 and 5).

However, `CACHE_MAX_SERIES = 4000` and `_cacheable()` at `:139-159` disable
caching for all three full H4 datasets. BTC has 13,999 bars. Two requests for
its EMA(200) produced 0 hits, 2 misses and 0 stored entries. Both full BTC grid
runs produced zero hits (81 then 162 cumulative misses). Thus the promised
compute-once reuse across full-history grid/PBO cells is not delivered. Do not
remove the guard blindly: the Maker's documented causality-report regression
shows why a better cache ownership/keying design is needed.

### Result cache is not wired into the workloads

Repository search finds no use of `runcache`, `RunCache`, `cache_key` or
`code_version` in the production grid, PBO, backtest or walk-forward callers.
The new module is exercised only by its own tests. Consequently:

- No cross-script result reuse has been implemented.
- A cache-hit/no-ledger-append integration path cannot be demonstrated.
- `SEARCH_SIZE = 27` is metadata, not enforcement of the ledger's search count.
  The test checks that constant, not a subset run against the real accounting.
- `CODE_FILES` at `runcache.py:44-48` omits `scripts/backtest_trend.py`, the
  simulator used by the grid. Before wiring it in, include every actual
  simulation dependency or explicitly scope the cache to another engine.

The helper itself passes independent data/code/parameter/cost-key invalidation
probes, and `var/runcache/` is git-ignored. These isolated successes are not the
integration acceptance criteria.

Additional robustness defect: writing valid JSON `[]` to an entry makes
`RunCache.get()` raise `AttributeError` at `runcache.py:145`, instead of treating
the invalid payload as a miss. The existing corruption test covers malformed
JSON only. Any consumed cache needs payload validation before trusting results.

## 4. T-E4 load once and output parity: FAIL (partial implementation)

The complete M1/M3 V0 report was generated to scratch output in each version
with `no_ledger=True`. Output SHA256 is identical:
`11a4d1d4cee9636f030d6b0477e9c1b1d213585e2766cfb73cbdf3b6c7da3203`.

Independent call counting found:

| Version | CSV parses | `verify_bars` calls |
|---|---:|---:|
| HEAD | 2 | 2 |
| Candidate | 1 | 2 |

Parsing is reused, but verification still runs per method at
`scripts/three_methods_v0.py:265`. The card requires parse **and verify** once.

Different files were correctly distinguished in an independent loader probe
(close values 101 and 201). However, replacing a file with same-size content
and preserving its timestamp returned cached close **101** while a fresh parse
returned **102**. The key at `scripts/stop_distribution.py:69` uses only path,
size and mtime; it does not detect that content change. Fix the freshness
contract or use verified immutable run inputs/content identities. The tests
currently exercise only a replacement whose size changes.

## 5. Timings: measured; mixed outcome, not a blanket speedup

Seconds, first invocation / repeat. Function timings include wall time only
in this table; process CPU measurements are in the scratch JSON.

| Workload | HEAD | Candidate | Observation |
|---|---:|---:|---|
| Full suite, subprocess wall time | 136.84 / 207.98 | 137.91 / 105.51 | Substantial baseline variation; candidate adds 25 tests |
| BTC 27-cell backtest grid | 0.969 / 1.148 | 1.398 / 1.346 | Not faster in these measurements; zero candidate cache hits |
| BTC walk-forward | 9.214 / 10.965 | 6.743 / 6.594 | Faster; identical selected folds and pooled R |
| BTC EdgeLab build plus render | 63.084 / 81.342 | 50.998 / 48.907 | Faster observed; report bytes identical |
| M1+M3 Binance BTC V0 functions | 20.867 / 26.759 | 14.585 / 12.335 | Faster; evaluated cells identical |

The grid timings exclude ledger/report I/O. Dataset loading is outside the
grid/walk-forward/build measurements. The screen includes its own loading.
These are two observations on one laptop, not controlled performance guarantees.

The previously reported 208-second candidate suite versus approximately
110 seconds cannot be attributed to the batch from those numbers alone:
unchanged HEAD itself took 208 seconds here. In HEAD run 2 the scanner test
took 81.59 seconds and the walk-forward determinism test 44.16 seconds.
Candidate run 1's largest durations were scanner 19.94 seconds, the added
cold/warm walk-forward test 17.88 seconds and determinism 16.67 seconds.
The measurements support both workload-level improvements and significant
run-to-run variation; they do not establish a single causal explanation for
the earlier suite result.

## 6. Scratch mutation checks: FAIL for T-E4 coverage

Only scratch source copies were mutated; original work was not edited.

| Card | Mutation | Selected existing test result |
|---|---|---|
| T-E1 | Remove data content hash from trial key | 1 failed, 24 deselected: content-identity test catches it |
| T-E2 | Make all series share a constant content key | 1 failed, 24 deselected: distinct-window EMA test catches it |
| T-E3 | Remove code hash from result-cache key | 1 failed, 24 deselected: component-invalidation test catches it |
| T-E4 | Remove resolved file path from CSV-cache key | **3 passed**, 22 deselected: all existing loader-cache tests survive |

The T-E4 tests need two files with equal size and timestamps but different
contents to prove file separation, as well as a same-stat replacement case.
The current green suite does not guard these behaviours.

## 7. Scope and evidence integrity: PASS

- Only the nine scoped subject files differ in the submitted implementation.
- Specs, gate thresholds, order-path files and existing research ledger rows
  were not changed by the subject diff.
- Before/after SHA256 comparison of 99 existing files under `data/`, `specs/`
  and `docs/evidence/` found **zero changes** during this check.
- All grid replays, result generation and mutation writes used scratch paths.
- No check reordering (T-E6) was introduced.
- The only repository file created by this Checker is this report.

## 8. Suite and documentation results

Full-suite command: project `.venv` Python, `-m pytest tests -q --durations=10`,
run in the isolated HEAD/candidate source snapshots. No test selection filter.

| Snapshot/run | Exact pytest result |
|---|---|
| HEAD first | 1354 passed, 2 skipped in 136.01s |
| HEAD repeat | 1356 passed in 206.77s |
| Candidate first | **1381 passed in 136.33s** |
| Candidate repeat | **1381 passed in 104.07s** |

The first HEAD run lacked two git-ignored lifecycle evidence files and skipped
their readback checks; the existing files were then copied into both snapshots.
Both candidate runs and the HEAD repeat include them. No lifecycle drill ran.

Discarded setup attempt, reported explicitly: an initial raw Git-archive
snapshot produced **2 failed, 1352 passed, 2 skipped in 110.80s** due to
line-ending-dependent pinned JSON/spec hashes. The two corresponding tests
passed in the actual checkout and then passed in the corrected scratch
snapshot. That attempt is excluded from the comparison table, not attributed
to the candidate. Its follow-on run was stopped before restarting corrected
measurements. A separate scratch screen initially used the invalid symbol
`BTC`; it raised `KeyError` before completing and was rerun with `BTCUSDT`.

`python scripts/check_docs.py` before creating this report:
**0 broken link(s), 0 orphan document(s)**, exit 0. This report is the sole new
Checker artifact; if it is not yet linked from the documentation index, the
Planner should add the incoming link when recording this FAIL. That index edit
is outside this Checker's permitted file scope.

After writing this report, the same command returned exit 0 with
**0 broken link(s), 1 orphan document(s)**: this newly created report is the
orphan. No other document became unreachable.

## Handoff

FAIL: return T-E1..T-E4 to the Maker; do not accept or commit this batch as complete.
Blocking checks: 2 (identity/migration), 3 (cache integration), 4 (verification/freshness), 6 (loader mutation survives).
Trade parity passed across 81 full-history cells and 1,458 fold/cell/window cases.
Candidate suite passed 1,381 tests twice; green tests do not resolve the blockers.
Walk-forward improved to 6.74/6.59s; full grid was slower at 1.40/1.35s with zero hits.
All protected evidence and subject files stayed unchanged; no fixes were made.
