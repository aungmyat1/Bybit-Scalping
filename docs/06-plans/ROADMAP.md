# Roadmap

Status: official, 2026-12-02. One status table for the whole project. It replaces
the phase tables in the archived
[IMPLEMENTATION_PLAN.md](../archive/IMPLEMENTATION_PLAN.md) and
[TWO_STAGE_STATUS.md](../archive/TWO_STAGE_STATUS.md). Generated phase state
(file presence, journal counts) is in [STATUS.md](../STATUS.md).

> **Demo-ready plumbing. Live is NOT authorized. No strategy is approved.**

Work is split into task cards with the roles in [ROLES.md](../01-charter/ROLES.md).
Planning detail: [PROFIT_FIRST_PLAN.md](./PROFIT_FIRST_PLAN.md) and the audit
amendments in [PROFIT_PATH_PLAN.md](./PROFIT_PATH_PLAN.md).

## Roadmap flow

The diagram shows the stage progression and the owner-endorsed execution order
(the `ORDER` card). Dashed edges are work that runs alongside or stays closed
until the owner decides. No strategy is approved at any node.

```mermaid
flowchart TD
    S1["Stage 1: trade foundation<br/>guarded order path, CONFIRM gate, journal,<br/>kill and restart drills"]
    S1 --> G1{"Execution controls complete?<br/>T-T1a duplicate, T-T1b expiry"}
    G1 -->|no| S1
    G1 -->|yes| V76["T-V7 fill reconstruction<br/>then T-V6 signed funding"]
    V76 --> S2["T-B1-S2 realistic profit reporting<br/>fills, misses, fees, slippage, funding"]
    S2 --> V35["T-V3 regime definition and<br/>T-V5 block bootstrap fixed in writing"]
    V35 --> S3["Stage 2: return sources<br/>B1 trend BTC / ETH / SOL"]
    S3 --> G{"V0-V3 gates"}
    G -->|fail| RET["Cell not enabled:<br/>retire, resolve gaps<br/>or collect more evidence"]
    G -->|pass| FWD["T-B1-S3 forward Demo<br/>under the approved rules"]
    FWD --> OWN["Owner decision:<br/>continue, retire or extend"]
    SIDE["T-S1 to T-S3 forward data collection<br/>runs alongside"] -.-> S3
    T3["T3-0 to T3-8 method x instrument track<br/>M1/M2/M3, count gate, decision memo"] -.-> S3
    X1["T-X1 MT5 adapter pilot<br/>unstarted until owner chooses"] -.-> OWN
    COST["T-B-fills: 30 more Demo fills<br/>then replace cost defaults"] -.-> S2
    RET -.-> S3
```

## Stage 1: trade foundation

| Item | State | Evidence |
|---|---|---|
| Guarded order path, `CONFIRM` gate, demo lock, kill switch | done | [ORDER_PATH.md](../02-architecture/ORDER_PATH.md) |
| Journal, reconciliation, flatten plan | done | [JOURNAL_SCHEMA.md](../07-reference/JOURNAL_SCHEMA.md) |
| Lifecycle scenarios | 11 of 12 pass; partial fill needs a counterparty | [LIFECYCLE_EVIDENCE.md](../evidence/LIFECYCLE_EVIDENCE.md) |
| Kill and restart drills | done | [KILL_DRILL.md](../evidence/KILL_DRILL.md) |
| Measured costs (G1.3) | **open**: 16 of 50 fills (2 maker, 14 taker) | [COSTS.md](../evidence/COSTS.md) |
| Scheduler for per-bar scans | **open** | - |
| R1: 10 consecutive fault-free sessions | **open** (replay harness only) | [READINESS.md](../05-operations/READINESS.md) |

## Stage 2: return sources

| Card | Gates | State |
|---|---|---|
| B1 trend, BTC | V0 pass, V1 pass, V2 **fail** (corrected DSR 94.6% over 29 trials, floor 95%), V3 pass | frozen base cell; forward Demo not started |
| B1 trend, ETH and SOL | V2 fail (ETH 82.2%, SOL 94.8%) | positive, not enabled |
| Funding carry | not run | candidate |
| B2 H1 breakout | not run | candidate |
| Scalping family | closed | [CLOSED_SCALPING.md](../04-strategies/CLOSED_SCALPING.md) |

## Task cards

IDs follow the tracks in [PROFIT_FIRST_PLAN.md](./PROFIT_FIRST_PLAN.md). Maker and
Checker are assigned per card from the registry in [ROLES.md](../01-charter/ROLES.md).

