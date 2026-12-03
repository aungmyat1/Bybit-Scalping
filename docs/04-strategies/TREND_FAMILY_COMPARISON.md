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

These numbers are synthetic and establish **no winner, statistical or
otherwise**. The 0.9R gap between SMC and EMA is well inside any plausible
sampling error. The example only shows that small input errors can reorder a
ranking. The Holm thresholds in the source (0.0167 / 0.025 / 0.05) are
arithmetically correct.

## 3. Why M5/M15 is rejected: reproducible cost evidence

| Evidence | Where | Reproduce with |
|---|---|---|
| M15 cost 0.552R, H1 0.263R, H4 0.120R; V0 limit 0.15R; no gross edge at any tested timeframe | [SCALPING_CLOSURE.md](SCALPING_CLOSURE.md), generated from pre-registration `specs/scalping-feasibility-v1.json` (sha256 `efbdea4b…705e`) | `python scripts/scalping_feasibility.py` |
| Cost constants: maker 0.020%, taker 0.055%, taker slippage 0.10% per side, limit 0.02% | `src/bybit_ai_exec/costs.py` (`costs-v1`) | `round_trip_cost()` |
| Minimum stop for V0: taker/taker 2.07%, maker/taker 1.30%, maker/maker 0.53% of price | [B3_TREND_CONTINUATION.md](B3_TREND_CONTINUATION.md) §1 | round-trip cost ÷ 0.15 |
| Retirement decision | D2 in [DECISIONS.md](../01-charter/DECISIONS.md); [CLOSED_SCALPING.md](CLOSED_SCALPING.md) | — |

M5 was not in the pre-registered grid. Its rejection is an inference: stops on
M5 are at most as wide as on M15 for the same structure, so M5 cost per R is at
least as high as M15's. This is not a measured M5 result.

## 4. Active campaign (D35)

| Family | Identity | Child slots | Status |
|---|---|---:|---|
| Channel trend follower (H4) | [B1](B1_TREND.md), rule `trend_following` | 8 active | existing; fails V2 on BTC |
| Breakout + Retest (H4/H1) | [B3](B3_TREND_CONTINUATION.md) | 8 active | draft candidate |
| EMA Pullback (H4/H1) | new contract, to be drafted | 8 reserved | contract drafting approved; nothing else |
| SMC Continuation | — | 0 | closed (D33); E05 excluded |

The retired intraday EMA strategy (`ema_pullback.py`) is not reactivated.

## 5. Trial-budget accounting

1. **What consumes a slot:** any evaluated child of a family, meaning a new
   immutable identity with a parent link. That includes invalid, blocked and
   abandoned runs, once their trial id has been reserved.
2. **What does not consume a slot:**
   - a parent baseline run (it is still a ledger trial);
   - descriptive diagnostics on an existing run that change no rule;
   - re-running an identical identity on the same data (it must reproduce
     byte-identically).
3. **Reservation:** the trial id and slot are written to the ledger *before*
   evaluation. A slot is never released.
4. **Cap:** 8 child slots per family. The first round is one child per active
   family. Any later round needs a written proposal.
5. **Deflation:** every row (parents and children) counts in
   `ledger.trial_count(rule=...)` for that family. The V2 DSR uses that count.
   B1's existing grid trials remain in its count.
6. **Gate V2 is unchanged:** mean > 0, bootstrap lower bound > 0, DSR ≥ 0.95
   ([GATES.md](../03-methodology/GATES.md)). Holm across families is optional
   descriptive output and is never read by `gates.py`.

## 6. Exploratory versus confirmatory data access

| Mode | Data | Who or what | Allowed | Forbidden |
|---|---|---|---|---|
| Exploratory | Development population only | Diagnostics, parent baselines, children within budget | Any number of descriptive reads; budgeted child runs | Any read of the OD-3 protected population |
| Confirmatory | OD-3 protected population, once per frozen candidate | T-X9 pipeline, independent recompute (T-V2, T-V4) | One pass of a frozen spec | Tuning, re-runs after seeing results, evaluating unfrozen children |

- **No confirmatory test of individual children.** Children are exploratory;
  at most one frozen candidate per family goes to confirmation.
- **Confirmation stays blocked until OD-3 names the protected population.**
  Any data used in development, or used to select a candidate, can never become
  confirmatory (D30 OD-3).
- **Purge and embargo at partition boundaries** (T-V1, D32). A trade that
  starts in one partition never completes on another partition's bars.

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

## 9. Implementation mission: for independent review, not authorized

**Mission M-TFC-0: read-only readiness and contracts.**

| # | Deliverable | Files | Check |
|---|---|---|---|
| 1 | B3 D0 readiness: H1/H4/funding coverage and gaps for the candidate periods | report under `docs/evidence/` | Generated from the manifests; reproducible |
| 2 | EMA Pullback H4/H1 research contract (draft) | `docs/04-strategies/B4_EMA_PULLBACK.md` | States its difference from the retired intraday version; cost floor; stages and rejection reasons |
| 3 | Stand-in outcome definition for rejected candidates | the B3 doc | Fixed horizon, same stop geometry, MFE/MAE; defined before any run |
| 4 | Funnel event-table schema | `docs/03-methodology/` | One row per opportunity and stage, with a rejection reason |
| 5 | Trial-slot ledger fields (`family`, `slot`, `parent_id`, `mode`) | proposal only; no change to `ledger.py` | Existing rows untouched |
| 6 | Input list for the OD-3 exposure audit | the OD-3 audit card | Lists which periods each family has already touched |

Out of scope: code under `src/`, any backtest, any ledger row, `specs/`, gate
thresholds, and anything touching orders, `.env` or keys.

Reviewer: Codex, one round. It returns PASS, FAIL (naming the criterion) or
BLOCKED against this table and D35.
