# Trend-continuation family comparison: experiment design (revision 2)

Status: **accepted with revisions, planning only (D35).** No strategy
implementation, rule removal, backtest, order placement, commit or promotion is
authorized.

Source: an owner-supplied design, "AIFO Crypto Trend-Continuation Experiment
Optimizer V0.1", written for the ag-edgelab repo and checked against this
project on 2026-12-03. Revision 2 applies the owner review recorded in D35.

## 1. What carries over

- **Experiments, not a parameter search.** AI proposes hypotheses. Each one
  states its mechanism, one primary change, the predicted direction and a
  falsification condition. Deterministic code computes every result (D33
  item 2).
- **Trial identity first.** Every proposal gets a trial id before evaluation.
  Rejected, invalid and unsuccessful trials stay in the ledger, and there is no
  silent restart.
- **Full chronological replay for any path-dependent change.**
- **Native denominators.** Stage retention is never compared across families
  with different candidate generation.
- **Three questions answered separately:**
  1. Does a filter select better candidates? (stand-in outcomes)
  2. Does the changed strategy earn more? (full replay, net)
  3. Is it reproducible? (frozen candidate, untouched data)
- **Per-trade and calendar-time results together** (selectivity cost, D33).

## 2. Arithmetic: corrected illustration (synthetic numbers)

Net expectancy = win rate × average win − (1 − win rate) × 1R − cost.

| Strategy | Win rate | Avg win | Cost | Net R/trade | Trades | Total R |
|---|---:|---:|---:|---:|---:|---:|
| Breakout | 44% | 2.0R | 0.16R | +0.160R | 220 | +35.20R |
| EMA | 51% | 1.4R | 0.13R | **+0.094R** | 410 | **+38.54R** |
| SMC | 43% | 2.4R | 0.19R | +0.272R | 145 | **+39.44R** |

The source stated EMA at +0.11R and 45.1R, which is wrong.

The corrected arithmetic is arithmetically self-consistent:

- Breakout: 0.160R × 220 = 35.20R.
- EMA: 0.094R × 410 = 38.54R.
- SMC: 0.272R × 145 = 39.44R.

These are synthetic. They establish **no winner**, and they say nothing about
statistical significance. The SMC–EMA total difference (about 0.9R over 145 and 410
synthetic trades) cannot be shown to be inside or outside sampling error, because
**no sampling model is supplied and no suitable data underlies these rows**.
Sampling uncertainty cannot be established from a synthetic summary at all. The
example shows one thing only: small input errors can reorder a ranking. The Holm
thresholds in the source (0.0167 / 0.025 / 0.05) are arithmetically correct.

What the table does **not** do:

- It does not establish a strategy winner, on any data.
- It does not establish statistical significance for any row, and it does not
  establish that any apparent difference is negligible either. Both directions of
  inference are unavailable without a sampling model.
- It does not substitute for a sampling model. Any claim about uncertainty needs a
  stated sampling model and suitable data; three synthetic rows are neither.
- It does not refresh, replace or supersede any historical result.

## 3. Why M5/M15 is rejected: reproducible cost evidence

| Evidence | Where | Reproduce with |
|---|---|---|
| M15 cost 0.552R, H1 0.263R, H4 0.120R; V0 limit 0.15R; no gross edge at any tested timeframe | [SCALPING_CLOSURE.md](SCALPING_CLOSURE.md), generated from pre-registration `specs/scalping-feasibility-v1.json` (sha256 `efbdea4b…705e`) | `python scripts/scalping_feasibility.py` |
| Cost constants: maker 0.020%, taker 0.055%, taker slippage 0.10% per side, limit 0.02% | `src/bybit_ai_exec/costs.py` (`costs-v1`) | `round_trip_cost()` |
| Minimum stop for V0: taker/taker ≈ 2.0667%, maker/taker 1.30%, maker/maker ≈ 0.5333% of price | [B3_TREND_CONTINUATION.md](B3_TREND_CONTINUATION.md) §1 | round-trip cost ÷ 0.15 |
| Retirement decision | D2 in [DECISIONS.md](../01-charter/DECISIONS.md); [CLOSED_SCALPING.md](CLOSED_SCALPING.md) | — |

M5 was not in the pre-registered grid, so **no M5 result was measured**. The only
timeframe claim this document makes is conditional:

> If a specified strategy's M5 stops are no wider than its M15 stops under the same
> execution-cost assumptions, then M5 cost per R is no lower than M15's.

