# Evaluation entry-point inventory (T-I7, D41 Card B, B-1)

Generated from the registries in [`accounting.py`](../../src/bybit_ai_exec/accounting.py):
`ENTRY_POINTS` for scripts and `LIBRARY_ENTRY_POINTS` for importable functions.
Do not hand-edit the tables; change the registries. Two tests assert that every
script in `scripts/` is registered or explicitly declared non-evaluating, and
that every registered library key resolves to a real callable.

## Three states, not two

An earlier version of this document used two states and labelled selection and
development scoring `non_trial` on the reasoning that "no candidate is frozen
yet". **That was wrong.** Selecting 27 cells on a train window is a parameter
search whether or not a candidate is frozen afterwards, and labelling it
non-trial hid the search from the deflation. Correction 5 of the rework applies:

| State | Meaning |
|---|---|
| `counted` | A parameter search over data. A row is written when a ledger path is supplied. |
| `unrecorded` | A parameter search whose **run** wrote no row, printed as `UNRECORDED: …` with the reason. It is still a trial; it just is not in the file. |
| `non_trial` | Not a parameter search at all: report assembly from rows, a loader, a drill, a data check, or an engineering-only MT5 run. |

`NON_TRIAL: not counted` and `UNRECORDED: this search was not written to any
ledger` are different sentences on purpose, and a test asserts they differ.

<!-- generated from the registries; do not hand-edit -->

<!-- generated from the registries; do not hand-edit -->

### Script entry points

| Script | State | Reason |
|---|---|---|
| `b1_edgelab_report.py` | counted | the EdgeLab diagnosis CLI. It appends one ledger row per searched cell: the 55/20/200 reference cell AND the EMA-gate-off counterfactual, which is a distinct evaluated variant over the rejected setups (kept separate from the taken trades and never pooled). The reference row uses the ESTABLISHED identity fields (`spec_sha256='b1-trend-following-v1'`, params entry/exit/EMA only), the same ones `b1_grid.py` and `backtest_trend.py` write, so an identical evaluation reuses the historical identity instead of manufacturing a new trial. Its remaining evaluation events are labelled `NON_TRIAL: not counted` with their relationship and do not raise N: the funnel replay (identity reused), the two robustness passes (the same R series re-scored), the causality attacks and the diagnosis labels (diagnostic). The saved report reconciles every population from the actual run and measures the identities actually added. --no-ledger prints the exact non-trial header and writes no row |
| `b1_grid.py` | counted | B1 27-cell grid: one ledger row per cell, deduplicated by identity |
| `b1_mt5_parity.py` | non_trial | MT5 engineering parity under D25/D28/D29; every result is ENGINEERING_ONLY and never feeds a gate or the ledger |
| `b1_signal_scan.py` | non_trial | operational forward signal scan (D40); its output is the signal log, never research or selection |
| `b1_walkforward.py` | counted | walk-forward re-selects 27 cells on every train window, which is a parameter search. The CLI records one row per (fold, cell) through `cell_evaluation_row` to its --ledger (default the tracked ledger) and prints RECORDED with the count and path; --no-ledger scores without recording and prints NON_TRIAL: not counted with the reason |
| `backtest_trend.py` | counted | B1 baseline: one ledger row per run, --no-ledger prints the non-trial header instead |
| `calibrate_ema_pullback.py` | counted | scans a parameter set over FX bars to produce a stop/target distribution, one row per (pair, target) cell. The CLI records to its --ledger (default the tracked ledger) and prints RECORDED; --no-ledger prints NON_TRIAL: not counted with the reason |
| `calibrate_opening_range.py` | counted | sweeps 3 session windows x 3 range lengths, each scored against 4 targets. The CLI records one row per (variant, pair, target) cell to its --ledger (default the tracked ledger) and prints RECORDED; --no-ledger prints NON_TRIAL: not counted with the reason |
| `fd1b_development.py` | counted | FD-1b BTC H4 B1 full-cell and entry-window populations; every evaluated population including empty cells uses LedgerSink and identity reconciliation on copied ledger and copied provenance. New identities go to an external proposal, never the real ledger |
| `funnel_stages.py` | counted | FD-1a/1b funnel stages score a window and rank pairs for development. That is a search, so it is counted; writes go to a ScratchLedger by default, so the scratch rows are never the tracked ledger and the run states where they went against the tracked ledger rather than claiming to be a non-trial |
| `mt5_monte_carlo.py` | non_trial | MT5 engineering diagnostic under D28/D29; ENGINEERING_ONLY |
| `reality_check.py` | counted | `collect` sweeps session windows x range lengths x targets over every pair, then `reality_check` selects the maximum observed expectancy and bootstraps it. That is a search and a selection |
| `rework3_grid_evidence.py` | non_trial | parity evidence generator: it re-runs an existing grid in a scratch directory to compare engines, and appends nothing anywhere |
| `rework3_mutation_check.py` | non_trial | mutation harness over existing tests; it scores no parameter cell |
| `rule_harness.py` | counted | `collect_cells` sweeps hour x range length x pair x target for the named rule, and `--sweep` then takes the maximum observed mean cell and deflates it. That is a strategy calibration search, not a fixture harness |
| `scalping_feasibility.py` | counted | retired scalping family V0 screen: rows written when the ledger is enabled |
| `stop_distribution.py` | non_trial | mixed module: `load_bars` is a cached bar loader, while `collect_stops` replays the opening-range setup at a fixed range_bars=1/target=2 to measure stop distance. It reports one distribution per symbol for the cost model, fixes no parameter in search of a result, and selects nothing, so it is descriptive. The loader shares this file, so the label names both halves |
| `three_methods_v0.py` | counted | three-methods V0 screen: rows written when the ledger is enabled |
| `walk_forward.py` | counted | rolling-split selection over BOX_BARS x TARGETS is a parameter search. The CLI records one row per (fold, box, target) through the on_evaluation hook to its --ledger (default the tracked ledger) and prints RECORDED; --no-ledger prints NON_TRIAL: not counted with the reason. Every evaluated cell is recorded, including those below the 5-trade selection floor; eligibility is stated in the note, not used to drop the row |

