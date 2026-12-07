# Evidence

Generated, dated outputs. Do not edit by hand: rerun the generator. Each file is a
record of a run, so an older file can disagree with the current code; the generator
and its date line are the authority.

| Document | Generator | What it records |
|---|---|---|
| [BACKTEST.md](./BACKTEST.md) | early scalping backtest | Retired scalping backtest |
| [BACKTEST_TREND.md](./BACKTEST_TREND.md), [BTC](./BACKTEST_TREND_BTC_FULL.md), [ETH](./BACKTEST_TREND_ETH_FULL.md), [SOL](./BACKTEST_TREND_SOL_FULL.md) | `scripts/backtest_trend.py` | B1 backtest per symbol with gate verdicts |
| [B1_GRID.md](./B1_GRID.md) | `scripts/b1_grid.py` | 27-cell B1 parameter grid (V3 plateau) |
| [walk-forward/](./walk-forward/) | `scripts/b1_walkforward.py` | B1 walk-forward (V4) and PBO per symbol |
| [CHECK_TA_CODEX.md](./CHECK_TA_CODEX.md) | Checker | Review of the B1 forward machinery |
| [HOLDOUT_EXPOSURE.md](./HOLDOUT_EXPOSURE.md) | Planner | The one-time holdout open: window, result, and what it spends |
| [B1_EDGELAB_DIAGNOSIS.md](./B1_EDGELAB_DIAGNOSIS.md) | `scripts/b1_edgelab_report.py` | B1 funnel and robustness diagnosis (report-only, not a gate) |
| [CHECK_EDGELAB_PORT.md](./CHECK_EDGELAB_PORT.md) | Checker | Review of the EdgeLab port (FAIL: undisclosed robustness deviations) |
| [CALIBRATION_RESULT.md](./CALIBRATION_RESULT.md) | `scripts/calibrate_*.py` | Scalping calibration (retired family) |
| [COSTS.md](./COSTS.md) | `scripts/measure_costs.py` | Measured fees from Demo fills |
| [COST_REALITY.md](./COST_REALITY.md) | analysis memo | Why cost binds at short timeframes |
| [STOP_DISTRIBUTION.md](./STOP_DISTRIBUTION.md) | `scripts/stop_distribution.py` | Stop width distribution and cost in R |
| [DATASET.md](./DATASET.md) | `scripts/verify_data.py` | Data verification |
| [CONFORMANCE.md](./CONFORMANCE.md) | `scripts/conformance.py` | R2 rule-agreement check |
| [READINESS.generated.md](./READINESS.generated.md) | `scripts/readiness.py` | R1 replay-harness result |
| [KILL_DRILL.md](./KILL_DRILL.md), [PROCESS_KILL_DRILL.md](./PROCESS_KILL_DRILL.md), [LIVE_KILL_DRILL.md](./LIVE_KILL_DRILL.md) | `scripts/kill_drill.py`, `process_kill_drill*.py` | Crash and kill recovery drills |
| [LIFECYCLE_EVIDENCE.md](./LIFECYCLE_EVIDENCE.md) | `scripts/lifecycle_scenarios.py` | Order lifecycle scenarios (11 of 12 pass) |
| [PLUMBING_EVIDENCE.md](./PLUMBING_EVIDENCE.md) | plumbing card runs | Stage 1 plumbing evidence |
| [walk-forward/](./walk-forward/README.md) | `scripts/walk_forward.py` | Walk-forward runs by family and timeframe |
| [THREE_METHODS_CRYPTO_V0.md](./THREE_METHODS_CRYPTO_V0.md) | `scripts/three_methods_v0.py` | V0 cost screen for M1 and M3 on BTC (Binance spot proxy) |
| [THREE_METHODS_FX_GOLD_EVIDENCE.md](./THREE_METHODS_FX_GOLD_EVIDENCE.md) | hand-built from ag-edgelab and MT5 records | Evidence map for FX and gold cells |
| [CHECK_T3E_FX_GOLD.md](./CHECK_T3E_FX_GOLD.md), [CHECK_T3E_FX_GOLD_R2.md](./CHECK_T3E_FX_GOLD_R2.md), [CHECK_T3_CRYPTO_V0.md](./CHECK_T3_CRYPTO_V0.md), [CHECK_T3_DECISION.md](./CHECK_T3_DECISION.md) | Checker agents | Independent verification reports for the three-methods cards |
| [CHECK_TA1_B1_SPEC.md](./CHECK_TA1_B1_SPEC.md), [CHECK_TA2_SIGNAL_LOG.md](./CHECK_TA2_SIGNAL_LOG.md), [CHECK_TA_R2.md](./CHECK_TA_R2.md), [CHECK_TA_R3.md](./CHECK_TA_R3.md) | Checker agents | Review rounds for the frozen B1 spec, signal log and scanner (cards T-A1, T-A2) |
| [CHECK_TP1_BACKTEST_SPEED.md](./CHECK_TP1_BACKTEST_SPEED.md) | Checker agent | Identity check of the fast backtest() against the reference (card T-P1) |
| [CHECK_TP2_FIRST_INDEX.md](./CHECK_TP2_FIRST_INDEX.md) | Checker agent | First-examined-index tests for backtest() (card T-P2), two rounds |
| [CHECK_TF1_TF4.md](./CHECK_TF1_TF4.md) | Checker agent | DRY_RUN fail-closed and environment label (cards T-F1, T-F4), two rounds |
| [CHECK_TF2_PREFLIGHT.md](./CHECK_TF2_PREFLIGHT.md) | Checker agent | Preflight gate on confirm --submit (card T-F2, D22) |
| [CHECK_TT1A_DUPLICATE.md](./CHECK_TT1A_DUPLICATE.md) | Checker agent | Duplicate submission refused before the exchange (card T-T1a) |
| [CHECK_TT1B_EXPIRY.md](./CHECK_TT1B_EXPIRY.md) | Checker agent | Ticket expiry, 5 minutes or next H4 open (card T-T1b, D17), two rounds |
| [CHECK_TX1_MT5_BACKTEST.md](./CHECK_TX1_MT5_BACKTEST.md) | Checker agent | MT5 backtest procedure port (card T-X1, D25), two rounds |
| [CHECK_MT5_STRATEGY_DB.md](./CHECK_MT5_STRATEGY_DB.md) | Checker agent | MT5 strategy database (T-X1, D25); completeness fixed by an exclusions table |
| [CHECK_TE0_AUDIT.md](./CHECK_TE0_AUDIT.md) | Checker agent | Validation efficiency audit: measurements and cards T-E1..T-E8 approved; no optimisation approved |
| [REWORK3_GRID_PARITY.md](./REWORK3_GRID_PARITY.md) | `scripts/rework3_grid_evidence.py`, `scripts/rework3_mutation_check.py` | Grid parity evidence for C-1 criterion 9 (Maker; not a verdict) |
| [trials.jsonl](./trials.jsonl) | `ledger.py` | The trial ledger (tracked on purpose) |
| [CHECK_D41_CARD_B.md](./CHECK_D41_CARD_B.md) | Codex verdict record | Final Card B technical PASS; historical breach and proposal decisions remain separate |
| [ACCOUNTING_INVENTORY.md](./ACCOUNTING_INVENTORY.md) | `accounting.ENTRY_POINTS` | Every evaluating script and its accounting state (T-I7) |
| [T-F5B_PROPOSED_ROWS.jsonl](./T-F5B_PROPOSED_ROWS.jsonl) | `scripts/propose_f5b.py` | Proposed ledger rows; nothing appended (T-F5b) |
| [T-F5B_PROPOSAL.md](./T-F5B_PROPOSAL.md) | hand-written | What the proposed rows are and their effect on the DSR trial count |

Raw scenario logs (`lifecycle-evidence.jsonl`, `live-kill-evidence.jsonl`) are
local and ignored by git.

Owner-authorized D41 ledger append: [receipt](D41_APPROVED_APPEND.md).

FD-1b data admission blocker: [scoped recovery audit and acquisition proposal](FD1B_DATA_RECOVERY.md).
