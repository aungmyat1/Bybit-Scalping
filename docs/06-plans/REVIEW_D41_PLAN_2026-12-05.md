# Independent review and implementation plan (2026-12-05)

Status: **proposed.** This is a read-only review plus a work plan. It is **not**
a D41 Card A or Card B Checker verdict, **not** an authorization, and **not** an
approval of any strategy. Every work package below either cites existing owner
authority (D41) or is marked *proposed* and needs a decision before a Maker
starts. No row is appended to the trial ledger, no threshold changes, and no
frozen spec is edited by this document.

Reviewer: independent, read-only. No network, no arming, no confirmation, no
order placement, no `.env` read. Scratch outside the repository, deleted.

Scope reviewed: [AGENTS.md](../../AGENTS.md),
[TOKEN_POLICY.md](../05-operations/TOKEN_POLICY.md),
[OBJECTIVE.md](../01-charter/OBJECTIVE.md),
[ROLES.md](../01-charter/ROLES.md), D14-D41 in
[DECISIONS.md](../01-charter/DECISIONS.md),
[D41_CARDS.md](cards/D41_CARDS.md), [ROADMAP.md](./ROADMAP.md),
[STATUS.md](../STATUS.md),
[INTEGRATION_BATCHES.md](cards/INTEGRATION_BATCHES.md),
[T-T1D_E_REVIEW.md](cards/T-T1D_E_REVIEW.md), plus the source, tests and
evidence those documents name.

---

## 1. Overall status

Stage 1 plumbing is largely built and partly independently checked. **Nothing in
the official definition of done is met.** No card has passed V0-V5, no
forward Demo test exists, R1/R2/R3 are unmet, and there is no owner decision
memo.

The current batch (D41 Card A, T-T1c) is **implemented in the working tree and
unverified**. Card B has not started; Card C is prepared only.

Two findings matter more than housekeeping because they touch the objective
itself:

1. **The cost basis does not qualify, and the gate that fails is fed the wrong
   numbers.** B1 fails V2 on the deflation test, but V2 also receives the
   *unstressed* mean and bootstrap bound (`scripts/backtest_trend.py:411`), so the
   1.5x cost stress the gate claims to apply is never applied. Separately, measured
   costs stand at 28 demo orders against a 50-order floor
   (`src/bybit_ai_exec/execution_costs.py:52`), and funding is not in the B1
   result at all. The one failing gate is therefore failing on inputs the project
   itself documents as wrong-direction.
2. **The verdict vocabulary cannot express "inconclusive".**
   `gates.Verdict` (`src/bybit_ai_exec/gates.py:41-46`) offers only `pass`,
   `fail`, `undetermined`, while the objective and the roadmap require
   `INSUFFICIENT_EVIDENCE` as a distinct outcome. With samples this thin, that
   distinction decides the answer.

Passing tests prove the plumbing, not profit. No percentage of completion is
estimated here.

---

## 2. Requirement-to-evidence table

Official done-state: [OBJECTIVE.md section 7](../01-charter/OBJECTIVE.md).

