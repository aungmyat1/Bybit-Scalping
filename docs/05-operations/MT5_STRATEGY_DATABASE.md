# MT5 strategy database (T-X1, D25)

Maker record. It is not a Checker PASS and approves nothing. No Strategy Tester run is started by an agent ([D25](../01-charter/DECISIONS.md)); see [MT5_BACKTEST_PROCEDURE.md](MT5_BACKTEST_PROCEDURE.md).

## Purpose

One place that lists every strategy x instrument x timeframe candidate that could be backtested in MT5, drawn only from the owner's read-only sources (`mt5-1144985`, `ag-edgelab`) and this repository. It records each source status as copied, the windows already used, the D0 data admission, and what is still missing before a DEV Tester run. Closed and superseded candidates are listed too, so that nobody tests them again.

## Files

| Path | Role |
|---|---|
| `mt5/strategies/strategies.json` | The database (schema `BYBIT_MT5_STRATEGY_DB_V1`) |
| `mt5/strategies/requirements/<id>.md` | Generated checklist per open candidate that has a contract and could become runnable |
| `src/bybit_ai_exec/mt5_strategies.py` | Loader, readiness rule, validator, renderer |
| `tests/test_mt5_strategies.py` | Tests |

The database links to `mt5/backtest/registry.json` only by reference (`registry_unit`); it never edits that registry, its gate file or its tests.

## Fields

