# CHECK: T-X1 MT5 backtest procedure (D25)

**Verdict: FAIL (minor, fixable). M2, M3, M5 and M7 pass. M1, M4 and M6 each fail on one documentation or test gap. No safety refusal was found broken.**

Checker: temporary stand-in CHECKER (D10/D12, ROLES.md section 2). I did not write the work under review. Date: 2026-12-02.
Subject (untracked): `src/bybit_ai_exec/mt5_backtest.py`, `mt5/backtest/*`, `mt5/backtest/tools/mt5bt.py`,
`docs/05-operations/MT5_BACKTEST_PROCEDURE.md`, `tests/test_mt5_backtest_package.py`, `tests/test_mt5_backtest_collect.py`.
Read-only sources: the scratch copies of `mt5-1144985/engineering/backtest_package` and `ag-edgelab`.
Method: I wrote my own synthetic probes (`chk_tx1/checker.py`) and a mutation runner (`chk_tx1/mutate.py`), and ran both on scratch copies only. Nothing launched MT5 and nothing used the network.

## M1 Fidelity: FAIL (documentation)

- **Ported or adapted, and matching the source:** registry, gate status, run matrix, run segments, frozen .ini/.set with sha256 and a freeze record, manifest (`build_manifest.py`), package validation (`validate_package.py`) and per-check readiness (`stage_minus2_readiness.py`). The ini uses Model=4, Optimization=0, ForwardMode=0 and ReplaceReport=0, and a `.set` optimisation flag `Y` is refused.
- **Launch:** the source's `launch_engineering.ps1` (`Start-Process $TerminalPath /config:`) was correctly **not** ported. Searching the subject for `terminal64|subprocess|startfile|Popen|os.system` finds only the two docstrings that say these are never launched. `gate_status.mt5_launch_allowed` is always false, and `validate` checks it.
- **Collect is a re-design, not a port.** The source `collect_run.py` reads CSVs the EA writes (`deals_csv`, `funnel_csv`, `simlimits_csv`) plus `tester_ini` and `tester_log`. It also has `combine_runs` (combining segments and writing `boundary_positions.csv`) and a per-segment `server_utc_offset` column in `run_segments.csv`. The port parses the Tester report (HTML or SpreadsheetML) instead. None of these items is ported: combine/boundary positions, the funnel and simlimits CSVs, tester log capture, the per-segment UTC offset (moved to a `gate_verdict` argument), and readiness's EA-source input cross-check (`source_inputs`).
- **Finding:** neither D25 nor `MT5_BACKTEST_PROCEDURE.md` has a "ported / adapted / not ported" list. D25 says "run collection" is ported, but its behaviour differs from the source. Add an explicit list.

## M2 Reconciliation: PASS

My own report: one BTCUSD short of 2.0 lots, two partial closes, an `in/out` reversal into a long, a scale-in of 0.5 and a final close of 1.5. It includes a swap credit (+1.25) and a commission credit (+0.40). Net is 113.28.

- **HTML (UTF-16) and SpreadsheetML:** both parse. Reconciliation is exact: 113.28 = deal sum = trade sum.
- **Trades:** two trades, short then long. The short has `partial_closes=2`, swap +0.88 and commission -8.60, all signed. The long's volume is 1.50.
- **Refusals:** a total off by +0.01 or -0.01 is refused in both formats ("does not reconcile"). A position left open at the end is refused ("still open").
- **Existing run folder:** refused ("never overwritten"), and the existing file is left unchanged.

## M3 Exposure: PASS

- **Window refusals:** each of these refuses with the right reason: a SEEN window, an unregistered window, an OPENED window, a VAL window that overlaps another SEEN window of the same unit, a window that touches a `protected_periods` entry, and a window that overlaps EdgeLab's consumed OOS window.
- **Segment ordering:** VAL before DEV is refused, and overlapping DEV and VAL are refused.
- **Second collect:** after a VAL collect, a second collect of the same window under a new run_id is refused ("OPENED"), and no folder is written for it.
- **Ledger snapshot:** I recomputed the sha256 of `candidate_ledger.json` and got `cfd6ade5ec8ee48886be6ea1e065b7d9e5f722bfc3084ef4818964cfac426a90`, which equals `source_sha256`. The ledger has 11 records, and the snapshot lists all 11 candidates in the same order. A fresh `snapshot_edgelab_ledger()` equals the committed file except for the added `note` key. The consumed window is 2017-09-01 to 2017-12-01 (TARGET_POLICY_C3_V1 and SESSION_TRADE_V2).

## M4 EdgeLab mapping: FAIL (minor)