| # | Requirement | State | Evidence, and why file presence is not completion |
|---|---|---|---|
| 1 | A card passed V0-V5 net of measured cost | **Missing** | B1 BTC V2 FAIL at 94.6% against a 95% floor (`docs/06-plans/ROADMAP.md`); V2 fed unstressed inputs (`scripts/backtest_trend.py:411`); cost measured on 28 orders vs a 50 floor (`docs/evidence/COSTS.md`); funding omitted (`src/bybit_ai_exec/gates.py:151-166` docstring and detail string) |
| 2 | Pre-registered forward Demo test on fixed thresholds | **Missing, blocked** | Thresholds approved (D15). Start conditions (D16) unmet: no live sessions, no external signal-log anchor, no 3-day/18-bar dry run. D41 item 7 keeps refresh and forward separately gated |
| 3 | R1, R2, R3 on record for that card | **Missing** | R1: `docs/evidence/READINESS.generated.md` is a simulated-clock replay, which the readiness document itself says is not R1. R2: `docs/evidence/CONFORMANCE.md` reports **0 tickets checked** against a required 20. R3: the journal holds **one open trade row** with no exit, MAE, MFE or fees |
| 4 | Owner decision memo (continue/retire/extend) | **Missing** | No such document exists under `docs/` |
| 5 | Guarded order path, `CONFIRM`, demo lock, kill switch | **Implemented, independently checked** | `docs/evidence/CHECK_TT1A_DUPLICATE.md` PASS (D1-D7); T-T1b PASS round 2 (D17); T-F1 and T-F4 PASS (D21) |
| 6 | Duplicate guard fails closed without a journal | **In progress, unverified** | Working-tree change at `src/bybit_ai_exec/submit.py:157-180` raises `MissingJournalError`; no Checker report exists |
| 7 | Concurrent duplicate and crash-window recovery (T-T1d, T-T1e) | **Review only** | `docs/06-plans/cards/T-T1D_E_REVIEW.md` proposes reserve-before-POST. No code, no owner decision on R-1 to R-5. The live gap is structural: the lookup runs at `src/bybit_ai_exec/submit.py:264` and the journal row is written only after the POST (`src/bybit_ai_exec/workflow.py:146-153`) |
| 8 | Every evaluation counted or labelled non-trial (T-I7) | **Missing** | `_choose_cell` at `src/bybit_ai_exec/b1_walkforward.py:552` writes no ledger row; `scripts/b1_walkforward.py` has no `--ledger`; `--no-ledger` survives in `scripts/backtest_trend.py:305`, `scripts/scalping_feasibility.py:328`, `scripts/three_methods_v0.py:526`. Independently found beyond the audit list: `scripts/walk_forward.py`, `scripts/calibrate_ema_pullback.py`, `scripts/rework3_grid_evidence.py`, `scripts/b1_edgelab_report.py`, `scripts/b1_mt5_parity.py`, `scripts/reality_check.py` all evaluate with no ledger path. Card B artifacts (`docs/evidence/ACCOUNTING_INVENTORY.md`, `docs/evidence/T-F5B_PROPOSED_ROWS.jsonl`, `docs/evidence/T-F5B_PROPOSAL.md`) do not exist |
| 9 | V2 judged at 1.5x round-trip cost (T-I8) | **Missing** | The caller passes raw mean and bootstrap bound; `v2_net_expectancy` validates `cost_multiplier` and then only prints it in the detail string (`src/bybit_ai_exec/gates.py:184-190`) |
| 10 | Fill reconstruction (T-V7), signed funding (T-V6) | **Missing** | `reconstruct_trades` exists only in the MT5 port (`src/bybit_ai_exec/mt5_backtest.py:718`); no Bybit fill-to-trade reconstruction. `funding_usd` is a journal column (`src/bybit_ai_exec/journal.py:26`) with no writer; `net_ev_r` defaults `funding_r` to zero (`src/bybit_ai_exec/costs.py:115`) |
| 11 | Protected data and the OD-3 seal (D39, D40) | **Implemented, evidence absent** | `src/bybit_ai_exec/seal.py:43-47` holds the cut-off and sealed series; `refuse_sealed` is called by `scripts/backtest_trend.py`, `scripts/funnel_stages.py`, `scripts/calibrate_opening_range.py` and, through the shared loader, `scripts/stop_distribution.py`. `docs/evidence/SEAL_LEDGER.jsonl` does not exist, and `.gitignore` excludes `*.jsonl` except the trial ledger, so seal evidence is not committed |
| 12 | Independent parity (T-V2) | **Missing** | No second B1 implementation. C-1 criterion 9 was the grid-parity proxy and is now accepted (D36) |
| 13 | Regime measurement (T-V3) | **Missing** | `has_bull_leg=True, has_bear_leg=True` is hard-coded at `scripts/backtest_trend.py:410`; the report text admits the flags are asserted by the caller at line 445 |
| 14 | Incomplete evidence returns INSUFFICIENT_EVIDENCE (T-V4) | **Missing** | The closed vocabulary has no such value; V6 and V7 have no caller (`docs/03-methodology/GATES.md`, gate-to-script table) |
| 15 | Block bootstrap (T-V5) | **Missing** | The V2 lower bound resamples trades independently (`bootstrap_lower` in `scripts/backtest_trend.py`); block grouping exists only for PBO in `src/bybit_ai_exec/b1_walkforward.py:503` |
| 16 | Trial accounting reproducible from the repository (T-F5b) | **Partial, at risk** | 121 rows; `trial_count(rule="trend_following")` reproduces at 29 both with and without the provenance file, but 49 identities are **unproven** without it, and `git check-ignore` shows `docs/evidence/trial_provenance.jsonl` is **untracked** (`.gitignore` line 35, `*.jsonl`, with only `trials.jsonl` excepted) |
| 17 | Refresh, schedule, alert coverage | **Code partial, unqualified** | `src/bybit_ai_exec/schedule.py`, `scripts/refresh_bars.py` and `scripts/register_b1_schedule.ps1` exist. No operational evidence. D41 chose "local file and console", but `src/bybit_ai_exec/alert.py` has **only** `ConsoleSink` and `TelegramSink`, so the decided sink is not implemented. No T-I4 coverage evidence |