`id`, `name`, `family`, `version`; `source_contract` {repo, path, sha256} (repo is `this`, `mt5-1144985` or `ag-edgelab`); `instruments`, `timeframe`; `mt5_ea` {repo, path, sha256, note} or null; `magic` {value, source or reason} from the mt5-1144985 identity rule (114498500 + strategy*10 + symbol); `status` (contract status, edge status, MT5 gate unit status, EdgeLab ledger verdict, this repo's verdict, each with its source file; a null value carries a reason); `exposure` (windows already used or sealed, with source); `data_admission` (VT symbol, verdict, `data_admission.csv` row id, scope); `unresolved_semantics`; `closed`; `readiness`; `blockers`; `requirements` (item, state HAVE / MISSING / OWNER, source); `requirements_doc`; `registry_unit`.

## How readiness is computed

`compute_readiness`: CLOSED if the candidate is closed; otherwise READY_FOR_DEV_RUN only when it has no blocker, all 16 required items are present and every item is HAVE. Anything else is BLOCKED. The validator refuses a READY candidate with any MISSING or OWNER item, a non-HAVE item that is not in `blockers`, a null status or magic without a reason, duplicate ids, a source or EA whose sha256 does not match the clone (when a clone is given), an unknown `registry_unit`, and a requirements file that is out of date.

```
.venv\Scripts\python -m bybit_ai_exec.mt5_strategies validate --mt5-repo <clone> --edgelab-repo <clone>
.venv\Scripts\python -m bybit_ai_exec.mt5_strategies render
```

Without clone paths, external hashes are skipped with a warning; files in this repo are always checked.

## How to add a strategy

1. Find the contract in a source repo; copy its path and sha256. Do not invent an EA, a window or a status: unknown is null with a reason.
2. Add one record per instrument x timeframe, with the requirement items and their states.
3. Put every non-HAVE item in `blockers` as `item: STATE`; set `readiness` to what `compute_readiness` gives.
4. Run `render`, then `validate` with the clones, then the test suite.

## Candidates (32: READY_FOR_DEV_RUN 0, BLOCKED 23, CLOSED 9)

| Candidates | Readiness | Top blocker |
|---|---|---|
| ASW5R v1.2.0 x EURUSD, GBPUSD, USDJPY, XAUUSD (M15) | BLOCKED | No Tester .set, no unit in a backtest registry, no Python parity reference; DEV/VAL/HOLD dates not selected; commission OPEN |
| S1 FX SweepRetest x EURUSD, GBPUSD, USDJPY (M5) | BLOCKED | No contract (rule text) for FX SweepRetest; MT5 unit BLOCKED_D0 |
| S2 crypto sweep retest x BTCUSD (M5) | BLOCKED | VT BTCUSD is D0 REJECT |
| S2 crypto sweep retest x ETHUSD (M5) | BLOCKED | VT ETHUSD EXCLUDED (header-only export) |
| S3 LSMC x GBPUSD, USDJPY, BTCUSD, ETHUSD (M5) | BLOCKED | EA source sha256 in the clone differs from the engineering package registry; DEV window 2025-01-02..2025-09-29 already used for the FX symbols; crypto symbols not admitted |
| S3 LSMC x EURUSD (M5) | CLOSED | v1.31 closed INSUFFICIENT_FEASIBILITY (3 positions vs 300); VAL/HOLD sealed |
| MTF control shift V2, V3 x 4 symbols (M15) | BLOCKED | No MT5 EA |
| MTF control shift V1 x 4 symbols | CLOSED | EdgeLab DEV_REJECTED |
| EMA pullback (EA only) | BLOCKED | No contract, instruments or timeframe |
| B1 BTC H4 | BLOCKED | No EA; trade-for-trade parity with `scripts/backtest_trend.py` required; no broker symbol (VT BTCUSD D0 REJECT) |
| ASW5R v1.1.3; M1 x BTC; ORF BTC M15; scalping feasibility | CLOSED | Superseded, CLOSED_V0, closed scalping family |

## Excluded or not yet recorded

| Item | Source path | Reason |
|---|---|---|
| ChatExec EA (strategy code 5, magic 114498551-56) | mt5-1144985 `MQL5/Experts/P1144985/P1144985_ChatExec.mq5` | Manual CHAT execution lane, not a strategy rule; not a backtest candidate |
| TARGET_POLICY_C3_V1 | ag-edgelab `config/governance/candidate_ledger.json` | CLOSED by source: REJECTED_OOS / NO_EDGE, refused; no MT5 EA |
| SESSION_TRADE_V2_v2.0.0_e1ffe9f1e5cc | same | CLOSED by source: REJECTED_OOS / NO_EDGE, refused; no MT5 EA |
| ST_MTF_CONTROL_SHIFT_V1@1.0.0 | same | CLOSED by source: DEV_REJECTED / INSUFFICIENT_EVIDENCE; already recorded as MTFCS-V1-* (CLOSED) |
| ST_SESSION_SWEEP_CONTINUATION_V1@1.0.1 (SSC GEN001) | same | CLOSED by source: VERIFICATION_RECORD_ONLY / NO_EDGE, archived; no contract or EA in the MT5 repo |
| ST_LIQUIDITY_SWEEP_RETEST_V1 (BTC sweep retest v2) | same | CLOSED by source: VERIFICATION_RECORD_ONLY / INSUFFICIENT_EVIDENCE, archived; cited as status on S2 records |
| ST_CRYPTO_MTF_SMC_V1 (synthetic research lane) | same | RESEARCH_LAB_ONLY / INSUFFICIENT_EVIDENCE; synthetic lane, no contract or EA for MT5 |
| DEV_SCREEN_LANES (BTC breakout, BTC H4-H1, BTC spot, FX Asian sweep, FX cycle2 breakout, FX trend pullback SSC, FX LNY) | same | CLOSED by source: ARCHIVED_DEV_SCREENS / UNVERIFIED, refused; no contracts |
| ST_ASIAN_LIQUIDITY_DISPLACEMENT_V1@1.0.0-research | same | CLOSED by source: DEV_REJECTED / INSUFFICIENT_EVIDENCE, refused |
| GEN2_ALD_V1_MULTIYEAR_DEV_R1 | same | CLOSED by source: MULTIYEAR_DEV_INSUFFICIENT_SAMPLE, DEV_REJECTED, refused |
| ST_ASIAN_LIQUIDITY_DISPLACEMENT_V2@2.0.0-research | same | CLOSED by source: V2_DEV_SAMPLE_SUFFICIENT_PRE_OOS_FAILED / NO_EDGE, refused |
| ST_ASIAN_LIQUIDITY_DISPLACEMENT_V2@2.1.0-research | same | BLOCKED_CONTRACT_AMBIGUITY / UNVERIFIED; no frozen contract or EA, so no MT5 record yet |
| lsmc-crypto-v1 | `specs/lsmc-crypto-v1.json` | Bybit research spec (SEMANTICS_UNRESOLVED), not an MT5 candidate; MT5 LSMC is recorded as S3_LSMC_* |
| m3-crypto-sweep-retest-v1 | `specs/m3-crypto-sweep-retest-v1.json` | Bybit/Binance research spec (M3 x BTC INSUFFICIENT_EVIDENCE, M3 x ETH BLOCKED), not MT5; the MT5 analogue is S2 |

## Owner inputs needed

- Which EA build of LSMC is the test object (clone source differs from the package registry).
- DEV / VAL / HOLD dates per candidate (not selected, owner L296), checked against the windows listed in `exposure`.
- Written commission terms for VT (commission OPEN), so a cost model can be labelled MODEL with a version.
- Money per R (owner-handled) and a market-state definition for MT5 runs.
- Real-tick history in the terminal for the chosen windows; Tester model 4.
- A broker symbol for B1 (VT BTCUSD is REJECT) or a new D0 export.
- Authorization of a named DEV mission (D25); `config.json` `data_admission_csv` path.
