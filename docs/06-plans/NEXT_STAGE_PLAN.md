# Next-stage plan: preliminary B1 Demo study, forward data and execution gaps

Status: **cards issued 2026-12-02.** The owner accepted the Planner's recommendations; the decisions are D14-D20 in
[DECISIONS.md](../01-charter/DECISIONS.md). Ready-to-paste card text is in
[NEXT_STAGE_AGENT_PROMPT.md](../05-operations/NEXT_STAGE_AGENT_PROMPT.md). Demo only; owner confirmation stays
mandatory. This document authorizes no order, no merge and no push.

Objective: develop evidence that at least one supervised trading method earns after realistic costs.
Today no method has that evidence: B1 is `INSUFFICIENT_EVIDENCE`, DEV_SCREENED, not approved for strategy
trading ([EDGE_STATUS.md](../03-methodology/EDGE_STATUS.md), [B1_TREND.md](../04-strategies/B1_TREND.md)).

## 1. Verified status (2026-12-02)

| Item | Verified |
|---|---|
| Branch / HEAD | `restructure`, commit `5fd3525` ("backtest(): O(n) rewrite ..."), working tree clean at the start of this work |
| Relation to `master` | `master` is at `e66bf3f`, an ancestor of `restructure`; `restructure` is 10 commits ahead and 0 behind, so a fast-forward merge is possible; `git merge-tree` reports no conflicts |
| Frozen B1 spec | `specs/b1-btcusdt-h4-v1.json`, pin `d84db3b493d378985924d63b87a76ff0817ea4580f42d9e2796f65779b8d1dae`, `freeze_utc` provisional |
| Trial ledger | `docs/evidence/trials.jsonl`, 121 rows, append-only; this document changes none |
| Checker reports on file | three-methods (FX/gold, crypto V0, decision), T-A1 and T-A2 (4 rounds), Codex-role report `CHECK_TA_CODEX.md`, `CHECK_TP1_BACKTEST_SPEED.md` (PASS) |
| Forward evidence | none yet: no approval recorded, no fresh bars (last bar 2026-12-01 04:00 UTC), no forward signal logged |
| Test results | see section 6 |

Known unresolved findings are listed in section 6 and mapped to cards below.

## 2. Task cards (priority order)

Maker and Checker per [ROLES.md](../01-charter/ROLES.md) (Maker DeepSeek, Checker Codex, unless the owner
reassigns; D10/D12 stand-ins end when DeepSeek takes over). Each Maker works on branch `maker/<card-id>` and reports
with every number traced to a file. A card marked **owner approval** changes behaviour and waits for that approval.

### Priority 1 - T-P2: pin the first scanned index (existing card, now specified)

| Field | Content |
|---|---|
| Goal | Prove the fast `backtest()` first examines prices at exactly the original's first index, and that a one-bar shift is caught |
| Scope | `tests/test_backtest_trend_fast.py` only (the file exists with 5 tests; this card **extends** it); `scripts/backtest_trend.py` is read-only for this card |
| Acceptance | (1) test asserts the first scanned index equals `max(entry_lookback, ema_period) + 10` for the defaults (210) and for two parameter overrides; (2) synthetic bars place a qualifying breakout at index 209, 210 and 211: the reference and fast versions agree on which trades exist, and the 209 breakout is not traded while 210 and 211 are; (3) the Checker's scratch mutations (first index +11, +1, -1) each make at least one test fail; (4) all trading rules unchanged: fast == reference on BTC, ETH, SOL first 2000 bars |
| Depends on | none |
| Checker | Codex: re-run the three mutations on a scratch copy |

### Priority 2 - close execution and measurement gaps

Existing roadmap cards are reused, not duplicated. Order: safety first, then measurement.

