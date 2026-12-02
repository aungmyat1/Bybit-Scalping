# Validation efficiency (T-E0-audit)

Status: MAKER audit and proposal (stand-in maker, D10/D12). Not a Checker PASS.
The Checker approves the **measurements and the proposed cards only**, not any
optimization: each card below needs its own correctness and timing evidence
before it is accepted. Nothing in this card changed production code, specs,
thresholds, gates, ledger rows or existing reports.

## 1. Measured bottlenecks

### Environment and provenance

| Item | Value |
|---|---|
| Git HEAD | `4f7bcde` (branch `restructure`) |
| CPU | 12th Gen Intel Core i5-12450H, 8 cores / 12 threads |
| RAM | 7.7 GB |
| OS / Python | Windows 11 Home 10.0.26300 / Python 3.13.17 (`.venv`) |
| Data sha256 (prefix) | BTCUSDT_240m `A7141E8AFF927EFD`, ETHUSDT_240m `40409EE3BA4667DC`, SOLUSDT_240m `6F5B37E28126FDA4`, BTCUSDT_BINANCE_5m `21396909801B383F` |
| Cache state | No result cache exists in the project. OS file cache warm after the first read; pytest run with `-p no:cacheprovider`. |
| Harness | Scratch script (outside the repo) calling functions directly; ledger test on a scratch ledger. Wall clock = `perf_counter`, CPU = `process_time`. |

**These timings are preliminary, not guarantees**: two runs each, on one laptop,
and the pytest runs overlapped the function-timing harness (CPU contention),
so the suite numbers are upper bounds.

### No side effects (proof)

- `docs/evidence/trials.jsonl`: `git diff --quiet HEAD` exit 0 after all runs
  (sha256 prefix `AE301C399C50633B` before and after).
- sha256 of every `docs/evidence/*.md` recorded mid-benchmark and after: identical
  (0 differences). `git status docs/evidence data` shows only
  `HOLDOUT_EXPOSURE.md`, which was already modified by another session before
  this card started and was not touched.
- No script `main()` was run; only functions, so no `--out`/`--ledger` default
  path was written.

### Timings (seconds; run 1 / run 2; wall, CPU in parentheses)

| Step | Run 1 | Run 2 | Note |
|---|---|---|---|
| Full suite `pytest tests -q --durations=25` | 108.9 | 150.2 | 1346 passed both runs; contended (see above) |
| `load_bars` BTC 240m (14k bars) | 0.26 | 0.25 | ETH 0.21/0.24, SOL 0.28/0.23 |
| `load_bars` BTC 60m | 1.13 | 1.10 | |
| `load_bars` Binance BTC 5m (22 MB) | 4.74 | 4.89 | |
| EMA series, 3 periods (BTC 240m) | 0.06 | 0.06 | |
| Donchian series, 6 lookbacks | 0.12 | 0.14 | |
| `backtest` base cell (fast) | 0.07 | 0.07 | |
| b1_grid, 27 cells, no ledger | 2.18 (2.14) | 2.13 (2.09) | |
| `walkforward.run` BTC | 9.91 | 10.41 | |
| `walkforward.run` ETH | 7.35 | 7.19 | |
| `walkforward.run` SOL | 5.79 | 7.63 | |
| `aligned_block_returns` (PBO, 27 cells) BTC/ETH/SOL | 1.76/1.58/2.52 | 1.77/1.62/2.18 | |
| `b1_edgelab_report.build` BTC 240m | **100.1 (90.0)** | **68.7 (66.5)** | dominant single step |
| `_backtest_reference` vs `backtest`, first 3000 bars | 3.98 vs 0.01 | 4.01 vs 0.01 | reference is O(n^2) |
| three_methods_v0 M1 Binance BTC cell | 11.44 | 10.76 | includes its own 4.7 s CSV parse |
| three_methods_v0 M3 Binance BTC cell | 9.22 | 13.46 | parses the same CSV again |

Slowest tests (run 2): `test_scanner_reproduces_the_backtest_trade_list_on_real_bars`
43.8 s; `test_the_walk_forward_is_deterministic` 23.9 s;
`test_the_walk_forward_never_scores_a_train_window` 12.9 s;
`test_the_summary_counts_only_out_of_sample_trades` 11.1 s;
`test_report_build_does_not_touch_ledger` 3.4 s; the four
`test_backtest_trend_fast` reference slices about 1.7-2.0 s each. The top four
are 92 s of the ~150 s.

### Repeated work found (measured or read in code)