That condition was **not established** by the measured grid: it depends on
structure and stop placement, which the grid did not test on M5. It is therefore a
conditional inference about an untested timeframe, not a measurement, and it is not
a general claim about M5 stops across strategies.

Recorded figures that belong to the **retired scalping experiment**, not to B3:

- H4's 0.120R is a scalping-feasibility V0 cost reading at that experiment's
  median stop. It is not a B3 validation result, and it does not show B3 is
  feasible.
- M15's 0.552R and H1's 0.263R are readings from the same retired experiment.
- M5 was not directly measured in that feasibility grid.
- Any M5 stop-width assumption is conditional on a specified strategy's geometry,
  not a measured property of M5.
- The scalping retirement stands: [SCALPING_CLOSURE.md](SCALPING_CLOSURE.md) is
  unchanged by this document and is not regenerated. D2 records the retirement.

## 4. Planned research allocation — not authorized to execute (D35)

D35 grants **planning authority only**. It accepts this comparison as a plan and
approves drafting one EMA-pullback research contract. It does not authorize a
campaign, a child evaluation, a backtest or an implementation. No child slot is
reserved by this document, and no child slot is consumed by reading it.

| Family | Identity | Planned child slots | Status |
|---|---|---:|---|
| Channel trend follower (H4) | [B1](B1_TREND.md), rule `trend_following` | 8 planned | existing; fails V2 on BTC |
| Breakout + Retest (H4/H1) | [B3](B3_TREND_CONTINUATION.md) | 8 planned | draft contract, never run |
| EMA Pullback (H4/H1) | contract not yet drafted | 8 conditional | contract drafting approved; nothing else |
| SMC Continuation | — | 0 | closed (D33); E05 excluded |

- 8 + 8 + 8 = the 16 active and 8 reserved slots D35 records, restated as a plan.
- EMA slots are **conditional**: they exist only if that contract is approved and
  only if the other prerequisites in §10 are met.
- The first round proposes **one controlled experiment per active family**, again
  conditional on prerequisites and on explicit campaign authority. Being proposed
  here is not authority.
- E01 and E02 remain unauthorized (§8). SMC stays closed and E05 stays excluded.
  OD-5 stays deferred.

Planning approval does not authorize implementation. The retired intraday EMA
strategy (`ema_pullback.py`) is not reactivated.

## 5. Trial-budget accounting (plan; the ledger does not implement it)

This section is a **proposal**. None of it exists in code. The measured
behaviour of the current ledger is in [TRIAL_LEDGER.md](../03-methodology/TRIAL_LEDGER.md);
where the two differ, the code is the fact and this table is the plan.

1. **Consumption is at reservation time.** A child's slot is permanently consumed
   when its reservation is recorded, **before** any evaluation. A slot is never
   released, refunded or recycled. Abandoned and blocked reservations retain their
   consumed slot: a banned or abandoned attempt is still an attempt.
2. **What therefore does not consume a child slot:**
   - a parent baseline run (it is still an evaluated ledger trial);
   - a descriptive diagnostic, **only** when it creates no new evaluated strategy
     variant;
   - a replay of an identical identity, which retains the reservation and the
     identity it already had.
3. **Cap:** 8 child slots per family. The first round proposes one child per active
   family. Any later round needs a written proposal.
4. **Evaluated identity accounting is a separate book.** `ledger.trial_count(rule=...)`
   counts **distinct reconciled identities** — one per identity returned by
   `identity_of()` — not rows and not reservations. Parents and children both enter
   that count, and B1's existing grid identities remain in it. Rows appended as
   replays do not raise it.
5. **Gate V2 is unchanged:** mean > 0, bootstrap lower bound > 0, DSR ≥ 0.95
   ([GATES.md](../03-methodology/GATES.md)). Holm across families is optional
   descriptive output and is never read by `gates.py`.

### Reservation consumption versus evaluation consumption

Two books, never merged:

| Question | Answered by | Answer |
|---|---|---|
| Was this child slot spent? | the proposed reservation registry (§5a) | yes, at the moment the reservation is written |
| Did this variant enter the search count? | `ledger.trial_count()` over distinct reconciled identities | only once its row exists and resolves to a new identity |

Consequences the plan must honour:

- A reservation with no row appended leaves the **search count unchanged** and the
  **slot consumed**. That is the intended behaviour.
- A replay adds no identity and no reservation.
- **No universal ordering between the two totals.** Evaluated identities can
  outnumber child reservations: historical grid identities and parent baselines
  exist without any child reservation, and a parent baseline is counted in the
  search history while consuming no child slot. Confusing the two totals in either
  direction is an error.