| Order | Card | Gap | Scope | Acceptance | Needs owner |
|---|---|---|---|---|---|
| 2.1 | T-F1-dryrun | Invalid `DRY_RUN` must refuse submission. **Measured 2026-12-02:** `off`, `ofl`, `0`, `false`, `no` all yield `dry_run=False`; only an empty string falls back to the default | `src/bybit_ai_exec/environment.py` (or where read), `tests/test_environment.py`, `tests/test_cli.py` | `DRY_RUN` accepts a closed set of true and false values; any other value (typo, `off`, empty-but-set) makes `ticket --submit` and `confirm --submit` refuse with a named reason; default when unset unchanged; mutation test: reverting the check fails a test | code-change approval |
| 2.2 | T-F2-confirm-pass | **Corrected 2026-12-02: the gap is test coverage, not code.** `cli.py:696` already calls `read_pass` inside `_cmd_confirm`, and it is in `master` (added in `bf8c519`). No test drives `_cmd_confirm` end-to-end | `tests/` only | a test asserts `confirm --submit` without a current pass is refused, and that a stale pass is refused; if it passes immediately the card closes as already-satisfied | no (test only) |
| 2.3a | T-T1a-duplicate | No test asserts a duplicate `orderLinkId` is refused before the exchange call | `tests/` | a fake transport records zero POSTs when the same `orderLinkId` is submitted twice | no |
| 2.3b | T-T1b-expiry | No expiry gate exists; `created_utc` is recorded but never compared to now | `ticket.py`, `workflow.py`, `tests/` | a ticket older than the maximum age is refused with a named reason; the age is a parameter with no default | owner sets the maximum age (4.4) |
| 2.4 | T-F4-card-label | Demo confirmation screen must identify the environment. **Verified:** `workflow.py:31` hard-codes `[MAINNET]`; `ticket.py:197` only replaces it in dry-run. **Ordering:** this and T-F1 must land before any change to `assert_demo_environment`, because that guard is the only thing making them harmless today | `src/bybit_ai_exec/workflow.py`, `ticket.py`, tests | the card shows the resolved environment (DEMO, DRY-RUN or other) from `environment.py`, never a hard-coded label; a mainnet resolution still prints a clear MAINNET warning; tests for each environment | code-change approval |
| 2.5 | T-F5a-cost-stress | `v2_net_expectancy` validates but ignores `cost_multiplier` (1.5x stress not applied) | `src/bybit_ai_exec/gates.py`, `scripts/backtest_trend.py`, `tests/test_gates.py` | V2 is fed mean R recomputed with costs multiplied by the stated factor; unit test with a known trade list; report states both 1.0x and 1.5x results; existing verdicts that change are listed, not hidden | Checker review |
| 2.6 | T-F5b-ledger | Trial history and statistical inputs complete and reproducible: ledger key ignores `sharpe_r`; DSR trial filter counts ETH and SOL cells for BTC; 92 of 119 older rows lack `sharpe_r`; V6/V7 have no caller | `src/bybit_ai_exec/ledger.py`, `report.py`, `scripts/backtest_trend.py`, tests | trial count per dataset family is explicit and documented; a re-run with changed results is not silently ignored; missing `sharpe_r` is reported as a count, never defaulted; no existing row edited or deleted (append-only; a correction is a new row that references the old one) | owner approval before any row is appended |
| 2.7 | T-F6-data | Data identities complete: `verify_data.py` checks BTC only and no manifest hashes; `DATASET.md` stale; SOL funding gaps | `scripts/verify_data.py`, `docs/evidence/DATASET.md` (regenerated), tests | every file in `data/` has a manifest with sha256 verified; row counts, first and last bar and gap list match; SOL 2022 funding gap reported, not filled | no |
| 2.8 | T-F3-env-example, T-F7-docstring | `.env.example` omits required variables and lists an unused one; `trend_following.py` docstring wrong | `.env.example` (never `.env`), docstring | example lists exactly the variables the code reads (see [CONFIG_ENV.md](../07-reference/CONFIG_ENV.md)); docstring states signal-bar-close entry and 0.080% | no |

Not carded here, noted for later: G3 (caller-supplied final checks), G6 (journal written after exchange accept), G7 (staged checks are `lambda p: True`).

### Priority 3 - reliable forward data collection

Principle: refresh, then validate, then scan, then record. Any failure produces a visible BLOCKED result, never a
silent skip and never substituted data.

