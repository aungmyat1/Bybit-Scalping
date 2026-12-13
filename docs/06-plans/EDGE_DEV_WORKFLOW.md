# Edge development workflow (revision 2; scoped work authorized by D31)

Status: **revision 2, reviewed 2026-12-03. D31 explicitly authorizes C-1, DS-1
including the latest Checker fixes, the exposure audit and DS-2 tooling only.
OD-5 waits until a protected verification population exists.** D30's historical
approval quote remains unverified; current listed work uses D31 instead. See
[DECISIONS.md](../01-charter/DECISIONS.md#d30-approval-provenance-clarification-2026-12-03).
No technical review is substituted for owner acceptance. It extends
[PROFIT_FIRST_PLAN.md](./PROFIT_FIRST_PLAN.md) and [OBJECTIVE.md](../01-charter/OBJECTIVE.md)
and replaces neither. Recommendations, passing tests and Checker verdicts are **not**
owner approval. An authorization record must be supported by the owner's actual
instruction; the existence of a row alone does not prove it. Work authorized by
earlier decisions remains separate. Cards and amendment text:
[cards/EDGE_DEV_CARDS.md](./cards/EDGE_DEV_CARDS.md).
Method source: EdgeLab governance as ported in
[EDGELAB_PORT.md](../03-methodology/EDGELAB_PORT.md) §1, §5, §6. The current ag-edgelab
source (`optimization/funnel_optimizer.py`, `analytics/diagnostic.py`) was **not**
re-read for this revision. Card AM-4 requires the Maker to check it before writing
the diagnostics code. Older gap tables are not assumed to describe it.

No process guarantees that an idea has an edge. `NO_EDGE` and `INSUFFICIENT_EVIDENCE`
are valid outcomes.

## 1. Workspace and authority (inspected 2026-12-03)

HEAD `e37db77`. The three previously unmerged paths (`DECISIONS.md`,
`DEEPSEEK_REWORK_T-E1-E4.md`, `CHECK_TE1_TE4.md`) are now staged without unmerged
index entries. No commit is implied. D30 is present in the working decision log;
its approval provenance is distinguished from the verified Git state above.
The restored `CODEX_CHECK_T-E1-E4.md` must be explicitly included in any eventual
commit. Historical reconciliation text is retained as R-1 in §10.

## 2. Capability status

Labels: VERIFIED (a Checker verdict exists for the current tree), UNVERIFIED (Maker work
with no verdict), PROPOSED, BLOCKED, ENGINEERING_ONLY.

| Capability | Status | Evidence |
|---|---|---|
| D25-D30 decision text / merge | text present; Git conflicts resolved; D30 approval provenance UNVERIFIED | DECISIONS.md clarification; `git ls-files -u` |
| Result identity, warm-up, folds (T-E2) | VERIFIED for the round-2 tree only; must be re-confirmed after rework 2 | [CHECK_TE1_TE4.md](../evidence/CHECK_TE1_TE4.md) round 2, check 1 |
| Trial identity, provenance (T-E1) | C-1 round 3: provenance/readers PASS; redundant proven replay rows FAIL check 5 | [CHECK_TE1_TE4.md](../evidence/CHECK_TE1_TE4.md) round 3 |
| Run cache, search accounting (T-E3) | C-1 round 3 FAIL checks 8/9: cached BTC walk-forward 180 pooled trades vs 125 fresh; report cache ignored. Actual five-cell ledger view retains 27 identities, but prints a misleading warning | CHECK_TE1_TE4 round 3; [VALIDATION_EFFICIENCY.md](./VALIDATION_EFFICIENCY.md) T-E3 row |
| B1 EA parity (T-X7b) | FAIL in latest Codex source review; ENGINEERING_ONLY, not compiled | oldest-first channel indexing, final-bar export, history-origin and execution-result blockers; DS-1 rework below |
| Monte Carlo on Tester deals (T-X8) | implemented but FAIL in latest Codex review | wrong/extra stop records accepted; partial-exit probe expected 0R but returned -1R; DS-1 rework below |
| Funnel metrics (renamed T-E9, §5) | UNVERIFIED, partial | `funnel_config_v1.json`; unstaged `funnel.py` diff |
| Fast-vs-detailed parity (T-E5) | planned; obligation retained | VALIDATION_EFFICIENCY T-E5 row |
| Funnel population reconciliation (T-G3) | PROPOSED | none |
| Contract, lineage, comparison, manifest (T-G1, G2, G4, G5) | PROPOSED | none |
| Verification-run controls (T-X9a-d) | PROPOSED | none |
| Exposure ledger, independent parity, verdicts (T-V1, T-V2, T-V4) | planned | [ROADMAP.md](./ROADMAP.md) |
| Unused verification population for B1 | BLOCKED; D31 local exposure audit complete, no population established | [OD3_EXPOSURE_AUDIT.md](./OD3_EXPOSURE_AUDIT.md); OD-5 remains deferred |

## 3. Search-history accounting

Rules (from T-E3 and D27; this section adds nothing new):

- **A view keeps the full count.** A subset, filter or cache-served part of the known
  27-cell B1 search is a view of that search. Its deflation count stays 27 and its
  dispersion inputs come from the full search.
- **A separate smaller search** exists only as a declared campaign. It needs its own
  contract, its own selection history and its own trial records.
- Search effort is never reset by filtering, cache hits, renamed or re-hosted datasets,
  child chains, or by reporting only successful variants.
- **Legacy reconciliation needs proof.** A legacy row is aliased only through a
  provenance record that proves its data sha256 and cost version. Different data or
  costs remain distinct trials. Every statistical reader uses one identity policy. A
  legacy row without proof is listed as unproven, never inferred.
- **Missing Sharpe values.** Sharpe-count equality holds only for fixtures where every
  trial has a Sharpe. Legacy rows without a Sharpe are reported as a separate count
  (`trials_without_sharpe`). They are never fabricated or dropped to make counts match.

Rework 2 FIX 2d says "search size equals the cells actually run". That contradicts
T-E3 for views. The correction is amendment AM-1.

## 4. Data exposure, and readiness for development vs verification

"Never scored in the ledger" does not mean "unused". An exposure audit records, for
each dataset and period:

1. any previous inspection, chart review or replay, by anyone;
2. use in choosing a rule or parameter, including in diagnosis;
3. use by related campaigns or in imported evidence (EdgeLab, mt5-1144985);
4. overlap of instruments and familiar market periods (another broker's BTC for the
   same dates is the same market path);
5. its relation to the freeze time and to the claim the evidence is meant to support.

D0 admission shows a dataset is **suitable**. It does not show it is **independent**.
A new broker or a new filename does not create fresh evidence.

| Readiness | Requires | Current state |
|---|---|---|
| A. Development / tooling | tooling cards approved; exposed DEVELOPMENT data admitted; a contract approved for any economic experiment | tooling partly authorised (§6); no contract |
| B. Verification | plan and protect evidence as early as possible; before verification is authorized, demonstrate it was not used to develop or select the candidate, pass the exposure audit and register it UNSEEN in T-V1; keep a final holdout if policy requires one | **BLOCKED**: none exists for B1 (D23) |

Missing unused evidence blocks verification only. It does not block tooling or
authorised development. The D16 forward study belongs to frozen B1. A new child does
not inherit it automatically. Each child needs its own freeze-time and exposure check
before verification. This readiness wording is the recommended revision. D30's
stronger recorded condition (population protected before any new child development)
has not been amended here; an authenticated owner decision is required to change it.
before any forward data can count for it.

## 5. Diagnostics, ablation and comparison

| Kind | Meaning | Allowed claim |
|---|---|---|
| Descriptive reference comparison | PASS vs FAIL outcomes under a declared, comparable observation policy (e.g. the same fixed-horizon reference exit for both sides) | association only. Kept separate from actual trades and net profit. Where an outcome is missing it is shown as unavailable; rejected setups never get invented trades |
| Rule-removal ablation | replay with one rule removed, recorded as a trial | **ablation improvement** or worsening. Not proof of causation |
| Parent/child strategy comparison | full executable replay of both | development comparison (below) |

A fast table comparison is valid only when the change is semantically equivalent.
Anything that changes entries, stops, exits, rule dependencies, position occupancy or
trade sequencing needs a full replay.

**Same population** means the same eligible-opportunity universe, the same dates and the
same declared execution assumptions. It does **not** mean the same executed trades.
A comparison records:
- common, added, removed and displaced trades, matched by opportunity id and time
  (never by ordinal position);
- aligned chronological equity;
- net expectancy R, total R, max drawdown R and exposure time;
- concentration (top-trade share) and uncertainty (block method, T-V5);
- the predefined period and regime results (T-V3);
- the complete experiment history.

A child is never retained because one development metric improved. The retain rule and
its thresholds live in `promotion_policy_v1.json` and stay PROPOSED until an owner
decision records them.

**Principle (D33).** AI may explain reports and propose hypotheses. Every statistic, gate
result and verdict comes from deterministic code with a recorded identity. An AI-proposed
variant is a ledger trial like any other.

## 6. Authorization matrix

| Activity | Existing decision | Permitted scope | Pending decision | Next action |
|---|---|---|---|---|
| T-E1-E4 rework, Codex recheck | D26, D27 | identity, cache, report-only; no ledger rewrite | none | C-1 (with AM-1) |
| T-X7b EA, parity | D28, D29 | B1 rules locked; inputs 55/20/200 grid; no MT5 launch by the Maker | none | in DS-1 / C-2 |
| T-X8 Monte Carlo script | D29 (B1_MT5_FUNNEL F7, in plan) | script on Tester exports | none | DS-1 |
| F0-F7 Tester runs | D28, D29 | VT BTCUSD, H4, real ticks, 27 cells, ENGINEERING_ONLY; starts after a Codex parity PASS **and** the owner's go-ahead (D28) | owner go-ahead at run time | after C-2 |
| F2 OHLC modelling | none (D29 says real ticks) | not permitted | OD-2 only if wanted | none |
| F8 other symbols | none | not permitted (HELD) | OD-2 | none |
| T-E9 funnel metrics (descriptive part) | D31 | descriptive tooling only; no campaign | none for tooling | DS-2 after C-1/C-2 |
| Rule-removal ablations (any data) | outside D31's tooling-only permission | no experiment authorized by an ENGINEERING_ONLY label | a named contract and OD-5 authorization | none |
| T-G1-G5, T-X9 tooling | D31 | synthetic tooling only | none for tooling | DS-2 after C-1/C-2 |
| T-G4/T-G5 demonstration on D29 cells | outside D31's tooling-only permission | not permitted | separate explicit authorization | none |
| Economic B1 child (e.g. EDGELAB_PORT §5) | none | not permitted | OD-5 (contract) | none |
| Historical verification | none | BLOCKED | OD-3 | none |

Checker PASS states that work meets its acceptance criteria. It grants no permission.
D28 and D29 cover B1 on VT BTCUSD only. They do not cover other rules, symbols or
campaigns.

## 7. Workflow

```mermaid
flowchart TD
  subgraph A["Track A: infrastructure (ENGINEERING; D26-D29)"]
    A1["C-1 ledger identity + search accounting"] --> A2["DS-1: T-X7b parity, T-X8"]
    A2 --> A3["C-2"] --> A4["F0-F7 on VT BTCUSD, real ticks<br/>owner go-ahead; ENGINEERING_ONLY"]
  end
  subgraph G["Gate: owner decisions"]
    O4["Tooling authorized by D31"] --> O5["OD-5 contract incl. budget, stop rule,<br/>promotion policy, dev data<br/>waits for protected verification population"]
    O3["Plan and protect verification evidence early<br/>prove no development/selection use before verification"]
  end
  subgraph B["Track B: development (exposed DEV data allowed)"]
    B1["Baseline funnel + reconciliation"] --> B2["Diagnose (descriptive)"]
    B2 --> B3["Declared child / ablation<br/>new identity + ancestry"] --> B4["Full replay, same population"]
    B4 --> B5["Parent/child comparison"]
    B5 -->|RETAIN / REJECT, all trials kept| B2
    B5 -->|budget or stop rule reached| B6["Promotion gate"]
  end
  O4 --> B1
  O5 --> B3
  B6 -->|fails| D1["DEV_REJECTED (no final verdict)"]
  B6 -->|qualifies| F["FREEZE: manifest"]
  F --> X9a["T-X9a pre-run authorisation"]
  O3 --> X9a
  X9a --> X9b["T-X9b capture: immutable files, exposure recorded on access"]
  X9b --> X9c["T-X9c post-run validation"]
  X9c -->|invalid| INV["RUN_INVALID: data stays EXPOSED"]
  X9c --> X9d["T-X9d verdict eligibility + independent recompute (T-V2, T-V4)"]
  X9d --> V["EDGE_VERIFIED | NO_EDGE | INSUFFICIENT_EVIDENCE"]
```

## 8. Status vocabularies

These two sets of labels are kept apart.

**Development lifecycle** (per candidate):
`DRAFT`, `RUNNING`, `RETAIN`, `REJECT`, `DEV_QUALIFIED`, `DEV_REJECTED`, `FROZEN`,
`BLOCKED`, `RUN_INVALID`.

**Final evidence verdict** (per frozen candidate, issued by the Checker from
verification evidence only):

| Verdict | Evidence required |
|---|---|
| `EDGE_VERIFIED` | all mandatory checks pass on the protected verification population for the stated scope. This includes costs, uncertainty, deflation for full search effort, dependence, stability, concentration, regime, provenance and independent-implementation agreement |
| `NO_EDGE` | valid, complete verification evidence that is coherently negative |
| `INSUFFICIENT_EVIDENCE` | verification evidence that is missing, invalid, too small or inconsistent, or a mandatory check that cannot be run |

A failed promotion gate is `DEV_REJECTED` and **never** becomes `NO_EDGE`. Historical
verification and prospective Demo qualification (D16) stay separate claims. No result
leads to capital deployment.

## 9. Simulation modes

- MT5 engineering runs use real ticks only, as D29 records. There is no OHLC exception.
- Any additional run needs an explicit purpose, a recorded identity and authority.
- Other-symbol runs (F8) stay HELD.
- MT5 Forward is historical testing on later history from the same seen period.
- Faster playback saves time. It adds no data and no independence.

## 10. Reconciliation and owner decisions

**R-1 historical merge reconciliation (Git resolution now observed; approval
provenance is separate):**
1. DECISIONS.md: compare the working copy with stage 3 (`git show :3:`). The working copy
   adds D29 on top of the incoming D25-D28. If the owner confirms D29 is theirs, keep the
   working copy.
2. Both DU files are Checker and Maker history. Keep the incoming versions and do not
   delete them.
3. Restore `docs/06-plans/cards/CODEX_CHECK_T-E1-E4.md` from the branch that created it
   (it is not in HEAD). If it cannot be found, record that it is missing. Either way,
   the history in the existing evidence is not edited.

| ID | Choice | Recommendation |
|---|---|---|
| OD-1 | Confirm R-1, including that D29 is the owner's | confirm |
| OD-2 | Any OHLC-modelled run or other-symbol run (F8) | no for now |
| OD-3 | Name and protect a verification population after an exposure audit, or accept that a new child has no historical verification path | run the audit before choosing; if no data passes, verification is BLOCKED and that is recorded |
| OD-4 | Authorise tooling: T-E9 descriptive metrics, T-G1-G5, T-X9 | authorise as tooling only, no campaign |
| OD-5 | Approve a first research contract (hypothesis, allowed experiments, budget, stop and selection rule, promotion policy, development data) | D31: deferred until a protected verification population exists, not merely until the audit is answered |

D30 records historical choices whose quoted approval remains unverified. This
table retains the original decision questions, not five still-pending approvals.
D31 now independently authorizes the listed C-1, DS-1, exposure audit and tooling
work, so historical D30 provenance is not a blocker for those steps and no
duplicate OD-4 approval is needed. No real campaign, ablation or demonstration
is authorized by D31's tooling-only wording.

## 11. Next actions

1. Preserve the observed R-1 Git resolution and historical D30 clarification;
   use D31 for the now-authorized next steps. Include the restored Checker
   prompt in any eventual commit.
2. Codex C-1 with original requirements/AM-1: completed, FAIL checks 5/8/9. Maker
   rework is required under the existing identity/cache card before acceptance;
   the Checker did not fix the implementation. See the round-3 report.
3. DeepSeek: DS-1 fixes for the latest T-X7b/T-X8 Checker failures, then Codex C-2.
   Passing existing tests alone does not clear the findings.
4. Owner: go-ahead for F0-F7 under D28/D29. Authorised scope; timing is the owner's.
5. DeepSeek DS-2 under D31 (synthetic tooling only, after C-1/C-2), followed by
   Codex C-3. No additional OD-4 approval is needed.
6. The D31-authorized local OD-3 audit is complete; no protected population was
   established. OD-5 remains deferred. Establishing/admitting/registering a
   population is separate from recording the audit.
7. Development experiments, promotion, freeze.
8. Verification readiness (T-X9a). It starts only if OD-3 produced a protected
   population.
