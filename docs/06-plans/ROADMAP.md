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

## Stage 1: trade foundation

| Item | State | Evidence |
|---|---|---|
| Guarded order path, `CONFIRM` gate, demo lock, kill switch | done | [ORDER_PATH.md](../02-architecture/ORDER_PATH.md) |
| Journal, reconciliation, flatten plan | done | [JOURNAL_SCHEMA.md](../07-reference/JOURNAL_SCHEMA.md) |
| Lifecycle scenarios | 11 of 12 pass; partial fill needs a counterparty | [LIFECYCLE_EVIDENCE.md](../evidence/LIFECYCLE_EVIDENCE.md) |
| Kill and restart drills | done | [KILL_DRILL.md](../evidence/KILL_DRILL.md) |
| Measured costs (G1.3) | **open**: 20 of 50 fills | [COSTS.md](../evidence/COSTS.md) |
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
| T-P2-first-index-test | Test weakness found by the T-P1 Checker: a +11 first-scan-index off-by-one in `backtest()` is not caught by `tests/test_backtest_trend_fast.py`; add a test that pins the first scanned index | no | planned |
| T-S1-refresh | Permitted refresh of BTCUSDT H4 bars with validation and atomic replace; refuses other symbols and venues ([NEXT_STAGE_PLAN.md](./NEXT_STAGE_PLAN.md)) | owner provides data access | planned |
| T-S2-schedule | UTC schedule for refresh then scan, Rangoon conversion, corrected scheduler example | no | planned |
| T-S3-alert-coverage | Visible BLOCKED alert and daily coverage report | alert sink choice | planned |
| T-B1-S1-reference | B1 historical-reference study under the original assumptions | no | planned |
| T-B1-S2-executable | B1 executable study with fills, misses, fees, slippage and funding, kept separate | measured fees need T-B-fills | planned |
| T-B1-S3-forward | Operate the forward collection under the approved rules | decision sheet | blocked until approval and readiness |
| T-F5a-cost-stress | Apply the stated cost multiplier in V2 (split from T-F5-gates) | Checker review | planned |
| T-F5b-ledger | Complete and reproducible trial history and statistical inputs (split from T-F5-gates) | approval before any row is appended | planned |
| T-T1-tests | Tests: expired-ticket rejection, duplicate `orderLinkId` stopped before the exchange call (gaps G1-G8 in [ORDER_PATH.md](../02-architecture/ORDER_PATH.md)) | no | planned |
| T-F1-dryrun | `DRY_RUN` is false for any value except `1`, `true`, `yes`; make an unparseable value fail closed | owner approval (code change) | planned |
| T-F2-confirm-pass | `confirm --submit` does not check the preflight pass; `ticket --submit` does | owner approval (code change) | planned |
| T-F3-env-example | `.env.example` omits required variables and lists an unused one | no | planned |
| T-F4-card-label | `workflow.confirmation_card` prints `[MAINNET]` on a non-dry-run Demo order | owner approval (code change) | planned |
| T-F5-gates | `v2_net_expectancy` ignores its `cost_multiplier`; `backtest_trend.py` stops the sequence at V4; V6 and V7 have no caller; ledger trial key ignores `sharpe_r`; DSR trial filter counts ETH and SOL cells for BTC | Checker review | planned |
| T-F6-data | `docs/evidence/DATASET.md` is stale; `verify_data.py` checks BTC only and no manifest hashes; SOL funding has 2-hour gaps in Nov-Dec 2022 | no | planned |
| T-F7-docstring | `strategy/trend_following.py` docstring says next-bar-open and 0.31% round trip; code uses signal-bar close and 0.080% | no | planned |

## Next stage

Plan: [NEXT_STAGE_PLAN.md](./NEXT_STAGE_PLAN.md). Owner decisions: [OWNER_DECISION_SHEET.md](./OWNER_DECISION_SHEET.md). Merge assessment: [MERGE_READINESS.md](./MERGE_READINESS.md).

## Open owner decisions

1. Alert sink for tickets: local file or a push channel.
2. Symbols beyond BTC.
3. Pursue funding carry, or B1 only.
4. Thresholds for the pre-registered forward test (T-A1).