| Card | Goal | Scope | Acceptance | Depends on |
|---|---|---|---|---|
| T-S1-refresh | A permitted refresh of `BTCUSDT` linear 240-minute bars | new `scripts/refresh_bars.py` (reuses `scripts/fetch_bars.py`), tests | writes to a staging file, validates (continuous 4 h spacing from 2020-07-12T04:00Z, no duplicates, no future bar, last bar closed, columns), writes a manifest with sha256, then replaces the live file atomically; on any failure keeps the previous file and exits non-zero with a named reason; refuses any symbol other than the spec's; never reads another venue | owner access (section 4) |
| T-S2-schedule | Closed-bar scan on a UTC schedule | `docs/05-operations/B1_SIGNAL_SCAN.md`, a PowerShell scheduler script under `scripts/` | schedule defined in UTC with the Rangoon conversion; the Windows trigger is created from UTC explicitly so a machine time zone cannot shift it; one task runs refresh then scan, and a refresh failure still logs BLOCKED through the scanner's stale-feed path; the doc's current example (local `-At HH:05`) is corrected | T-S1 |
| T-S3-alert-coverage | Visible blocked result and coverage | `scripts/b1_signal_scan.py --report`, small alert module, tests | a BLOCKED or stale result writes a visible alert (local file and console first; push channel is an owner choice); daily coverage report counts heartbeats (6 expected a day) and lists missing bars; weekly report states rule adherence and costs without proposing changes | T-S2 |

### Priority 4 - B1 as a preliminary Demo study

Status stays `INSUFFICIENT_EVIDENCE`. Completing the study can support further testing; it cannot by itself verify
profitability.

| Card | Goal | Scope | Acceptance | Depends on |
|---|---|---|---|---|
| T-B1-S1-reference | Historical-reference results under the original assumptions | `scripts/b1_executable_study.py` (new), `docs/evidence/B1_PRELIM_STUDY.md` (generated) | reproduces 149 trades and +0.221R for B1-C (signal-bar close, maker both sides, no slippage, no funding) and B1-L per-signal figures; labelled HISTORICAL REFERENCE; kept as its own section and never blended with the next | T-P2 |
| T-B1-S2-executable | Executable results accounting for fills, misses, fees, slippage and funding | same script | separate section: B1-L strict fills and MISSED signals (with touch-only counts), taker fallback shown as its own case, measured fees from `execution_costs.py` when at least 50 fills exist (until then stated as the 20-fill estimate, 1.10x the model), slippage as a stated stress (for example 0, 5 and 10 basis points per side, chosen before running), funding applied from `data/BTCUSDT_funding.csv` for every held interval; every assumption listed in a table; results reported per variant, long and short and by period (including the recent window); no frozen spec, threshold or existing ledger row touched | T-B-fills for measured fees; T-F5a |
| T-B1-S3-forward | Operate the forward collection under the approved rules | operations only | starts only after approval and a reliable-collection acceptance (decision sheet item 2); reports at n = 10 descriptive, n = 20 decision | decision sheet, T-S1 to T-S3 |

Variants stay separate everywhere: B1-C (reference, assumes fills) and B1-L (limit, strict touch rule, D13). A
result from one never substitutes for the other. New study variants are new trials; appending ledger rows needs the
owner's approval first.

### Priority 5 and 6

Priority 5 is the owner decision sheet: [OWNER_DECISION_SHEET.md](./OWNER_DECISION_SHEET.md). Priority 6 is adoption
of the reviewed version: section 7.

## 3. Operating routine

| Cadence | Action | Owner of the action |
|---|---|---|
| Every closed H4 bar | refresh bars, validate, scan, record; a failure is a logged BLOCKED plus an alert | scheduled job |
| Daily | review coverage (6 heartbeats expected), missing or stale data, operating faults | owner, with the report |
| Weekly | review rule adherence, execution and costs; no tuning of the method | owner and PM |
| Approved checkpoints (n = 10, 20, 40, cap) | apply the pre-agreed continue / stop / inconclusive rules | owner decides, per the pre-registration |

Write down the log's latest hash outside the repo (for example weekly) and verify it with `--verify-anchor`.

## 4. Forward data: schedule and the access the owner must provide

H4 bars on Bybit open at 00, 04, 08, 12, 16 and 20 UTC. A bar is complete when the next one opens. Internally everything
uses UTC. The owner's Asia/Rangoon time is UTC+6:30, no daylight saving.

| UTC bar closes | Asia/Rangoon | Suggested run (close + 5 min) UTC | Rangoon |
|---|---|---|---|
| 00:00 | 06:30 | 00:05 | 06:35 |
| 04:00 | 10:30 | 04:05 | 10:35 |
| 08:00 | 14:30 | 08:05 | 14:35 |
| 12:00 | 18:30 | 12:05 | 18:35 |
| 16:00 | 22:30 | 16:05 | 22:35 |
| 20:00 | 02:30 (next day) | 20:05 | 02:35 (next day) |