| # | Repeated work | Evidence | Fact / assumption |
|---|---|---|---|
| R1 | `causality_attacks` recomputes the full signal on a prefix for every fired bar plus 200 random bars (A1) and for A2/A3 cutoffs: O(picks x n) | `edgelab/robustness.py:151`; build 69-100 s | Fact (code + time); share of the 69-100 s per attack not yet split |
| R2 | Walk-forward `_choose_cell` re-simulates all 27 cells on every anchored train window, recomputing EMA/Donchian from scratch per window | `b1_walkforward.py:290-311`; 6-10 s per symbol | Fact. Caveat: EMA on a window starting at the window's warm-up is **not** the full-history EMA, so a full-series cache is not automatically equivalent |
| R3 | The 27 cells are simulated three times per symbol across scripts: b1_grid, `aligned_block_returns` (PBO) and each walk-forward fold | grid 2.1 s + PBO 1.8 s | Fact |
| R4 | `walkforward.run` is executed in full by three separate tests (determinism test runs it twice) | durations top 4 | Fact |
| R5 | three_methods_v0 parses and `verify_bars` the same 22 MB CSV once per method | `evaluate_cell` line 262; 4.7 s per parse | Fact |
| R6 | `b1_edgelab_report.build` runs `backtest` and `run_funnel` on the same bars (needed for the equality check; not waste) | line 48-51 | Fact; keep |
| R7 | Reports are regenerated in full on every run; no content-keyed cache | all scripts | Fact |
| R8 | Expensive checks before cheap rejections: in `run(args)` of three_methods_v0, V0 runs after full detection (inherent); B1 scripts run the full grid before any V1 event-count check | read | Partly assumption: savings unmeasured |

### Ledger and reruns (what `ledger.py` does today)

Measured on a scratch ledger: appending the same `Trial` twice writes **2 lines**
but `trial_count()` returns **1** (dedup by `Trial.key()`). The real
`docs/evidence/trials.jsonl` has **121 lines and 49 distinct keys**, so earlier
reruns already appended duplicate rows; the deflation count is not inflated.

Defect for distinguishability: `Trial.key()` hashes only `dataset_id`, `rule`,
`params`, `spec_sha256`. It **ignores `cost_model_version`** (and the result
fields). A trial rerun under `costs-v2` collapsed into the `costs-v1` trial in
the scratch test (count 1, `sharpes()` kept the first-seen 0.2 and dropped 0.4).
Changed execution assumptions are therefore not distinguishable today. This is
the same family as T-F5b (and the T-F5-gates note that the key ignores
`sharpe_r`). Also `dataset_id` is a file stem, not a content hash, so a refreshed
CSV with the same name is the same "dataset".

## 2. Workflow (stages A-G)

```mermaid
flowchart TD
  A["A. Exact rules + implementation check<br/>spec frozen, conformance, causality (T-A*, EDGELAB causality)"] --> B
  B["B. Data quality, V0 cost feasibility, V1 event count<br/>verify_data, gates.v0/v1 (T-S1, T-E3 ordering)"] --> C
  C["C. Fast DEVELOPMENT-only screening<br/>fast backtest, 27-cell grid, V2/V3 on dev data only (T-P1, T-E1, T-E2)"] --> D
  D["D. Detailed execution tests for survivors<br/>fills, signed funding, cost stress, MT5 real ticks (T-V6, T-V7, T-F5a, T-V4, T-X1, T-E5)"] --> E
  E["E. Freeze candidate + evaluation policy<br/>preregistration, block bootstrap method, regime defs (T-V3, T-V5)"] --> F
  F["F. Genuinely unused evidence<br/>exposure ledger refuses scored windows (T-V1, D16 forward window)"] --> G
  G["G. Reconciliation + independent verification<br/>exchange records, parity <= 0.02R, Checker (T-V2, T-V7)"]
  A -- fail --> X["Stage record: FAIL (kept visible)"]
  B -- fail --> X
  C -- fail --> X
  D -- fail --> X
  B -- too few events / missing data --> I["INSUFFICIENT_EVIDENCE<br/>(never NO_EDGE)"]
  D -- incomplete --> I
  F -- window not yet available --> I
  G -- mismatch --> X
```

Rules: every stage writes a status row (PASS, FAIL, INSUFFICIENT_EVIDENCE,
NOT_RUN); a failed or incomplete stage stays in the report; nothing from F is
looked at before E is frozen; INSUFFICIENT_EVIDENCE is never reported as NO_EDGE
(T-V4). Gate mapping: B = V0, V1; C = V2, V3 (development only); D = V2 under
cost stress (T-F5a), V6/V7; E/F = V4 walk-forward and V5 on frozen settings,
forward window; G = parity and reconciliation.

## 3. Task cards

Order (owner-endorsed sequencing): correctness-preserving caching first
(T-E1..T-E4), check reordering later in its own card (T-E6), because reordering
can change recorded rejection reasons and coverage even when trades are
identical. None of these changes a threshold, sample or gate.

