# Edge status: mapping this repo onto the ag-edgelab vocabulary

Status: official. Adopted 2026-12-02.

Source: `aungmyat1/ag-edgelab`, `config/governance/edge_status_vocabulary.json`
(record version `CONSOLIDATION_R1_EDGE_STATUS_VOCABULARY_V1`). The owner's own
repository, so the vocabulary is reused rather than reinvented.

## Why this exists

This repo and ag-edgelab were built independently and both answer the same
question: does a strategy have an edge? They use different words for the same
states, and that is a defect. A reader who sees "not approved" here and
`INSUFFICIENT_EVIDENCE` there cannot tell whether the two agree.

This document is the translation. It does not change any verdict; it makes the
existing verdicts legible in both vocabularies.

## The two axes

ag-edgelab separates two things this repo had been collapsing into one word:

| Axis | Values | What it answers |
|---|---|---|
| `edge_status` | `UNVERIFIED`, `INSUFFICIENT_EVIDENCE`, `NO_EDGE`, `EDGE_VERIFIED` | Is there an edge? |
| `verification_lifecycle` | `RESEARCH_CANDIDATE`, `DEV_SCREENED`, `DEV_REJECTED`, `FROZEN_FOR_OOS`, `OOS_REJECTED`, `VERIFICATION_FAILED`, `EDGE_VERIFIED`, `ARCHIVED` | How far did verification get? |

The vocabulary's own rule is that these are **independent**: a candidate can be
`INSUFFICIENT_EVIDENCE` at a late stage, or `NO_EDGE` at an early one. Collapsing
them loses the distinction between "we looked and found nothing" and "we could
not look properly".

## Mapping

| This repo | ag-edgelab `edge_status` | ag-edgelab `verification_lifecycle` |
|---|---|---|
| No spec, no run | `UNVERIFIED` | `RESEARCH_CANDIDATE` |
| V0-V3 run, V2 fails | `INSUFFICIENT_EVIDENCE` | `DEV_SCREENED` |
| V0 fails (cost binds) | `NO_EDGE` | `DEV_REJECTED` |
| V4 fails | `NO_EDGE` | `DEV_REJECTED` |
| V0-V6 pass, no forward run | `INSUFFICIENT_EVIDENCE` | `FROZEN_FOR_OOS` |
| V7 forward run fails | `NO_EDGE` | `OOS_REJECTED` |
| V0-V7 pass, owner adopts | `EDGE_VERIFIED` | `EDGE_VERIFIED` |
| Retired after testing | `NO_EDGE` | `ARCHIVED` |

Two mappings deserve a note because they are not obvious:

- **V2 failing is `INSUFFICIENT_EVIDENCE`, not `NO_EDGE`.** A deflation failure
  says the result cannot be distinguished from a search artefact at this sample
  size. That is a statement about the evidence, not about the market. Calling it
  `NO_EDGE` would claim more than was measured.
- **V0 failing is `NO_EDGE`.** Cost exceeding the risk unit is a structural
  fact about the venue and the stop width, not a sampling problem. No amount of
  further data changes it. That is a genuine negative.

## Current candidates

| Candidate | `edge_status` | `verification_lifecycle` | Basis |
|---|---|---|---|
| B1 H4 trend following | `INSUFFICIENT_EVIDENCE` | `DEV_SCREENED` | V0, V1, V3, V4, PBO pass; V2 fails narrowly (94.6% / 82.2% / 94.8% vs 95%); V5-V7 not run |
| Method A scalping (opening-range fade) | `NO_EDGE` | `ARCHIVED` | V0 fails at M15 and H1; negative net at H4 where V0 passes |
| B2 H1 compression breakout | `UNVERIFIED` | `RESEARCH_CANDIDATE` | Not run |
| Funding carry | `UNVERIFIED` | `RESEARCH_CANDIDATE` | Not run |

## What this mapping does not do

- It does not upgrade B1. `INSUFFICIENT_EVIDENCE` is not a pass, and the
  vocabulary is explicit that `EDGE_VERIFIED` for an economic claim requires
  friction authority — measured costs, not modelled ones. This repo has 20
  measured fills against a 50-fill floor, so friction authority is incomplete.
- It does not import ag-edgelab's code. The two systems share a vocabulary, not
  an implementation. Where ag-edgelab has a mechanism this repo lacks — the
  one-shot holdout receipt, the append-only candidate ledger — that is recorded
  as a gap, not silently adopted.
- It does not change the Demo-only restriction or authorise live trading.

## Gaps this mapping exposes

| Gap | ag-edgelab has | This repo has | Consequence |
|---|---|---|---|
| Friction authority | `friction_authority_gap.json` declares what is missing and refuses until filled | 20 measured fills, floor is 50 | `EDGE_VERIFIED` is unreachable for an economic claim until the floor is met |
| One-shot holdout | A holdout that can be opened exactly once, after a durable receipt | `walkforward.holdout_digest` pins a digest but nothing prevents a second open | A holdout could be re-read, which is the failure `Hard to Fool` documents |
| Candidate ledger | Append-only, hash-pinned, includes rejected candidates | `docs/trials.jsonl`, append-only, now tracked | Close, but no verdict field per candidate |
| Independent parity | Required before `EDGE_VERIFIED` | Not built | A second implementation of B1 has not been run |

The first and third are cheap to close. The second is the one that matters most,
because it is the mechanism that stops a failed candidate being quietly retried.