The scanner already blocks on a stale feed, so a late run is recoverable: the next run scans every closed bar it finds.

**Exact access or data the owner must provide.** The Bybit public market-data host returns HTTP 403 from the current
network (geographic block). This plan does not bypass it and does not substitute another market's data. Provide one of:

1. A machine or network where Bybit's public market-data API is permitted under Bybit's terms, running the refresh job on the schedule above; or
2. A scheduled copy of the CSV from such a machine, in the exact format of `data/BTCUSDT_240m_bars.csv` (columns `bar_open_utc, open, high, low, close, volume, turnover`; BTCUSDT linear perpetual; 240-minute; continuous from 2020-07-12T04:00:00Z to the latest closed bar; UTC) with its manifest.

Either way, the refresh must keep the same instrument (Bybit BTCUSDT linear), because the spec pins that data source.

## 5. Work completed in this role

- This plan, the owner decision sheet and the ROADMAP updates (new card IDs).
- Verified branch, tree, tests and documentation check (section 6) and the merge assessment (section 7).
- No code, spec, threshold, ledger row or ticket was changed by this work.

## 6. Test results and unresolved findings

Test results are recorded in [MERGE_READINESS.md](./MERGE_READINESS.md) with the exact commands and counts.

Unresolved findings carried forward:

| Finding | Card |
|---|---|
| First-scan-index off-by-one not caught by tests | T-P2 |
| `DRY_RUN` typo fails open | T-F1-dryrun |
| `confirm --submit` preflight gate is **untested** (the check itself exists at `cli.py:696`) | T-F2-confirm-pass |
| No ticket expiry; duplicate `orderLinkId` not tested before the exchange call | T-T1-tests |
| Demo card labelled `[MAINNET]` | T-F4-card-label |
| V2 cost stress not applied; V6/V7 uncalled | T-F5a-cost-stress |
| Ledger key and DSR filter; 92 older rows without `sharpe_r` | T-F5b-ledger |
| `verify_data.py` BTC-only, no manifest hashes; stale `DATASET.md` | T-F6-data |
| Bybit public data blocked from this network; no fresh bars | owner access (section 4) |
| ~~B1 thresholds unapproved; D14 proposed~~ | **Decided 2026-12-02: D14-D20.** See [OWNER_DECISION_SHEET.md](./OWNER_DECISION_SHEET.md) |
| Fee measurement at 16 of 50 fills (2 maker, 14 taker) | T-B-fills (needs owner `CONFIRM`) |
| Tail truncation of the signal log undetectable without an external anchor | operating routine (section 3) |

## 6a. Planner review of this plan (2026-12-02)

The plan was checked against the repository before any card was issued. Five claims were wrong or
incomplete; the cards above are corrected. Nothing here changes a verdict or a threshold.

| Claim in the first draft | What the repository shows | Correction |
|---|---|---|
| T-F2: "`confirm --submit` does not check the preflight pass" | `cli.py:696` calls `read_pass` inside `_cmd_confirm`; present in `master` since `bf8c519` | The gap is **test coverage**, not code. Card is now test-only and closes as already-satisfied if the test passes |
| T-P2: "add a test" (implying none exists) | `tests/test_backtest_trend_fast.py` exists with 5 tests; `backtest_trend.py:57` already has `WARMUP_BARS = EMA_PERIOD + 10` | Card now says **extend** the file. The gap is real: a +11 mutation still passes all 5 tests (measured) |
| T-F1: "anything but `1/true/yes` is false" | Measured: `off`, `ofl`, `0`, `false`, `no` all yield `dry_run=False`; only `""` falls back | Claim was right; the measured list is now in the card |
| T-T1: one card for expiry and duplicates | Expiry needs an owner number; duplicates do not | Split into T-T1a (no owner) and T-T1b (owner sets the age) |
| T-F4: label only | `workflow.py:31` hard-codes `[MAINNET]`; `ticket.py:197` only replaces it in dry-run | Claim was right; added the ordering constraint that T-F1 and T-F4 must land before any change to `assert_demo_environment` |

Two further corrections to the numbers in this plan:

- The ledger has **121 rows, 94 of them without `sharpe_r`** (the draft said 92 of 119).
- Fee measurement is at **16 fills** (2 maker, 14 taker), not 20.

## 7. Adoption of the reviewed version

See [MERGE_READINESS.md](./MERGE_READINESS.md). Nothing is merged or pushed by this plan.