| ID | Extends | Scope (files) | Depends on | Acceptance (measurable) |
|---|---|---|---|---|
| T-E1-run-identity | T-F5b | `src/bybit_ai_exec/ledger.py`, tests | owner approval (touches trial key) | Key adds `cost_model_version` and a content sha256 of the data; an identical rerun appends no new distinct trial (`trial_count` unchanged on a re-run of `b1_grid` into a scratch ledger); changed cost model, data bytes or params produce a new key (tests for each); existing 49 distinct keys recomputed and reported as a migration table, no row rewritten |
| T-E2-indicator-cache | T-P1 | `b1_walkforward.py` (`_ema_series`, `_donchian_series`), `scripts/b1_grid.py` | T-E1 | In-process memo keyed by (series identity/sha256, period, window start). Must not change warm-up, fold boundaries, entry eligibility or any per-trade result: per-trade equality (side, entry_utc, r Decimal-exact) for all 27 cells x BTC/ETH/SOL and every walk-forward fold vs current code. Time before/after on `walkforward.run` BTC (baseline 9.9-10.4 s) and grid (2.1 s) |
| T-E3-result-cache | T-P1, T-F5b | new `src/bybit_ai_exec/runcache.py`, scratch-only cache dir | T-E1 | Content-keyed (data sha256 + code version/git blob hashes of the strategy and simulator modules + params + cost model). Tests: changing any one byte of data, code or param invalidates; a hit returns per-trade output identical to a fresh run; a cache hit never appends a ledger row and never counts as a new trial. Reuses B1's 27-cell results across grid, PBO and walk-forward full-history cells. **A subset of those cells is a view of the 27-cell search, not a fresh smaller search**: its trial count stays 27 |
| T-E4-load-once | none (new) | `scripts/three_methods_v0.py`, `stop_distribution.load_bars` callers | no | Parse and verify each CSV once per run; M1/M3 events and V0 table byte-identical to current output in a scratch `--out`; time on Binance run before (about 2 x 4.7 s parse) and after |
| T-E5-fast-vs-detailed | T-V2, T-X1 | spec doc first, then compare script | T-E2 | **Before any comparison**, the card fixes: which fields are compared, allowed differences (e.g. intrabar ordering of stop vs channel exit, fill price on gaps) with tolerances, and the action on disagreement. Python-to-Python agreement does not establish agreement with MT5 |
| T-E6-cheap-first | T-V4 | gate sequence in scripts | T-E1..T-E4 accepted | V1 event count and data checks before grid/attacks. Acceptance: per-trade results identical, and recorded rejection reasons and coverage counts compared before/after with every difference listed and approved; time saved reported separately |
| T-E7-test-speed | T-P1 | `tests/test_b1_walkforward.py`, `tests/test_b1_signal_scan.py` | T-E2/T-E3 | Session-scoped fixture computes `walkforward.run` once per symbol for the three tests; equivalence test keeps the real-bars full comparison. Suite time before/after on an uncontended run of `pytest tests -q`; same test count, no assertion weakened |
| T-E8-attack-cost | EDGELAB_PORT causality | `edgelab/robustness.py` | T-E5-style criteria written first | Profile build (69-100 s) per attack; any speedup keeps the same sampled indices, seed and pass/fail detail strings |

### MT5 point (T-X1)

T-X1 status: tooling authorized (D25); **runs are not**. This card proposes, and
launches nothing: no Tester launch. MT5's faster modes ("1 minute OHLC", "Open
prices only") generate synthetic price paths inside a bar, so they are not final
evidence for intrabar stops, targets or pending orders unless suitability is
demonstrated (MetaQuotes, "Real and generated ticks":
https://www.metatrader5.com/en/terminal/help/algotrading/tick_generation).
`MT5_BACKTEST_PROCEDURE.md` already requires model 4 (every tick based on real
ticks) for evidence. Fast modes may be used only for stage C screening, labelled
DEVELOPMENT.

Proposed pilot (spec only, owner to choose): one strategy, B1 trend-following
**Prerequisites (Checker A6):** the B1 MT5 unit is BLOCKED because no EA exists. Before this pilot: a B1 EA that matches the Python rules trade for trade, a registry entry with frozen .ini/.set, the owner inputs listed in the T-X1 roadmap row, the T-E5 tolerances, and an owner-approved run. An MT5 broker symbol is a separate claim from the Bybit perpetual.

base cell (entry 55 / exit 20 / EMA 200) on one symbol with the broker's real
tick history, model 4, over a development window already exposed (no unused
evidence spent), with the T-E5 difference definitions written first, comparing
trade list and per-trade R to the Python fast backtest.

## 4. What this does not change

- Coverage, sample sizes, thresholds, gates, exposure windows: unchanged.
- Computational savings (seconds) are reported separately from statistical
  power. Faster runs add no trades and no independent evidence; the B1 sample
  is as small as before.
- A cache hit is not a new experiment and a re-run is not new evidence.
- **B1 remains INSUFFICIENT_EVIDENCE**, not approved for strategy trading.

## 5. Owner decisions required

| Decision | Recommendation |
|---|---|
| Approve changing the trial key (T-E1) to include cost model and data content hash | Yes; keep old rows, publish a migration table, no rewrite |
| Where the result cache lives | Untracked local dir (e.g. `.cache/validation/`), git-ignored, never under `data/` or `docs/evidence/` |
| Approve T-E6 reordering after caching lands | Yes, but only with the rejection-reason diff approved by the Checker |
| MT5 pilot choice (T-X1) | B1 base cell, one symbol, model 4, exposed development window; blocked until a parity-checked B1 EA, frozen registry entry, owner inputs and T-E5 tolerances exist (separate claim from Bybit); spec only until the owner says run |
| Priority vs the ORDER row in ROADMAP | Run T-E1, T-E4, T-E7 alongside T-V7/T-V6 (no evidence impact); T-E2/T-E3 after T-E1 |