- The only invariant the plan asserts about the two books is scoped: **within the
  proposed reservation-controlled child workflow**, every evaluated child must link
  to a prior reservation. Comparing totals across different scopes is meaningless
  unless both sides are restricted to that same workflow.
- No DSR counting-policy change is implemented, implied or proposed by this plan.

### 5a. Proposed child-slot registry (not built; do not implement from this card)

A future, **separate, append-only** reservation/event registry. It is not the
trial ledger, it does not live in `trials.jsonl`, and nothing in this document
creates it, reserves a slot or writes a row.

Proposed fields:

| Field | Purpose |
|---|---|
| `reservation_id` | immutable id for one reservation event |
| `family` | B1 / B3 / EMA pullback |
| `slot` | ordinal within the family, 1..8 |
| `parent_id` | evaluated ledger identity this child descends from |
| `proposal_reference` | the card or document that proposed the child |
| `spec_hash` | hash of the frozen child spec |
| `mode` | exploratory or confirmatory |
| `authorization_reference` | the decision that permits the run; empty means unauthorized |
| `status` | `reserved` / `evaluation_attempted` / `valid` / `invalid` / `blocked` / `abandoned` |
| `evaluated_ledger_identity` | the ledger identity that resulted, if any |

Four concepts that must stay separate, **none of which implies a gate PASS**:

1. **Reserved** — the slot is permanently allocated. It is spent at reservation
   time, before any evaluation.
2. **Evaluation attempted** — an execution of the planned evaluation was started.
   This says nothing about the result.
3. **Statistically valid** — the result meets the applicable data and statistical
   validity requirements. Invalid results are recorded, not deleted.
4. **Sharpe-complete** — the required Sharpe information is present **for that
   reconciled identity**, with an observed finite value. Absent Sharpe is reported
   as absent, never as zero, never imputed, and never inherited from a neighbouring
   identity (see [TRIAL_LEDGER.md](../03-methodology/TRIAL_LEDGER.md)).

The registry itself remains a **proposal**. This document creates no registry, no
reservation and no ledger row, and authorizes none.

Required invariants for any future implementation:

- Reservations do not change `Trial.key()`; the ledger identity is untouched.
- Existing rows and their identities remain unchanged.
- A reserved child slot is never recycled or renumbered.
- Abandoned or blocked reservations still consume budget.
- An identical replay retains its original reservation; it does not get a second.
- Parent baseline evaluations do not consume child slots, but they remain in the
  historical search evidence that deflation uses.
- A descriptive diagnostic consumes no child slot **only** when it creates no new
  strategy identity and no evaluated variant.
- Invalid or blocked attempts never receive fabricated Sharpe or expectancy values.
- Statistical trial accounting (ledger identities) stays distinct from operational
  reservation accounting (slots).

No DSR counting-policy change is implemented or proposed here. The
reservation-vs-evaluation split is stated in §5.

## 6. Exploratory versus confirmatory data access

| Mode | Data | Who or what | Allowed | Forbidden |
|---|---|---|---|---|
| Exploratory | Development population only | Diagnostics, parent baselines, children within budget | Any number of descriptive reads; budgeted child runs | Any read of the OD-3 protected population |
| Confirmatory | OD-3 protected population, once per frozen candidate | T-X9 pipeline, independent recompute (T-V2, T-V4) | One pass of a frozen spec | Tuning, re-runs after seeing results, evaluating unfrozen children |

- **No confirmatory test of individual children.** Children are exploratory;
  at most one frozen candidate per family goes to confirmation.
- **Confirmation is blocked, and the audit has already been run.** OD-3's audit
  verdict is `NO_PROTECTED_VERIFICATION_POPULATION_ESTABLISHED`
  ([OD3_EXPOSURE_AUDIT.md](../06-plans/OD3_EXPOSURE_AUDIT.md), D31). This is a
  completed finding, not a pending audit. So confirmation is not "waiting for an
  audit"; it is waiting for a population to be established and protected.
- **No unseen population is nominated here.** The audit found none, and this
  document does not invent one.
- Any data used in development, or used to select a candidate, can never become
  confirmatory (D30 OD-3). `UNKNOWN != UNSEEN`: an unexamined period is not
  thereby unused. Refreshed bytes do not create a new holdout.
- Future B1 evidence is not automatically available to new children. OD-5 needs a
  separate owner decision and stays deferred.
