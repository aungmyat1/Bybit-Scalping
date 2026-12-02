# Check: MT5 strategy database (T-X1, D25)

**Verdict: FAIL (S2 completeness). S1, S3, S4, S5, S6 PASS.**

Checker: temporary stand-in (D10/D12, ROLES.md section 2). I did not write the work. I made no git writes, did not launch MT5, used no network and did not read .env. Scratch files are under `scratchpad/chk_sdb` only.

Subject (untracked): `mt5/strategies/strategies.json` (32 candidates: BLOCKED 23, CLOSED 9, READY 0), `mt5/strategies/requirements/*.md` (14), `src/bybit_ai_exec/mt5_strategies.py`, `tests/test_mt5_strategies.py`, `docs/05-operations/MT5_STRATEGY_DATABASE.md`, plus one link line in `MT5_BACKTEST_PROCEDURE.md`.

## S1 No invention: PASS

A scratch script (`chk_sdb/s1.py`) went through all 32 records and compared each one with the clones. I then checked by hand any field the script could not parse.

- **Hashes.** Every `source_contract` and `mt5_ea` sha256 matches the file it cites: ASW 1.2.0/1.1.1.3 contracts, crypto sweep-retest 1.1.0, LSMC 1.1.1.3, ag-edgelab MTFCS V1/V2/V3, AsianSweep5R, SweepRetest, LSMC, EMAPullback, and this repo's specs. The `data_admission.csv` hash (22028cfa...) and the candidate_ledger hash also match.
- **Status values.** All of these appear in the files cited:
  - LOGIC_FREEZE / NOT_VERIFIED (ASW 1.2.0)
  - CANDIDATE_PENDING_OWNER_CONFIRM (ASW 1.1.1.3 line 5, LSMC)
  - RESEARCH_ONLY_CONTRACT and `EDGE_VERIFIED: false` (crypto line 227)
  - RESEARCH_SHADOW (edgelab MTFCS yaml line 5)
  - C4 TEST (REGISTRY-v4 line 8)
  - THREE_METHODS_DECISION rows 31-45 (NOT_RUN, INSUFFICIENT_EVIDENCE, BLOCKED, SEMANTICS_UNRESOLVED)
  - the ledger entries for MTF_CONTROL_SHIFT_V1 and LIQUIDITY_SWEEP_RETEST_V1
- **Magic numbers.** 114498511/12/13/24/25/31-35 equal the `magic` fields in the mt5-1144985 `engineering/backtest_package/registry.json` units. Records without a number give a reason.
- **Exposure windows.** 2026-01-01..2026-09-30 and 2026-11-01 come from registry.json lines 29-34, which write them as `2026.01.01`. Only the date format was changed. THREE_METHODS_FX_GOLD_EVIDENCE lines 73-77 and 315 back the 2017 and 2025 windows.
- **Closed reasons.** Each one quotes its cited spec or document.
- **VT BTCUSD.** `data_admission.csv` row BTCUSD gives owner_verdict REJECT, DATA_FAIL 2.6448%, and no ticks on 2025-11-08/09. This matches the DB.
- **ETHUSD.** The row gives owner_verdict EXCLUDED with a header-only export (first_tick NOT_EXPORTED). This matches the DB.
- **LSMC.mq5.** The file in the clone hashes to 180b66adef54..., which is the value in the DB. The package `registry.json` line 8 still records 4badb0db7e70... The AI_COLLABORATION_LOG lines 2701/2732 show the change from 4badb0db to 180b66ad (M-20261114-13). The DB's DRIFT note states this correctly. The ex5 hash ebfdf603... is in the mt5-1144985 evidence (M-20261114-27 readiness.json).

I found no field without a source.

## S2 Completeness: FAIL

The sources contain these items, and the DB does not include them. MT5_STRATEGY_DATABASE.md does not record why they are left out, even though it claims to list "every ... candidate".

1. EA `MQL5/Experts/P1144985/P1144985_ChatExec.mq5` (with versions v019_1, v020, v021 and a .ex5). This is strategy code 5=CHAT in the magic rule. It is mentioned only as a dependency for split exits.
2. ag-edgelab `candidate_ledger.json` candidates that have no record:
   - TARGET_POLICY_C3_V1
   - SESSION_TRADE_V2_v2.0.0
   - ST_SESSION_SWEEP_CONTINUATION_V1@1.0.1
   - ST_CRYPTO_MTF_SMC_V1
   - DEV_SCREEN_LANES (7 lanes)
   - ST_ASIAN_LIQUIDITY_DISPLACEMENT_V1, V2@2.0.0 and V2@2.1.0
   - GEN2_ALD_V1_MULTIYEAR_DEV_R1

   Most of these are probably closed or rejected, but by the document's own purpose they should be listed as CLOSED so nobody tests them again.
3. This repo's `specs/lsmc-crypto-v1.json` and `specs/m3-crypto-sweep-retest-v1.json`. Neither is cited anywhere in the DB.
4. Lower priority: the package unit `PROBE_EURUSD` (TesterProbe) and the ManualManager EAs. These are not strategies, so leaving them out is acceptable, but the reason should be stated.

## S3 Readiness logic: PASS

- READY count is 0. I checked by hand that every BLOCKED record lists each non-HAVE item in `blockers`.
- `compute_readiness` returns CLOSED before anything else for `closed: true`, and no CLOSED record has a requirements doc.
- I ran these on scratch copies:
  - Forcing S1_FX_EURUSD to READY with blockers=[] gives "readiness READY_FOR_DEV_RUN but requirements give BLOCKED" and "...MISSING not listed in blockers".
  - Forcing a CLOSED record to READY is refused.
- The 14 requirements files are exactly the 14 `requirements_doc` entries. The validator compares each one with its rendered output byte for byte, and all 14 are current.

## S4 Mutations (scratch copies of the package, `chk_sdb/<name>`): PASS

| Mutant | Result |
|---|---|
| control (unmodified copy, ROOT pinned to repo) | 10 passed |
| M1 allow READY with MISSING (drop both guards) | 2 failed: test_ready_with_missing_item_is_refused, test_all_have_computes_ready |
| M2 skip hash check | 1 failed: test_duplicate_id_and_hash_mismatch |
| M3 allow duplicate ids | 1 failed: test_duplicate_id_and_hash_mismatch |
| M4 (mine) ignore `closed` in compute_readiness | 1 failed: test_repo_database_validates |

Observation: M2 and M3 are caught by the same combined test. Splitting it in two would make each failure clearer.

## S5 Scope: PASS

`git diff` and `git status` show no change to `mt5/backtest`, `specs`, the `src` tracked files or the mt5_backtest tests. The only change to MT5_BACKTEST_PROCEDURE.md is the one link line (+2 lines). There is no ledger or order-path change.

## S6 Commands: PASS

- `python -m bybit_ai_exec.mt5_strategies validate --mt5-repo <clone> --edgelab-repo <clone>` prints `OK {'READY_FOR_DEV_RUN': 0, 'BLOCKED': 23, 'CLOSED': 9}` and exits with rc 0.
- Without the clones it prints only WARNs (hash not checked) and still exits with rc 0.
- `.venv\Scripts\python -m pytest tests -q` gives 1356 passed (122 s). `tests/test_mt5_strategies.py` alone gives 10 passed.
- `scripts/check_docs.py` reports 0 broken links and 0 orphan documents.

## Required to clear

Do either of the following for each item in S2:

- add the item as a record (CLOSED where the source closed it), or
- add an "excluded from the database, with reason" table to MT5_STRATEGY_DATABASE.md.

Then re-run the validator.
