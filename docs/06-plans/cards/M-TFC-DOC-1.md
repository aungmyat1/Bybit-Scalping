# M-TFC-DOC-1: governed trend-family documentation correction

Status: **Maker mission, documentation only. Not research, not trading.**
Role: Maker (DeepSeek). Checker: Codex, one independent round.
Baseline: `9276d2dcb190c686d7c6877485348691f737a054`.

## Authority

Two explicit owner task instructions authorize the scoped documentation edits:

1. the M-TFC-DOC-1 mission instruction (Phase 2 allowlist and R1–R8), and
2. the narrow M-TFC-DOC-1-R1 rework instruction (F1–F7, same seven-path allowlist).

D31 and D35 remain the governing constraints on what may be *claimed* and on what
research/trading authority exists. They are not, by themselves, blanket authority
for these documentation corrections; the two task instructions above are the
authority for the edits themselves. Neither instruction grants research, campaign,
gate or trading authority.

## Rework history

- Round 1: the original batch (R1–R8) was submitted `READY_FOR_CHECKER` and the
  independent review failed items F1–F7.
- Round 2 (R1): narrow rework for F1–F7. F1, F2, F3, F4 and F6 were corrected.
- Round 3 (R2, current): narrow rework of the remaining F5 and F7 issues plus one
  surviving B3 wording correction. Scope is four files:
  `TRIAL_LEDGER.md`, `B3_TREND_CONTINUATION.md`, this card, and the handoff.
  No other document is touched.

Round 3 does **not** claim the whole batch passed independent review. F1 (read-only
M-TFC-0), F2 (causal cost-stage tables), F3 (comparison evidence limits), F4
(completed OD-3 audit) and F6 (reservation accounting) are preserved as submitted
and are not re-edited.

Handoff: [M-TFC-DOC-1_MAKER.md](../../evidence/M-TFC-DOC-1_MAKER.md).

## What this mission is

Correct the trend-family planning and contract documents so they state what the
repository actually supports: D35's scope, what `ledger.py` really does, what
`costs.py` really does, the recorded OD-3 verdict, and the recorded independent
Checker failures. Narrow, auditable, docs only.

## Not authorized

No strategy development, rule change, backtest, grid, parity replay, trial
reservation, campaign run, gate change, MT5 launch, order, commit or push.
No protected performance population may be opened. `DECISIONS.md`, `specs/`,
`src/`, `scripts/`, `tests/` and existing evidence reports are read-only here.

## Write allowlist

1. `docs/04-strategies/TREND_FAMILY_COMPARISON.md`
2. `docs/04-strategies/B1_TREND.md`
3. `docs/04-strategies/B3_TREND_CONTINUATION.md`
4. `docs/03-methodology/TRIAL_LEDGER.md`
5. `docs/06-plans/cards/EDGE_DEV_CARDS.md`
6. `docs/06-plans/cards/M-TFC-DOC-1.md` (this card)
7. `docs/evidence/M-TFC-DOC-1_MAKER.md` (handoff)

Anything else needing a correction is recorded as a follow-up finding, not edited.

## Requirements

Round 1 (R1–R8) is complete as submitted. Round 2 (R1) added F1–F7. Round 3 (R2)
corrects the residual items:

| # | Round-3 correction |
|---|---|
| 1 | `TRIAL_LEDGER.md` Limits section no longer says unproven history is "asserted by record rather than proven by content"; it states that unproven legacy identities retain separate identities whose relationship to later content rows is unknown |
| 2 | B3's "M5 retest-low stops are usually far below 2%" replaced with an evidence-limited statement: M5 was not measured, the cost table fixes required stop widths under stated execution assumptions, and B3 feasibility stays untested until its causal entry/stop contract is settled and an evaluation is separately authorized. Obsolete "the cost-floor stage F0 stays in place" wording aligned to the F0a/F0b split |
| 3 | Handoff execution and current-state claims corrected, including the `scripts/check_docs.py` exception, preserved probe disclosure, removed stale clean-tree and orphan claims, and an explicit split between historical state, committed batch and current working tree |
| 4 | Prior contradiction sweep acknowledged as unreliable (`[regex]::Escape()` combined with `-SimpleMatch`), with correctly executed literal searches reported |
| 5 | Commit `54a1ac3` attribution qualified: hash and changed paths preserved, initiator unverified |

Round-2 rework items, for reference:

| # | Rework requirement (F1–F7) |
|---|---|
| F1 | M-TFC-0 made genuinely read-only: no deliverable requires a repository mutation; future document-writing deliverables moved to a separately labelled future scope |
| F2 | B3's original Adaptation and Funnel tables corrected in place so they agree with the causal-cost discussion; fill semantics marked unresolved; boundary wording made exact |
| F3 | Unsupported evidence claims removed: no synthetic significance, no universal M5-vs-M15 stop-width claim; conditional inference only |
| F4 | All remaining OD-3 passages reconciled: audit complete, verdict recorded, next work is population establishment |
| F5 | Remaining ledger inaccuracies corrected; refreshed current totals removed; unproven-identity wording corrected |
| F6 | Reservation-accounting contradictions resolved: slot consumed at reservation, separate from evaluated-identity accounting |
| F7 | Card and handoff made accurate: authority, execution history, scope checks, validation |

Round 1 requirements, for reference:

| # | Requirement |
|---|---|
| R1 | D35 authority stated as planning only; "active campaign" replaced by a planned allocation that reserves nothing |
| R2 | Trial-ledger document matches `ledger.py`: legacy vs content identity, provenance reconciliation, dedup, replay suppression, distinct counts vs rows, missing Sharpe, identity count vs independent samples |
| R3 | Child-slot registry documented as a **proposal**, separate from the ledger, with reservation/evaluation/validity/Sharpe-completeness kept distinct |
| R4 | B3 cost contract split into preliminary screening, definitive executable check and aggregate V0; boundary inconsistency recorded, not resolved in code |
| R5 | Synthetic arithmetic and cost tables preserved and labelled non-evidential |
| R6 | OD-3 verdict `NO_PROTECTED_VERIFICATION_POPULATION_ESTABLISHED` reflected as a finding already made, not a pending audit |
| R7 | C-1 failure preserved; Rework 3 Maker evidence named as Maker evidence; no self-awarded PASS; stale D30 provenance wording corrected; B1's "D3 records 87.1%" corrected |
| R8 | M-TFC-0 defined as read-only review; prerequisite order stated; documentation does not satisfy any gate |

## Established during round 1 and not to be undone

- No ledger-probe or cost-function execution in this rework. Source is read as text.
- No refreshed ledger totals in product documents. The round-1 probe-based figures
  are removed from `TRIAL_LEDGER.md`.
- The round 1 execution history is recorded truthfully in the handoff, including the
  read-only probes that were run.

## Validation

`python scripts/check_docs.py` only. No test suite, no ledger probe, no cost probe,
no strategy script. Read-only Git inspection for the changed-path inventory.
Targeted text searches for cross-section contradictions, not only link checks.
A docs check is not evidence of strategy correctness.

Maker disposition is `READY_FOR_CHECKER`, `PARTIAL` or `BLOCKED`; never PASS.

Maker work for the Checker, not a PASS.