| ID | Goal | Needs owner | State |
|---|---|---|---|
| T-R-restructure | Restructure the repo and write reference docs | review | in progress |
| T-A1-freeze-b1 | Frozen B1 spec (+ sha256) with pre-registered evidence rules and separate order-semantics variants | approval of thresholds | built; Checker rounds done; owner approval of thresholds pending |
| T-A2-signal-log | Per-bar scan logging every eligible signal to an append-only hash-chained log | no | built; Checker rounds done; owner approval of thresholds pending |
| T-B-fills | 30 more Demo fills, then replace cost defaults | `CONFIRM` on each | planned |
| T-C1-carry | Funding carry backtest from `data/*_funding.csv`, recorded as one trial | no | planned |
| T-D1-replicate | Independent B1 re-implementation matching the baseline trade list | no | planned |
| T-D2-split | Long/short and regime split of B1 results | no | planned |
| T-D3-cadence | `scripts/cadence_report.py`, daily summary from the journal only | no | planned |
| T3-0 | Scope document and role override | no | done |
| T3-E | Harvest ag-edgelab evidence for FX and gold cells (read-only), map to the method x instrument matrix | no | done (Checker PASS after one rework) |
| T3-1 | Frozen specs and pre-registration for M1, M2, M3 and LSMC | no | done for M1, M2, M3; LSMC SEMANTICS_UNRESOLVED |
| T3-2 | Data: Bybit M5 for BTCUSDT and ETHUSDT (FX and gold come from ag-edgelab evidence) | no | done for BTC (Binance spot proxy); ETH BLOCKED, no admitted source |
| T3-3 | V0 cost screen per method x instrument | no | done for BTC (Checker PASS): M1 fails, M3 passes on 21 events |
| T3-4 | Event detectors for cells that pass V0 | no | detectors exist for M1 and M3; no cell needs economics yet |
| T3-5 | Count gate | no | M3 BTC: 21 events over 2.25 years, below the V1 floor; undetermined |
| T3-6 | DEV economics, null test, gates V0-V3 | no | not started: no cell passed the count gate |
| T3-7 | Decision memo per cell | no | done (Checker PASS) |
| T3-8 | Forward Demo plan for surviving Bybit cells | owner approval of thresholds | planned |
| T-P1-backtest-speed | `scripts/backtest_trend.py::backtest()` is O(n^2) (about 6700 s on the checker's machine) so the scanner equivalence test takes hours: precompute EMA and Donchian series as in `b1_walkforward.py`, keep every trade identical on BTC, ETH and SOL | no | done (Checker PASS; full BTC run about 0.25 s, 149/139/127 trades identical) |
| T-P2-first-index-test | **Verified 2026-12-02:** `tests/test_backtest_trend_fast.py` exists (5 tests) and `backtest_trend.py:57` already has `WARMUP_BARS = EMA_PERIOD + 10`, but a +11 mutation still passes all 5 tests. Extend that file: pin the first scanned index at 210 for defaults and two overrides, and place a qualifying breakout at index 209/210/211 so the 209 case is not traded. Acceptance: the +11, +1 and -1 mutations each fail at least one test. Scope is `tests/test_backtest_trend_fast.py` only; `scripts/backtest_trend.py` is read-only | no | done: Checker PASS round 2, commit d231651 (D21) |
| T-S1-refresh | Permitted refresh of BTCUSDT H4 bars with validation and atomic replace; refuses other symbols and venues ([NEXT_STAGE_PLAN.md](./NEXT_STAGE_PLAN.md)) | owner provides data access | planned |
| T-S2-schedule | UTC schedule for refresh then scan, Rangoon conversion, corrected scheduler example | no | planned |
| T-S3-alert-coverage | Visible BLOCKED alert and daily coverage report | alert sink choice | planned |
| T-B1-S1-reference | B1 historical-reference study under the original assumptions | no | planned |
| T-B1-S2-executable | B1 executable study with fills, misses, fees, slippage and funding, kept separate | measured fees need T-B-fills | planned |
| T-B1-S3-forward | Operate the forward collection under the approved rules | decision sheet | blocked until approval and readiness |
| T-F5a-cost-stress | Apply the stated cost multiplier in V2 (split from T-F5-gates) | Checker review | planned |
| T-F5b-ledger | Complete and reproducible trial history and statistical inputs (split from T-F5-gates) | approval before any row is appended | D41 preparation technically checked; exact 270-row BTC selector proposal approved and appended once under D42; [receipt](../evidence/D41_APPROVED_APPEND.md) |
| T-I7 / T-I8 (D41 Card B) | Evaluation inventory/accounting and stressed V2 caller inputs | technical acceptance separate from ledger approval | technical PASS recorded 2026-12-06, with preserved criterion evidence: [verdict](../evidence/CHECK_D41_CARD_B.md); historical recovery accepted as a documented exception (D42); FD-1b authorized, implementation not started; [handoff](cards/FD1B_MAKER_HANDOFF.md) |
| ORDER | Execution and evidence order (owner-endorsed review): finish execution controls (T-T1a, T-T1b) -> T-V7 then T-V6 -> realistic profit reporting (T-B1-S2) -> T-V3 and T-V5 before any new evidence is evaluated. Forward data collection (T-S1 to T-S3) runs alongside. T-X1 stays unstarted until the owner chooses the MT5 pilot. B1 status unchanged: INSUFFICIENT_EVIDENCE, not approved for strategy trading. | - | - |
| T-V1-exposure-ledger | Wire `edgelab/holdout.py` into every evaluating script so a window already scored is refused (EdgeLab UNSEEN_FROM_LEDGER); register the B1 forward window as UNSEEN now, opened only at the D16 start | no | partly done: D39-IMPL (D40) sets the verification-side embargo (minimum 337 H4 bars) and the OD-3 seal; wiring into every evaluating script remains |
| T-V2-parity | Independent second implementation of B1 must match per trade within 0.02R (EdgeLab INDEPENDENT_PARITY); supersedes T-D1-replicate | no | planned |
| T-V3-regime | Measure bull and bear legs instead of the hard-coded `has_bull_leg=True` in `backtest_trend.py` (EdgeLab REGIME_COHERENCE). Define market conditions only from information available before each decision, and freeze those definitions before any new evidence is evaluated; do not copy EdgeLab's current one, which labels any up candle TREND and the rest RANGE | Checker review | planned |
| T-V4-verdicts | Incomplete evidence returns INSUFFICIENT_EVIDENCE, never NO_EDGE, across the gate sequence; friction stress must stay positive at every multiplier in a pre-set grid (EdgeLab FRICTION_STRESS; extends T-F5a) | Checker review | planned |
| T-V5-block-bootstrap | The bootstrap resamples trades independently; independent resampling may overstate confidence when trades cluster in time. Fix the block (time-grouping) method and block length in writing before comparing results, report both methods, never select whichever passes, and count any extra search in the trial ledger | Checker review | planned |
| T-V6-signed-funding | Define the sign convention in writing (positive funding = expense paid by the position; negative = income received). Carry signed cash flows, never clip credits to zero; test both directions; cost stress multiplies expenses only and never increases funding income; applies to the B1 executable study (T-B1-S2) and fill measurement | no | planned |
| T-V7-fill-reconstruction | Keep three record types distinct: individual fills, completed strategy trades (reconstructed from fills; several partial fills or exits are one trade) and fee observations. Reconcile partial exits, funding and fees to the exchange's own records before any cost claim | no | planned |
| T-X1-mt5-adapter | MT5 evidence adapter and reconciliation pilot (one exact strategy, deterministic exports, partial-exit accounting, exact reconciliation to the Tester report, then Python parity). Separate track; not part of the Bybit work; MT5 broker contracts and Bybit perpetuals stay separate claims; a moved test window is not fresh | owner decision to open the MT5 track | tooling done (D25, Checker PASS round 2): mt5/backtest/; no runs; B1 unit BLOCKED (no EA); owner inputs needed: D0 csv path, money per R, server offset, market-state definition, one real Tester report |
| T-T1a-duplicate | **Verified 2026-12-02:** no test asserts a duplicate `orderLinkId` is refused before the exchange call. Add one: a fake transport records zero POSTs when the same `orderLinkId` is submitted twice. No production change expected | no | done: Checker PASS (D1-D7); gap was real, fixed in submit.py |
| T-T1c-journal-required | submit() should refuse `journal=None` before any exchange call so the duplicate check fails closed (only tests pass None today) | no | authorized (D41), [D41_CARDS.md](cards/D41_CARDS.md) Card A |
| T-T1d-concurrent | Two simultaneous submissions of one plan can both pass the journal lookup; needs an atomic reservation before the POST | owner review (order path) | review prepared (D41), [T-T1D_E_REVIEW.md](cards/T-T1D_E_REVIEW.md) |
| T-T1e-crash-window | An order accepted by the exchange but not yet journalled (G6) is invisible to the lookup; needs reconcile-on-start or pre-POST reservation | owner review (order path) | review prepared (D41), [T-T1D_E_REVIEW.md](cards/T-T1D_E_REVIEW.md) |
| T-I1-b1-adapter | B1 `scan` returns `(setup, reason)` but `runner.py:257` reads `result.decision` outside its `try`, so B1 through the generic runner would crash. Add an explicit adapter and a contract test for every registered strategy. See [INTEGRATION_BATCHES.md](cards/INTEGRATION_BATCHES.md) | no | done: Codex PASS round 4 (D38), [CHECK_T-I1.md](../evidence/CHECK_T-I1.md) |
| T-I9-dataset-identity | Pin the dataset hash for every quoted result (via M-DATA-01A) | no | done: Codex PASS (D37), [CHECK_M-DATA-01.md](../evidence/CHECK_M-DATA-01.md) |
| D39-IMPL | OD-3 seal of bars from 2026-12-07 00:00 UTC, D40 verification embargo, trades floor 30, descriptive PF/WFE/MC metrics (not gates) | owner go (D39) | done: Codex PASS round 6, merged e585c2f, [CHECK_D39_IMPL.md](../evidence/CHECK_D39_IMPL.md) |
| T-T1b-expiry | **Verified 2026-12-02:** no expiry gate exists; `created_utc` is recorded but never compared to now. Add a maximum ticket age and refuse a stale ticket. The number is the owner's (decision sheet 4.4); the code takes it as a parameter with no default | owner sets the maximum age | done: Checker PASS round 2 (D17); requires TICKET_MAX_AGE_SECONDS in .env; entry-price staleness not checked |
| T-F1-dryrun | **Verified 2026-12-02:** `limits.py:242` parses `DRY_RUN` as `in ("1","true","yes")`, so `off`, `ofl`, `0`, `false`, `no` all yield `dry_run=False` (measured). Only an empty string falls back to the default. Make an unparseable value fail closed: accept a closed set of true and false values, refuse anything else with a named reason. Acceptance: a test enumerates the accepted values and asserts every other value raises; reverting the check fails that test | owner approval (code change) | done: Checker PASS round 2 (D21) |
| T-F2-confirm-pass | **Corrected 2026-12-02:** the claim was stale. `cli.py:696` already calls `read_pass(limits=full_limits, uid=live_uid)` inside `_cmd_confirm`, and it is in `master` (added in `bf8c519`). The real gap is that **no test drives `_cmd_confirm` end-to-end**; all 18 confirm tests exercise `ticket.confirm` or `submit`. Card is now: add a test that `confirm --submit` without a current preflight pass is refused, and that a stale pass is refused. No production code change expected; if the test passes immediately, the card closes as already-satisfied | no (test only) | done: Checker PASS (D22); observations O1-O2 in CHECK_TF2_PREFLIGHT.md |
| T-F3-env-example | `.env.example` omits required variables and lists an unused one | no | planned |
| T-F4-card-label | **Verified 2026-12-02:** `workflow.py:31` hard-codes `[MAINNET]`; `ticket.py:197` only replaces it in dry-run, so a real Demo order shows `[MAINNET]`. Show the resolved environment from `environment.py` instead. **Ordering constraint:** this and T-F1 are both in the confirmation path and are only harmless today because `assert_demo_environment` refuses non-demo endpoints. Both must land before any change to that guard | owner approval (code change) | done: Checker PASS round 2 (D21) |
| T-F5-gates | `v2_net_expectancy` ignores its `cost_multiplier`; `backtest_trend.py` stops the sequence at V4; V6 and V7 have no caller; ledger trial key ignores `sharpe_r`; DSR trial filter counts ETH and SOL cells for BTC | Checker review | planned |
| T-F6-data | `docs/evidence/DATASET.md` is stale; `verify_data.py` checks BTC only and no manifest hashes; SOL funding has 2-hour gaps in Nov-Dec 2022 | no | planned |
| T-F7-docstring | `strategy/trend_following.py` docstring says next-bar-open and 0.31% round trip; code uses signal-bar close and 0.080% | no | planned |

## Next stage

Plan: [NEXT_STAGE_PLAN.md](./NEXT_STAGE_PLAN.md). Owner decisions: [OWNER_DECISION_SHEET.md](./OWNER_DECISION_SHEET.md). Merge assessment: [MERGE_READINESS.md](./MERGE_READINESS.md).

Validation efficiency audit and cards T-E1..T-E8 (proposal, not approved): [VALIDATION_EFFICIENCY.md](./VALIDATION_EFFICIENCY.md).

Assigned to DeepSeek (D26): [cards/T-E1-E4_DEEPSEEK.md](./cards/T-E1-E4_DEEPSEEK.md).

## Open owner decisions

1. ~~Alert sink~~: decided D41: local file and console.
2. Symbols beyond BTC: deferred (D41).
3. Funding carry: deferred (D41); B1 only for now.
4. Thresholds for the pre-registered forward test (T-A1).
