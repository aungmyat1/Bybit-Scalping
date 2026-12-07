# EdgeLab accounting mapping (D41 Card B, B-1/B-2)

Derived from the existing policy in [TRIAL_LEDGER.md](TRIAL_LEDGER.md), not
invented here. The operative rule is **every evaluated cell is recorded**; the
ledger then reconciles by identity, so appending the same identity twice does not
raise N.

## The four concepts

| Concept | Definition | Where it lives |
|---|---|---|
| **Evaluation event** | a computation that actually ran | `build()`'s `on_evaluation` stream |
| **Candidate identity** | which rule, parameters, data and costs were evaluated | `(rule, params, data_sha256, cost_model_version, spec_sha256)` |
| **Trial identity** | whether the event is a distinct *evaluated variant* | `Trial.key()`, reconciled by `identity_of()` |
| **Relationship** | why two events are or are not the same trial | the table below |

Distinct evaluation events are **not** automatically distinct trials, and a
distinct trial identity is **not** automatically an increase in N. Three steps
separate the concepts, and each is measured rather than assumed:

1. Did a computation run? (the event)
2. Was it the same candidate as another event? (identity reuse)
3. Was that identity already in the ledger, possibly through provenance
   aliasing? (the N impact)

## The mapping

| Event | Candidate identity | Trial treatment | Relationship |
|---|---|---|---|
| `reference` | `trend_following`, 55/20/200, this data, `costs-v1` | **a trial** | new candidate |
| `counterfactual` | the same cell with **`EMA200_ALIGNED_V1` off**, over the rejected setups | **a trial** — a distinct evaluated variant | new candidate |
| `funnel` | identical to `reference` | not a trial | replay (identity reused) |
| `robustness` (EDGELAB) | the reference R series re-scored | not a trial | rescore |
| `robustness` (RELAXED_NON_EDGELAB) | the same series, repo floor | not a trial | rescore |
| `causality` | no parameter cell; A1/A2/A3 attacks | not a trial | diagnostic |
| `diagnosis` | no parameter cell; labels from trades | not a trial | diagnostic |

So a report run produces **two** trial events and five labelled non-trial ones.
How many *identities* that adds to a given ledger is measured, not asserted.

## The EMA counterfactual

- **Actual rule difference.** Identical to the taken population except that
  `EMA200_ALIGNED_V1` is not applied. `funnel.run_funnel` computes
  `hypothetical_r` for every breakout the gate rejected, with the same entry, the
  same stop and the same 20-bar trailing exit.
- **Evaluated population.** The rejected-setup outcomes, kept separate from the
  taken trades. The counts are whatever the evaluation produced — 34 rejected
  and 7 taken on one synthetic fixture, 18 and 5 on another — and the report
  derives them from the run rather than stating a fixed number.
- **Not pooled.** A hypothetical outcome is not a fill: the gate removed the
  candidate, so no position existed. The two populations are disjoint by
  construction, and that is checked by **stable setup identifiers** (the entry
  bar index), not by comparing R values or counts. A setup cannot be both taken
  and rejected, so a shared id count of zero is the property being proved.
- **Trial treatment.** A distinct evaluated variant: the same cell with one rule
  removed is a different cell, and it was evaluated over data. Its identity
  therefore carries `ema_alignment=off` and `population=rejected_setups`; without
  those it would collide with the reference cell and be silently folded into it.
- **Why this differs from the earlier draft.** An earlier version called the
  counterfactual a non-trial and cited policy ambiguity. The policy is not
  ambiguous on this point: `TRIAL_LEDGER.md` records *every* evaluated cell. The
  ambiguity that draft named — whether a counterfactual counts toward the
  Deflated Sharpe's "trials searched" — is real but is a *second-order* question
  about deflation, not a licence to leave an evaluated cell unrecorded.

## Why one row never implies N+1

`Ledger.identity_of()` reconciles a content row to a pre-T-E1 row through an
explicit record in `trial_provenance.jsonl`, matching **both** `data_sha256` and
`cost_model_version`. A reference row whose identity fields match the historical
base cell therefore resolves to the existing legacy trial and adds **nothing**
to N.

That reconciliation only applies when the identity fields actually agree. The
historical base cell is legacy key `ea6f3ff8…` with
`spec_sha256="b1-trend-following-v1"` and only `entry_lookback`, `exit_lookback`
and `ema_period` in `params`. The report therefore records the reference cell
with **exactly those fields**, the same ones `b1_grid.py` and
`backtest_trend.py` use. An earlier draft instead wrote a spec hash and an extra
`recent_n` parameter; that produced a *different* identity for the same
evaluation, which is a defect, not a reconciliation. Report-only metadata
(`recent_n`, the spec digest) belongs in the note, never in the identity.

The historical row is pinned to `data_sha256=a7141e8a…`, while the current file
hashes `85bf3403…`. On the pinned content the reference identity equals the
legacy key exactly; on the current content it is a legitimately new identity.
Which one applies is measured against a copied ledger **and** a copied
provenance file, never asserted.

## What the report does

- Appends the reference cell and the counterfactual cell.
- Prints one `NON_TRIAL: not counted` line per excluded event, naming its
  relationship.
- Section 0 reconciles every evaluated population, reports the number of
  distinct identities actually added (computed from `identity_of()` before the
  append), and records the setup-id disjointness between the counterfactual and
  the taken trades.

Nothing here invents a threshold, a trading rule or a spec.