### Library entry points

| Entry point | State | Reason |
|---|---|---|
| `b1_edgelab_report.build` | counted | the EdgeLab diagnosis. It re-simulates the 55/20/200 base cell, replays the frozen rule, runs the A1/A2/A3 causality attacks, re-scores the reference trades under both robustness modes, evaluates the EMA-rejected breakouts with the alignment gate off, and computes the per-rule diagnosis. It emits every event through `on_evaluation(unit, setups=, values=, mode=, treatment=, relationship=, note=, extra=)`. Two events are `treatment='trial'`: the reference cell and the EMA-gate-off counterfactual, a distinct evaluated variant. The rest are explicitly non-trial. A hookless call is refused before the first bar is scored |
| `b1_walkforward._choose_cell` | counted | the 27-cell selection itself; scores all 27 per fold |
| `b1_walkforward._simulate` | counted | the single-cell simulation every caller above is built on. Reaching it directly evaluates one grid cell |
| `b1_walkforward.aligned_block_returns` | counted | re-simulates all 27 cells with consumer='pbo' to build the CSCV block returns: a second full pass over the same grid, so a search. `scripts/b1_walkforward.py` records all 27 through `on_pbo_evaluation`, carrying the block count in the trial identity and the trade-series mean as `expectancy_r`. A hook-less direct call is the caller's unrecorded measurement |
| `b1_walkforward.run` | counted | re-selects 27 cells per train window and emits every one through `on_cell_evaluation`. A hook IS the accounting: with one, every cell is reported and the caller writes rows; without one the call is the caller's unrecorded measurement, and `require_accounting` exists to refuse that at the boundary a caller controls |
| `costs.round_trip_cost` | non_trial | a cost model, not a search |
| `edgelab.fd1b.evaluate` | counted | FD-1b evaluates frozen B1 parameter cells and causal entry-window populations; a required on_population hook receives each exact-schema Trial, including zero-trade cells. Descriptive replays are not additional trials |
| `edgelab.fd1b_wfe.evaluate` | counted | D45 evaluates all fixed-cell IS/test populations, including empty ones, through on_population; fold plan is persisted first; no selection |
| `edgelab.fd1b_wfe.simulate_window` | counted | one flat-start, causally warmed chronological population; requires on_evaluation, returns completed trades and unresolved setup IDs |
| `edgelab.funnel.diagnose` | counted | scores a candidate against the frozen B1 rule and returns a diagnosis; it is a rule evaluation over data |
| `edgelab.funnel.run_funnel` | counted | replays the frozen B1 rule over bars and returns candidates and trades, which `b1_edgelab_report.build` scores |
| `edgelab.stage1.classify` | non_trial | a re-export of `windows.classify`: it labels a moment by weekend/macro window kind. It reads no bars and scores no cell |
| `edgelab.stage1.dimension_values` | counted | computes the dimension values `score_windows` scores on |
| `edgelab.stage1.score_windows` | counted | FD-1a stage 1 scores every window against the dimensions and cost. It returns a cell table rather than appending rows: the caller (scripts/funnel_stages.py) writes one scratch row per evaluation through its ScratchLedger |
| `edgelab.stage2.rank_pairs` | counted | ranks the pairs stage 1 produced, choosing an order for development. That is a selection over data |
| `gates.evaluate_all` | non_trial | evaluates already-computed gate results; it scores no parameter cell and reads no data |
| `ledger.Ledger.trial_count` | non_trial | counts distinct trials in a ledger; it evaluates nothing |
| `report.trade_moments` | non_trial | descriptive moments of a supplied trade series; it selects nothing |
| `walkforward.anchored_splits` | non_trial | splits bars by date; it scores nothing |