- **Purge and embargo at partition boundaries** (T-V1, D32). A trade that
  starts in one partition never completes on another partition's bars.

## 6a. What OD-5 still requires (finding, not a task list for this mission)

| Requirement | Status |
|---|---|
| Claim-specific population identity, instrument and dates | not established |
| Prior exposure and selection history across sessions and branches | not established |
| Data admission and lineage | not established |
| Coverage and clock integrity | not established |
| Cost assumptions for that population | not established |
| Protection/access registration that is verified to exist | not established |
| Purge and embargo boundaries | not established |
| Evidence that candidate selection did not use protected results | not established |

The audit's own list of required evidence is in
[OD3_EXPOSURE_AUDIT.md](../06-plans/OD3_EXPOSURE_AUDIT.md); this table only
restates it so the planning document cannot read as if the work were done.

## 7. Common risk normalization for calendar-time comparison

The comparison is in R units only. No position sizing, leverage or account
equity is involved; those stay owner-managed.

- **One trade = 1R of initial structural risk.** Net R = net P&L ÷ initial
  stop distance, both in price terms per unit, after `costs-v1` fees,
  slippage and funding settled while the trade is held.
- **Calendar series.** Each family's net R is summed by ISO week, with zero for
  weeks without trades. All families share the same weeks, the same partition
  and the same cost model.
- **Overlap.** Within a family at most one position is open (duplicate
  control). Each week also reports the peak number of concurrent open R units,
  so that families with more simultaneous exposure are visible, not hidden.
- **Paired comparison.** The weekly difference series D(A,B) = R(A) − R(B) is
  reported with a block-bootstrap interval. The block length is pre-stated, and
  a sensitivity check at half and double the block length is also reported.
  This is descriptive and never a gate.
- **Both views are reported:** per-trade net R and the weekly series. Neither
  one alone selects a winner.

## 8. Rule-removal proposals (not authorized; for D31 review)

### E01: retest requirement (B3)

| Field | Content |
|---|---|
| Parent | B3 V1 (breakout → retest → trigger) |
| Child identity | B3 V1_E01, an immutable new spec; it changes one rule |
| Change | Remove the retest stage. Enter on the next bar after the H1 breakout close. |
| Causal effect expected | More entries and earlier entries. Stops are wider (from the breakout bar low), so the cost floor passes more often. More false breakouts. |
| Prediction | Lower net R per trade, higher count; total R direction unknown |
| Falsifies "retest adds value" if | The child's weekly net R series is not worse than the parent's, and the child's per-trade net R is within the parent's bootstrap interval |
| Replay | Full chronological replay. The parent's event table is never edited. |
| Risks | Different stop geometry confounds the result. It is a composite test (entry + stop) and must be labelled as such. |
| Acceptance | Slot reserved before the run; parent and child on the same development weeks; per-stage funnel report for both; result `RETAIN` or `REJECT`, never `NO_EDGE` |

### E02: closed-bar confirmation (B3)

| Field | Content |
|---|---|
| Parent | B3 V1 |
| Child identity | B3 V1_E02 |
| Change | Remove the H1 higher-low + close-above-retest-high trigger. Enter on the first H1 close back above the breakout level after the retest. |
| Causal effect expected | Earlier entry at a better price and with a tighter stop, so a higher cost-floor rejection rate. More retests that then fail. |
| Prediction | Higher stop-out rate; R per trade direction unknown |
| Falsifies "confirmation adds value" if | Same criteria as E01 |
| Replay | Full replay |
| Risks | Stop moves with the trigger, so this is also composite |
| Acceptance | As E01 |

Both proposals need owner authority under D31 before any run.

## 9. Read-only review mission: M-TFC-0

**Mission M-TFC-0 is a report-only independent review.** It produces one verdict
report in its own response. It does not produce repository artifacts.

### What M-TFC-0 may do

- Inspect authorized documentation, source and metadata (read-only).
- Assess readiness and contract gaps against D35 and this document.
- Propose wording, schemas and a reservation policy **in its report text**.
- Return an independent report with evidence references and per-criterion
  verdicts (PASS / FAIL naming the criterion / BLOCKED).

### What M-TFC-0 may not do

- Create or edit any repository file.
- Generate repository artifacts (no report file under `docs/evidence/`, no
  generated markdown, no JSON, no manifests).
- Create contracts, schemas, ledger records or slot reservations.
- Run strategy evaluations, backtests, grids or parity replays.
- Inspect protected performance results.