---

## 3. Current uncommitted changes (T-T1c)

Scope from `git diff --stat`: 4 files, +78 / -26.

| File | Apparent scope |
|---|---|
| `src/bybit_ai_exec/submit.py` | Adds `MissingJournalError`; `check_not_already_submitted` raises when the journal is absent; comment updates at the Gate 3 call site |
| `tests/test_submit.py` | Replaces `journal=None` with `Journal(tmp_path / ...)` in 9 existing tests; adds `test_check_not_already_submitted_refuses_a_missing_journal` and `test_submit_without_journal_makes_no_exchange_call` (a `RecordingClient` that records reads and POSTs, asserting `calls == []`) |
| `tests/test_orderpath.py`, `tests/test_ticket_expiry.py` | Same substitution, one test each |

Remaining verification, and a finding:

- The guard is placed **after** the `dry_run` early return (Gate 2 at
  `src/bybit_ai_exec/submit.py:246-252`, guard at line 264). The literal call in
  criterion A-1, `submit(journal=None)` with defaults, therefore **returns**
  `"DRY_RUN: confirmed but not submitted"` instead of raising. Reproduced by
  running the public function with the project venv. A-1 as written is not
  satisfied by the current tree.
- A-5 mutation sensitivity was probed in-process: with the pre-change guard
  restored, a journal-less submit on the non-dry path reached
  `client.verify_margin_mode` (recorded in the fake client's call list) before
  refusing later, so the new "zero calls" test does discriminate.
- No Maker report and no Checker report exist, so A-2, A-4 and A-6 are not
  independently confirmed. Inspection alone is not approval.

---

## 4. Stale or contradictory status claims

| Location | Claim | Current fact |
|---|---|---|
| `docs/STATUS.md:5-7` | Generated 2026-12-04, `HEAD 62fbfb6 (dirty)`, 1689 tests | Actual HEAD is `e8882a3`; the suite collects and passes **1761** tests. Regeneration was not run after six commits |
| `docs/STATUS.md:47` | `P8 Strategy viability verdict | DONE` | Not supportable while V0-V5 fail and R1-R3 are unmet |
| `docs/04-strategies/B1_TREND.md:5` | "C-1 FAIL on grid parity, awaiting the Checker recheck" | D36 accepts the round-3 PASS on criterion 9; the card is one decision cycle stale |
| `docs/04-strategies/B1_TREND.md:122` | Links `docs/WALK_FORWARD_B1_*.md` | Files live in `docs/evidence/walk-forward/`. The path sits inside a code span, so the link checker cannot see it |
| `docs/06-plans/ROADMAP.md:50` | "Scheduler for per-bar scans | **open** | -" | Code exists; `docs/06-plans/cards/INTEGRATION_BATCHES.md:21` records it. The row conflates "not built" with "not qualified" and carries no evidence link |
| `docs/06-plans/cards/INTEGRATION_BATCHES.md:30,41,42` | T-T1c, T-I7, T-I8 "needs owner go" | D41 authorized all three |
| `docs/01-charter/OBJECTIVE.md:165`, `ROADMAP.md:49`, `MERGE_READINESS.md:41`, `NEXT_STAGE_PLAN.md:150` | "16 of 50 fills (2 maker, 14 taker)" | `docs/evidence/COSTS.md` now reports 28 orders, 26 taker, including 12 XAUUSDT. "16" is the BTCUSDT-only subset quoted as the whole |
| `docs/06-plans/MERGE_READINESS.md:30-40` | T-F1, T-F2, T-F4, T-P2 and the duplicate test listed as open | All are done (D21, D22, T-T1a PASS) |
| `docs/evidence/AUDIT_M-EDGE-SOP-OPT-01.md:23-25` | C-1 "still FAIL", C-2/C-3 BLOCKED | The C-1 line is superseded by D36. The trial-accounting, V2-caller and hard-coded-regime findings remain valid |

---

## 5. Implementation plan

Ordering follows the owner-endorsed `ORDER` row: execution controls, then
records and cost stress, then regime and bootstrap definitions, then independent
parity, then operational evidence. Batches that the owner has already authorized
are marked **AUTHORIZED**; everything else is **PROPOSED** and needs the decision
in section 6.

Run budget follows `TOKEN_POLICY.md` rule 9. One Maker run plus one Checker round
per batch is the default; the two rounds shown for WP-0 are the exception
because A-1 semantics changed.

### WP-0: close Card A (T-T1c-journal-required) — AUTHORIZED (D41 item 1)

**Problem.** A-1 says `submit(journal=None)` raises before any client call. The
guard sits after the DRY_RUN return, so the literal call returns a DRY_RUN result
on the default path.

**Files.** `src/bybit_ai_exec/submit.py`, `tests/test_submit.py`, and the
existing `journal=None` fixtures in `tests/test_orderpath.py` and
`tests/test_ticket_expiry.py`. Nothing else: no arming, confirmation, demo guard
or CLI change (A-6).

**Work.** Choose one and record which in the card:

- **Option 1 (code).** Move the missing-journal refusal above Gate 2, so it
  precedes the DRY_RUN return. Keep the duplicate lookup where it is, because a
  duplicate check on a dry run has no exchange to protect. Add a test asserting
  `submit(journal=None)` with defaults raises.
- **Option 2 (criterion).** Narrow A-1 to "before any client call on a path that
  can reach the exchange", and add the explicit test for the default-argument
  case as a documented DRY_RUN outcome.

Recommendation: **Option 1.** A refusal that depends on a caller remembering to
pass `dry_run=False` is the same fail-open shape the card exists to remove.

**Acceptance (maps to A-1 to A-6).**

- A-1: `submit(journal=None)` raises a named refusal; test present.
- A-2: recording fake transport records zero calls; test present
  (`test_submit_without_journal_makes_no_exchange_call`).
- A-3: `check_not_already_submitted(plan, None)` raises; test present.
- A-4: no test deleted; every former `journal=None` now passes a temporary
  `Journal`; suite green.
- A-5: state the mutation method. The in-process probe already run shows the
  discriminating path reaches `verify_margin_mode` when the guard is reverted and
  makes no call when the guard is present; re-state it as a Codex-runnable
  command.
- A-6: scope confirmed by `git diff --stat` showing those four files only.

**Verification.** Maker: full suite plus `check_docs.py`, report as printed.
Checker: independent re-run, plus an attempt to reach the fake transport with a
journal-less submit by any public path.

**Runs.** 1 Maker, 1 Checker.

### WP-1: T-I7 accounting inventory and closure — AUTHORIZED (D41 item 2, after WP-0 PASS)

**Deliverables.** `docs/evidence/ACCOUNTING_INVENTORY.md` with one row per entry
point: counted, non-trial label, or gap. Every gap closed by a ledger hook writing
to the path the caller passes (default the real ledger) or a `NON_TRIAL: not
counted` header line with the reason. `--no-ledger` runs must print that header.

**Entry points the inventory must cover.** Beyond the four the audit named:

| Entry point | Today | Required |
|---|---|---|
| `b1_walkforward._choose_cell` (`src/bybit_ai_exec/b1_walkforward.py:552`) | 27 cells per train window, no row | Emit trial records through the hook; selection rule and result unchanged |
| `scripts/b1_walkforward.py` | no `--ledger` | Accounting hook |
| `scripts/walk_forward.py` | scores folds, no ledger | Hook or `NON_TRIAL` label |
| `scripts/calibrate_ema_pullback.py` | calibrates, no ledger | Hook or label |
| `scripts/rework3_grid_evidence.py` | scratch-only by design | State the non-trial label and why scratch output is not a trial |
| `scripts/b1_edgelab_report.py` | builds a report from existing runs | Label as non-trial reporting |
| `scripts/reality_check.py`, `scripts/b1_mt5_parity.py` | descriptive and engineering-only | Explicit non-trial labels citing D28/D29 |
| `scripts/backtest_trend.py`, `scalping_feasibility.py`, `three_methods_v0.py` | `--no-ledger` | `NON_TRIAL` header |

**Acceptance (B-1, B-2, B-3, B-8).** Inventory table present and complete;
gaps closed; walk-forward cell selection countable with trade-identical output on
BTC/ETH/SOL; tests use synthetic fixtures and temporary ledgers only.

**Runs.** 1 Maker, 1 Checker (Checker searches independently for missed entry
points and regenerates the proposal file into scratch to diff it).

### WP-2: T-I8 V2 caller cost stress — AUTHORIZED (same batch as WP-1)

**Work.** Recompute mean and bootstrap lower bound from per-trade R at
`V2_COST_MULTIPLIER` times the round-trip cost, in the caller. The gate's
thresholds and `V2_COST_MULTIPLIER` stay unchanged. State in the B1 report output
that results omit funding.

**Acceptance (B-4, B-5, B-7).** A test shows a candidate that passes at 1.0x and
fails at 1.5x is rejected; `specs/`, gate thresholds and existing `trials.jsonl`
rows are unchanged and the ledger hash is identical at start and end; the funding
omission is printed.

**Note.** The corrected B1 verdict this produces is **new evidence**, not a
correction of the old one. Record it as such; do not overwrite the recorded
V2 result.

**Runs.** Included in the WP-1 batch.

### WP-3: T-F5b proposal, no append — AUTHORIZED (same batch)

**Deliverables.** `docs/evidence/T-F5B_PROPOSED_ROWS.jsonl` generated by code from
stored data, and `docs/evidence/T-F5B_PROPOSAL.md` stating row count, runs
covered, the effect on the DSR trial count N, and the command that would append.
Nothing appended.

**Acceptance (B-6).** Checker regenerates from the stated command into scratch and
diffs. A PASS does **not** approve appending; that is the owner's decision
(section 6, DEC-2).

**Sequencing consequence.** The proposal changes N, which changes the deflation
denominator for every B1 statement. Do not re-quote V2 as passing or failing until
DEC-2 is answered.

### WP-4: T-V4 inconclusive verdicts — PROPOSED

**Problem.** `Verdict` has no inconclusive value, so a thin sample must be
reported as a fail or as undetermined.

**Work.** Add the value to the closed vocabulary, return it where the gate lacks
the inputs to judge, keep the existing `evaluate_all` stop-at-first-non-pass
semantics explicit for the new value, and add the friction-stress grid the card
requires (positive at every multiplier in a pre-set grid). Thresholds unchanged.

**Acceptance.** Every gate can express incomplete evidence; a test asserts a
sample below the V1 floor returns the inconclusive verdict rather than `fail`;
`NO_EDGE` is unreachable from an input shortage.

**Dependency.** After WP-1 and WP-2, so the verdict change lands on a stable
caller.

### WP-5: T-V3 regime measurement — PROPOSED

**Work.** Replace the hard-coded flags with measured bull and bear legs defined
only from information available before each decision, frozen in writing before
new evidence is evaluated. Do not copy the EdgeLab labelling rule the card
rejects.

**Acceptance.** The two booleans are computed, not asserted; the definition is
recorded with a hash before the next evaluation run; V1's detail text no longer
claims measurement it does not perform.

**Dependency.** Must precede WP-7 and any forward evidence.

### WP-6: T-V5 block bootstrap — PROPOSED

**Work.** Fix the time-blocking method and block length in writing before
comparing results, report both the independent and block estimates, never select
whichever passes, and count any extra search in the ledger.

**Acceptance.** Both methods appear in the report with their inputs; a test shows
a clustered series where the independent bound is optimistic and the block bound
is not silently dropped from the output.

**Dependency.** After WP-1, because the extra search must be countable.

### WP-7: T-V2 independent parity — PROPOSED

**Work.** A second B1 implementation matching per trade within 0.02R, reusing none
of the production signal code.

**Dependency.** After WP-5 and WP-6, so the comparison denominator is fixed. This
supersedes the older T-D1-replicate idea.

### WP-8: T-T1d and T-T1e reservation and recovery — PROPOSED, needs DEC-3

**Work** (only after the owner answers R-1 to R-5): insert a `RESERVED` row before
any exchange call, relying on the existing UNIQUE index
(`src/bybit_ai_exec/journal.py:27`); mark `REJECTED`, `OPEN` or `ABANDONED` after
the POST resolves; resolve every `RESERVED` row on start and refuse to arm until
none remain, with a schema migration that keeps existing rows and backs up
`trades.db` first.

**Acceptance.** A two-thread test against a temporary journal with a recording
fake transport produces exactly one POST; a simulated crash between acceptance and
journal write is detected on restart and produces no second POST; an unknown
lookup result keeps the refusal.

**Note.** `src/bybit_ai_exec/workflow.py:146-153` already refuses a missing journal
*after* acceptance. That refusal is the reason WP-0 exists, and it does not
replace reservation.

### WP-9: T-V7 fill, trade and fee records — PROPOSED

**Work.** Three distinct record types: individual fills, completed strategy trades
reconstructed from fills, and fee observations. Reconcile partial exits, funding
and fees to the exchange's own records before any cost claim.

**Acceptance.** Several partial fills collapse into one trade; a partial exit
reconciles to the exchange record; a fee observation is stored once and referenced
by both the fill and the trade.

**Dependency.** After WP-8, because a reservation row is the only durable anchor
for a fill that arrives twice.

### WP-10: T-V6 signed funding — PROPOSED

**Work.** Fix the sign convention in writing (positive funding is an expense paid
by the position, negative is income received), carry signed cash flows, never clip
credits to zero, and make the cost stress multiply expenses only.

**Acceptance.** Both directions tested; a stress run cannot increase funding
income; the convention is stated once and referenced by the executable study.

### WP-11: T-B1-S2 executable study — PROPOSED

**Work.** A separate executable study with fills, misses, fees, slippage and
funding, kept apart from the close-price reference study.

**Dependency.** WP-9, WP-10, and enough measured fills (WP-12).

### WP-12: T-B-fills measured costs — PROPOSED, needs DEC-5

**Work.** Collect demo fills per path until the 50-order floor is met, then
replace defaults **by a committed diff citing the measurement file hash**. The code
already enforces the floor at `src/bybit_ai_exec/execution_costs.py:52`; the script
already refuses to change a default.

**Owner involvement.** Each fill needs an owner `CONFIRM`. No agent can supply it.

**Acceptance.** Full per-path sample with the floor met; a committed default change
that cites the measurement hash; the "16 of 50" figure replaced everywhere with the
measured count.

### WP-13: alert sink and coverage (T-S3 decision implementation, T-I4) — PROPOSED

**Work.** Implement the decided local file sink alongside the console sink, make a
BLOCKED condition visible, and produce a daily coverage report. **The current
`alert.py` has no file sink**, so D41's decision is unimplemented. Add the T-I4
acceptance case: every expected closed bar has exactly one decision row, including
a stale-data case, a missed bar and a restart.

**Acceptance.** A forced failure appears as a BLOCKED alert in both sinks; coverage
equals expected bars; a missed bar is named, not silently absent.

**Dependency.** Needs DEC-4 for the implementation go.

### WP-14: refresh and schedule qualification (T-S1, T-S2) — PROPOSED

**Work.** Qualify the permitted BTCUSDT H4 refresh (validation, atomic replace,
symbol and venue refusals) and the UTC schedule with Rangoon conversion. D40's
exemption applies: the operational signal scan may read sealed bars, and its
outputs must never feed research or selection.

**Acceptance.** A forced validation failure leaves the previous file intact; a
refused symbol and a refused venue each produce a named refusal; the schedule
description matches the registered task arguments.

**Note.** D19 puts the refresh on a source machine, not the trading machine. The
run here is evidence of the code path, not of the deployed job.

### WP-15 to WP-19: operational evidence — PROPOSED

| ID | Work | Acceptance | Gate it closes |
|---|---|---|---|
| WP-15 | Ten consecutive live Demo sessions | Ten session records, zero faults, `NO_SETUP` counted as a valid outcome | R1 |
| WP-16 | Twenty tickets per strategy re-derived from the same bars | 100% agreement, `docs/evidence/CONFORMANCE.md` regenerated with a non-zero count | R2 |
| WP-17 | Executed ticket outcomes with entry, exit, MAE/MFE and cost | Journal rows with closed exits and fees | R3 |
| WP-18 | D16 start readiness | 18 closed bars over three days with zero missing bars, every forced failure visibly BLOCKED, signal-log head hash written outside the repository | forward-test start |
| WP-19 | First seal record after the 2026-12-07 cut-off | A `SEAL_LEDGER` record that can be committed (requires a `.gitignore` decision) or archived outside the repository | OD-3 evidence |

### WP-D1: documentation remediation — PROPOSED, docs only

Fix section 4 in one batch: regenerate `STATUS.md` with
`scripts/update_status.py`; correct the B1 card's C-1 line and the walk-forward
path; split the roadmap scheduler row into "code exists / operationally
unqualified" with an evidence link; mark T-T1c, T-I7 and T-I8 as authorized with
the D41 reference; replace every "16 of 50" with the measured count from
`COSTS.md`; prune or archive the superseded rows in `MERGE_READINESS.md`; add a
dated superseding note to the audit page's C-1 line.

**Acceptance.** `check_docs.py` reports 0 broken and 0 orphan; no generated file is
hand-edited; no evidence file is rewritten.

### Dependency order

```mermaid
flowchart TD
    WP0["WP-0 T-T1c close"] --> WP1["WP-1 T-I7 inventory"]
    WP1 --> WP2["WP-2 T-I8 V2 stress"]
    WP1 --> WP3["WP-3 T-F5b proposal"]
    WP3 --> DEC2{"DEC-2 owner: rows?"}
    WP2 --> WP4["WP-4 T-V4 verdicts"]
    WP4 --> WP5["WP-5 T-V3 regime"]
    WP5 --> WP6["WP-6 T-V5 blocks"]
    WP6 --> WP7["WP-7 T-V2 parity"]
    WP0 --> DEC3{"DEC-3 owner: T-T1d/e"}
    DEC3 --> WP8["WP-8 reservation + recovery"]
    WP8 --> WP9["WP-9 T-V7 records"]
    WP9 --> WP10["WP-10 T-V6 funding"]
    WP10 --> WP11["WP-11 B1 executable"]
    DEC5{"DEC-5 owner CONFIRM x N"} --> WP12["WP-12 measured costs"]
    WP12 --> WP11
    DEC4{"DEC-4 owner: alert sink"} --> WP13["WP-13 alert + coverage"]
    WP13 --> WP14["WP-14 refresh + schedule"]
    WP14 --> WP15["WP-15 R1 live"]
    WP15 --> WP16["WP-16 R2 conformance"]
    WP16 --> WP17["WP-17 R3 outcomes"]
    WP17 --> WP18["WP-18 D16 start"]
    DEC2 --> WP19["WP-19 seal evidence"]
    WPD1["WP-D1 docs"] -.-> WP4
```

---

## 6. Owner decisions required

| # | Decision | Why it blocks | Recommendation |
|---|---|---|---|
| DEC-1 | T-T1c A-1: move the guard above the DRY_RUN return, or narrow the criterion | Card A cannot close while the literal criterion is unsatisfied | Move the guard (WP-0 Option 1) |
| DEC-2 | Approve, reject or defer the T-F5b proposed rows | The row count sets N for every deflation statement; Card C cannot start | Read the proposal, then decide; do not approve blind |
| DEC-3 | T-T1d/e R-1 to R-5: reservation, resolve-on-start, schema migration, test method, one card for both | No order-path code change is authorized (D41 item 4) | Adopt reserve-before-POST with the existing UNIQUE index |
| DEC-4 | Implementation go for the alert file sink and coverage report | D41 decided the sink but nothing authorized building it | Go, as a small card |
| DEC-5 | Owner `CONFIRM` actions for the remaining measured-cost fills | Only the owner can confirm; the 50-order floor is a project rule | Continue until the floor is met per path |
| DEC-6 | Authorization window for the ten live Demo sessions | R1 requires live sessions; D24 keeps `confirm --submit` closed | Authorize sessions while explicitly excluding strategy submission |

Deferred and out of the current BTC B1 scope (D41 item 5): funding carry, symbols
beyond BTC, the B1 trailing-exit card, and the MT5 track. They are not planned here.

---

## 7. Validation run for this review

All commands run in `D:\Bybit Scalping` with the project `.venv`, bytecode and
pytest cache writes disabled where practical. No network, no arming, no
confirmation, no order placement.

| Command | Result |
|---|---|
| `.venv\Scripts\python.exe -B -m pytest tests -q -p no:cacheprovider` | **1761 passed in 1362.10s (0:22:42)**, exit 0, no skips, not interrupted |
| `.venv\Scripts\python.exe -B scripts/check_docs.py` | `0 broken link(s), 0 orphan document(s)`, exit 0 |
| Targeted `tests/test_submit.py tests/test_orderpath.py tests/test_ticket_expiry.py` | 91 passed, exit 0 |
| Probe: `submit(journal=None, dry_run=True)` | Returns a DRY_RUN result, no refusal |
| Probe: guard reverted in-process | Journal-less submit reaches `verify_margin_mode`, then refuses later |
| Probe: ledger counts | 121 rows; 29 trend identities; 49 unproven without the provenance file |

An interrupted suite is not a PASS. Nothing was interrupted here. Passing tests
establish the plumbing only.

**Integrity records**

| | Start (2026-12-05 20:53 +06:30) | End (2026-12-05 21:28 +06:30) |
|---|---|---|
| `git rev-parse HEAD` | `e8882a3219e154a68cdf566e17e4b00367576d76` | `e8882a3219e154a68cdf566e17e4b00367576d76` |
| `git status --short` | 4 modified files: `submit.py` and three tests | Identical; uncommitted changes preserved |
| `trials.jsonl` SHA-256 | `AE301C399C50633B88083C95E47DD04FDE32ADF058D2C1AEF8FF6F5E57A9B8C2` | Identical |

Scratch directory deleted; existence verified false. No cleanup refusal.

---

## 8. What this document does not do

- It does not mark any card PASS, and it is not a Checker verdict.
- It does not authorize a Maker run. Only section 6 and existing decisions do.
- It does not append a trial, change a threshold, edit a spec or rewrite evidence.
- It does not estimate completion, and it does not imply profitability from a
  passing suite.
- It does not repeat historical findings as current: where a finding is superseded
  (C-1 grid parity, D30 provenance), it says so.

Until one card passes V0-V5 net of measured cost, survives a pre-registered forward
Demo test, has R1/R2/R3 on record and receives an owner decision memo, the
done-state remains Stage 1: supervised Demo plumbing with no strategy attached.