- **What passes:**
  - The required fields (`trade_id`, `executed_at`, `r`, `regime`) and the optional fields `gross_r` and the four `*_cost_r` fields match `ag_edgelab/verification/evidence.py` `TradeOutcome`.
  - A missing `money_per_r`, regime classifier or UTC offset gives `INSUFFICIENT_EVIDENCE`.
  - With robustness forced to PASS: DEV plus friction authority gives no EDGE_VERIFIED, and VAL without friction authority gives no EDGE_VERIFIED. Only HOLD with friction authority gives EDGE_VERIFIED. FAIL gives NO_EDGE.
  - Costs carry the `MODEL:` label, and signed swap and commission stay inside `r`, with the cost fields set to None. Converting server time to UTC is correct (UTC = server time minus the offset).
- **Finding 1:** `to_edgelab_trades` adds `side` and `symbol` to every dict. `TradeOutcome` has `extra="forbid"`, so `TradeOutcome(**d)` would reject these dicts, although the code calls them TradeOutcome dicts.
- **Finding 2:** `market_state_sha256` (optional) is not listed in `EDGELAB_FIELD_MAP`.

## M5 Governance: PASS

- **B1:** BLOCKED with a reason. Its `symbol`, `ea_path`, `ea_sha256` and `data_source_id` are null, `parameters` is `{}`, and the matrix row is TBD. No segments, `frozen/` or `evidence/` exist, so no EA or result was invented.
- **D0 path:** `config.data_admission_csv` is null, and with it null every unit is refused. The owner verdicts `REJECT`, `admit_pending` and empty are each refused; only `ADMIT` passes.
- **Diff:** `git diff --name-only -- src scripts config tests data` is empty. Modified tracked files are docs only. There are no spec, threshold, ledger-row or order-path changes.

## M6 Mutations (scratch copies): FAIL (one surviving mutant)

| Mutant | Result |
|---|---|
| control | 30 passed |
| reconciliation equality removed | killed (`test_reconciliation_refuses_one_cent_off`) |
| run-folder overwrite allowed | killed (`test_collect_dev_run_writes_versioned_record`) |
| SEEN window accepted | killed (`test_val_window_exposure_refusals`) |
| own: `protected_periods` check disabled | **SURVIVED: 30 passed** |
| own: open-at-end refusal removed | killed (`test_open_position_at_end_refused`) |

The protected-period refusal works (M3 probe), but no test covers it.

## M7 Commands: PASS

- `.venv\Scripts\python -m pytest tests -q`: **1342 passed**.
- `python mt5/backtest/tools/mt5bt.py validate`: `VALID`, rc 0.
- `python scripts/check_docs.py`: 0 broken links and rc 0, but it reports **1 orphan: `docs/05-operations/MT5_BACKTEST_PROCEDURE.md`**. It should be linked from the docs index.

## Required fixes

1. List what is ported, adapted and not ported (M1 items) in the procedure doc or D25.
2. Drop `side`/`symbol` from the TradeOutcome dicts, or rename the output so it is not called a TradeOutcome. Add `market_state_sha256` to the map as unmapped/None.
3. Add a test for the `protected_periods` refusal.
4. Link `MT5_BACKTEST_PROCEDURE.md` from the docs index.

## Round 2 (re-check after the Maker's fixes)

**Verdict: PASS with one test gap. M1, M4 and M6 are resolved.**

- **M1: PASS.** The ported/adapted/not-ported table matches the source package. Collect is marked Adapted (it parses the report instead of the EA's CSVs). combine_runs and boundary positions, funnel/simlimits, the tester log, `launch_engineering.ps1` and the EA-source readiness check are each marked Not ported.
- **M4: PASS.** `to_edgelab_trades` now emits exactly the 10 `TradeOutcome` fields, compared by name against `evidence.py` (pydantic is not installed in the venv). The cost fields are None. Note: the map marks `market_state_sha256` as required, but in EdgeLab it is optional. That is stricter than EdgeLab, which is acceptable.
- **M6: PASS.** The `protected_periods` mutant is now caught by `test_protected_period_refused`. Control: 33 passed.
- **server_utc_offset handling is correct; its test coverage is not.** A record offset of "3" gives `executed_at` = server time minus 3 h, and `gate_verdict` falls back to the record's offset. However, a mutant that drops the per-segment offset in `collect_run` **survives (33 passed)**. Gap: add a test that collects with a `server_utc_offset` column and checks the record and `executed_at`.
- **M7:** 1345 passed. `validate` reports VALID. check_docs: 0 broken links; the only orphan is this check file.