Every deliverable below is therefore a **report section**, not a file. None of
them requires a repository mutation.

| # | M-TFC-0 report section | Verdict criterion |
|---|---|---|
| 1 | B3 D0 readiness assessment: H1/H4/funding coverage and gaps **as recorded in existing manifests** | States what the manifests support and what they do not; no new data read |
| 2 | Review of the EMA Pullback H4/H1 contract **as drafted or as absent**; states the gaps a contract must close | Names what is missing, does not write the contract |
| 3 | Assessment of the stand-in outcome definition for rejected candidates (fixed horizon, same stop geometry, MFE/MAE) | Says whether it is defined before any run, or is not defined at all |
| 4 | Assessment of the funnel event-table schema requirement (one row per opportunity and stage, with a rejection reason) | Says whether a schema exists, without writing one |
| 5 | Assessment of the proposed trial-slot fields (`family`, `slot`, `parent_id`, `mode`, …) | Proposal review only; no change to `ledger.py`, no registry created |
| 6 | Assessment of the OD-3 audit's recorded unresolved requirements | Follows up on an audit that has already run; does not re-run it, does not name a population |

Out of scope for M-TFC-0: `src/`, any backtest, any ledger row, `specs/`, gate
thresholds, and anything touching orders, `.env` or keys.

Reviewer: Codex, one round, returning PASS / FAIL (naming the criterion) /
BLOCKED against the table above and D35. M-TFC-0 is a different mission from the
documentation-only Maker run recorded in
[M-TFC-DOC-1.md](../06-plans/cards/M-TFC-DOC-1.md), whose handoff is
[M-TFC-DOC-1_MAKER.md](../evidence/M-TFC-DOC-1_MAKER.md): that mission edits
documents, and this one edits nothing.

### Future documentation scope (separately authorized work, not M-TFC-0)

These deliverables would each require their own instruction. D35 authorizes
exactly one of them today.

| Future deliverable | Would write | Authority |
|---|---|---|
| EMA Pullback H4/H1 research contract draft | a new strategy document | **D35 authorizes drafting this contract** |
| B3 definitive execution-contract decision (entry, stop, trigger, fill, gap, recheck) | an edit to [B3_TREND_CONTINUATION.md](B3_TREND_CONTINUATION.md) | not authorized; needs a scoped instruction |
| B3 D0 readiness report | a file under `docs/evidence/` | not authorized; needs a scoped instruction |
| Funnel event-table schema | a methodology document | not authorized; needs a scoped instruction |
| Reservation registry and policy as written artifacts | methodology doc plus, later, code | not authorized; proposal only today |
| Stand-in outcome definition written into the B3 contract | an edit to [B3_TREND_CONTINUATION.md](B3_TREND_CONTINUATION.md) | not authorized; needs a scoped instruction |

D35's contract-drafting permission is narrow. It covers the EMA pullback research
contract; it does not cover the other five rows, and it does not authorize any
implementation, evaluation or registry. This documentation rework authorizes none
of the six.

## 10. Prerequisite order (documentation does not satisfy any step)

Nothing below is granted by this document or by D35. Steps 1-3 and 5-7 are
independent of documentation work; step 4 partly depends on it.

1. Independent C-1 Rework 3 recheck. C-1 currently **FAILS** criterion 9
   ([CHECK_C-1.md](../evidence/CHECK_C-1.md)); Rework 3 Maker evidence exists
   ([REWORK3_GRID_PARITY.md](../evidence/REWORK3_GRID_PARITY.md)) but no
   independent recheck has accepted it.
2. DS-1 Maker handoff, then C-2. C-2 is **BLOCKED** for absence of that handoff
   ([CHECK_C-2.md](../evidence/CHECK_C-2.md)).
3. Dependent DS-2 Maker handoff, then C-3. C-3 is **BLOCKED**
   ([CHECK_C-3.md](../evidence/CHECK_C-3.md)).
4. Contract and reservation-policy completion. This documentation mission can
   prepare wording; it cannot complete a contract.
5. Establish a protected verification population. OD-3 found none
   ([OD3_EXPOSURE_AUDIT.md](../06-plans/OD3_EXPOSURE_AUDIT.md)).
6. Explicit OD-5 authorization. Deferred.
7. Separately authorized development and verification.

Preparing documentation is compatible with all of the above and satisfies none
of them. Passing unit tests are not a Checker acceptance; a docs check is not
evidence of strategy correctness.