## Gaps closed by this batch

The audit named three bypasses, and the rework found more:

| Bypass | Closure |
|---|---|
| `_choose_cell()` evaluated 27 cells per train window with no ledger row | `on_evaluation` hook; `run(..., on_cell_evaluation=...)` binds the fold; `propose_f5b.py` re-derives 270 BTC rows, and B-3 identity is proven on BTC, ETH and SOL |
| The walk-forward CLI had no accounting hook | `b1_walkforward.py` passes `on_cell_evaluation`, appends one row per (fold, cell) through `cell_evaluation_row` to its `--ledger`, and prints `RECORDED: <n> ... appended to <path>`. `--no-ledger` scores without recording and prints `NON_TRIAL: not counted` with the reason |
| `walk_forward.py` selected parameters with no ledger row | `best_params` and `run` take an `on_evaluation` hook; the CLI records one row per (fold, box, target) and prints `RECORDED` |
| The two FX calibrators swept parameters with no ledger row | Both record one row per scored cell through `cell_search_row`, honouring the same `--ledger` / `--no-ledger` contract |
| Baseline and scalping scripts accepted `--no-ledger` silently | All print `NON_TRIAL: not counted - <reason>` in the report header |
| A test run could reach a CLI's default `--ledger` | Every recording CLI calls `LedgerSink.refuse_under_test()`, which raises when `PYTEST_CURRENT_TEST` is set and the path resolves to the tracked ledger |
| `calibrate_opening_range.py` swept 36 variants but was listed as non-evaluating | Found during this rework by comparing it against `calibrate_ema_pullback.py`; registered as `counted` and wired to the same contract |

Scripts found by an independent search and now registered:
`walk_forward.py`, `calibrate_ema_pullback.py`, `rework3_grid_evidence.py`,
`b1_edgelab_report.py`, `b1_mt5_parity.py`, `reality_check.py`. One more,
`funnel_stages.py`, was caught by the registry test itself.

| `reality_check.py` was labelled non-trial while scoring cells | Now `counted`, accepts `--ledger`, and records all 36 window/range/target cells (synthetic probe) |
| `rule_harness.py` was called a fixture harness | It sweeps hour x range x pair x target and selects the maximum cell; now `counted`, accepts `--ledger`, records all 108 cells, and its exclusive cells are preserved as empty rather than dropped |
| The generic walk-forward wrote 0 rows for 45 evaluated cells | `_rows` no longer filters on the 5-trade floor. Eligibility is stated in the note, so all 45 are recorded (Checker probe reproduced as a test) |
| PBO rows carried a block statistic as `expectancy_r` | The row now carries the recorded trade population's mean R and Sharpe; block statistics are stated separately in the note, and the block count is part of the trial identity |
| EdgeLab recorded nominal 40/10/150 parameters | It now records the real 55/20/200 replay values plus `recent_n`, and its note enumerates the four evaluation units inside the one diagnosis row |
| The inventory drifted from its registries | `accounting.render_inventory_tables()` is the only producer of these tables; a test asserts the document matches it, and a second test forbids reasons that name a stale printed header |
| `stop_distribution.collect_stops` runs a concrete setup | Kept `non_trial`, but the reason now names the actual behaviour (fixed range_bars=1/target=2 stop-distance measurement, reporting one distribution per symbol) instead of claiming it scores no cell at all |

Library entry points were not inventoried at all in the first version. They are
now, because a notebook or a future script can reach `b1_walkforward.run`
without going through a script.

## What this does not do

- This batch appended nothing to `docs/evidence/trials.jsonl`. The recording
  CLIs are wired and their tests append only to temporary ledgers, but the
  tracked ledger is unchanged and byte-identical to HEAD at 121 rows.
  Populating it with the proposal is an owner decision, not something this
  batch performed.
- An earlier Card B rework **did** append 2 rows from a smoke run and restored
  the file by hash-verified truncation. The command, timing and pre-restoration
  bytes were not captured, so historical compliance is **unverifiable**; see
  `T-F5B_PROPOSAL.md`. Matching endpoint hashes are not evidence that nothing
  happened in between. Current state is verifiable and correct.
- It does not prove that every historical search is now counted. It proves that
  every **entry point in this tree** is classified and that the walk-forward's
  BTC selection is re-derivable. ETH and SOL selections are not proposed, and
  any search run before the hooks existed is still missing from the ledger. A
  DSR quoted from the current ledger remains a deflation over an incomplete
  history.
- It does not verify that a reason stays true when a labelled script's scope
  changes. The reason is reviewed then.
