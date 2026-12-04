# Professional strategy-development SOP: mapping to this project

Status: **reference only.** It adds no gate, no threshold and no authority.

Source: an owner-supplied external review, "Professional Trading Strategy
Development SOP vs. Your Bybit-Scalping Project", checked against the
repository on 2026-12-03. The review's stages G0 to G7 are its own labels. They
do not replace V0 to V7 ([GATES.md](GATES.md)) or the phases in
[STATUS.md](../STATUS.md).

## 1. The review's claims, checked

| Claim | Check |
|---|---|
| B1 BTCUSDT +0.221R per trade, fails V2 | Correct: 149 trades, base cell 55/20/200 ([B1_TREND.md](../04-strategies/B1_TREND.md)); V2 fails on deflation (D3) |
| C-1 parity outstanding | Correct: C-1 latest independent verdict is **FAIL** criterion 9 (48/81 cells). A Maker repair now exists (commit `9276d2d`, [REWORK3_GRID_PARITY.md](../evidence/REWORK3_GRID_PARITY.md)) and awaits independent C-1 round 3; repair presence does not supersede the FAIL. |
| No protected verification population | Correct (OD-3 open, D30) |
| Trial reservation registry not implemented | Correct; D35 defines the accounting, there is no code for it yet |
| Funnel diagnosis needed | Partly done already: [B1_EDGELAB_DIAGNOSIS.md](../evidence/B1_EDGELAB_DIAGNOSIS.md) is a report-only B1 funnel whose trades match the backtest (149 vs 149) |
| Role separation | Already in place ([ROLES.md](../01-charter/ROLES.md)): owner, Claude as planner, DeepSeek as Maker, Codex as Checker. The review's "statistical verifier" is the Checker plus deterministic `gates.py`. Its "execution/risk controller" is the code-enforced `CONFIRM` gate plus owner-managed risk. |
| Portfolio risk: sizing, leverage, loss ceilings | Owner-managed; not a research requirement here |

## 2. Review stages mapped to existing artefacts

| Review stage | Existing control | Gap |
|---|---|---|
| G0 hypothesis | Strategy pages in `docs/04-strategies/` | No standard falsifiable template, so one is added in §4 |
| G1 data and cost feasibility | Manifests, `costs-v1`, V0, [SCALPING_CLOSURE.md](../04-strategies/SCALPING_CLOSURE.md) | Fill calibration against real Demo fills |
| G2 frozen causal strategy | `specs/*.json` + sha256, T-L1 look-ahead check (D32) | B3 contract incomplete |
| G3 funnel diagnosis | `edgelab/funnel.py`, B1 diagnosis, [FUNNELIZATION_SAMPLE.md](FUNNELIZATION_SAMPLE.md) | Standard event and rejection schema (M-TFC-0 item 4) |
| G4 controlled optimization | Trial ledger, V2 DSR, D35 budget | Reservation registry; C-1 must pass first |
| G5 independent verification | T-X9, T-V2, T-V4, Codex Checker | OD-3 population |
| G6 Demo execution validation | P7 R1 qualification (10 fault-free sessions), R2 conformance | Not yet run |
| G7 monitoring and retirement | Demo and research monitoring (alerts, signal log, coverage, retirement rules D14-D16) in scope; live deployment out of scope | Operational coverage and lifecycle evidence |

## 3. Priorities, ordered against current blockers

1. **Close C-1** (critical path). FD-1a and every grid or replay result wait on
   engine parity.
2. **OD-3 protected population.** Without it nothing can be verified.
3. **Standard hypothesis template (§4) and funnel event schema.** M-TFC-0 may
   only review and propose these in its report; drafting files needs separate
   authority.
4. **B1/B3 calendar-time comparison.** Defined in
   [TREND_FAMILY_COMPARISON.md](../04-strategies/TREND_FAMILY_COMPARISON.md) §7.
5. **Shadow execution check.** The P7 sessions on Demo cover order feasibility
   without depending on a strategy.

Agreed with the review: do not speed up the optimizer just to produce more
candidates.

## 4. Strategy hypothesis template (for G0)

Every new strategy page fills this in before any run. Variants are recorded
as trials.

| Field | Content |
|---|---|
| Mechanism | Why the edge should exist (behaviour, structure, flow), in one or two sentences |
| Prediction | What the data should show if the mechanism holds (sign, rough size, where) |
| Falsifier | The result that would reject it, fixed in advance |
| Market condition | The opportunity window and pair basket, defined causally |
| Rules | Entry, stop, target, expiry and invalidation, each known at signal time |
| Engine | Fill model, cost model version, funding treatment |
| Cost viability | Minimum stop against the V0 cost floor for the chosen execution mode |
| Data | Datasets and periods; which periods are development and which are protected |
| Budget | Child-trial slots (D35) and the stop rule |
| Kill criteria | When the family is retired (e.g. baseline ≤ 0 net → `DEV_REJECTED`) |

Implementation prompts for these priorities: [DEEPSEEK_SOP_IMPLEMENT_PROMPT.md](../06-plans/cards/DEEPSEEK_SOP_IMPLEMENT_PROMPT.md).

## 5. Implementation flow (adapted from an owner-supplied flowchart, 2026-12-03)

The source proposed phases 1-9, running from governance to controlled
deployment. Its labels clash with the STATUS phases P0-P8, so they are not
adopted as names. The adapted flow below has three parallel tracks. Passing a
step authorizes nothing further; each arrow needs its own authority.

```mermaid
flowchart TD
  subgraph E["Engineering (now)"]
    C1["C-1 round 3: grid parity"] --> C2["DS-1 → C-2"] --> C3["DS-2 → C-3"]
    C1 --> FD["FD-1a synthetic tooling (D34)"]
    I1["T-I1 B1 adapter, T-T1c journal (need owner go)"]
    I7["T-I7..I9 accounting, V2 stress, dataset id (need owner go)"]
  end
  subgraph O["Operations (parallel, the only hard gate)"]
    I1 --> P7["P7 R1: 10 fault-free Demo sessions"]
  end
  subgraph R["Research (blocked)"]
    K["Contracts: B3, EMA draft (D35)"] --> X3["OD-3 protected population"]
    X3 --> X5["OD-5 campaign approval"]
    C3 --> X5
    X5 --> DEV["Funnel diagnosis → budgeted children → full replay"]
    DEV -->|fails| DR["DEV_REJECTED (never NO_EDGE)"]
    DEV -->|qualifies| FZ["Freeze"] --> VF["One verification pass, independent Checker"]
    VF --> V["EDGE_VERIFIED / NO_EDGE / INSUFFICIENT_EVIDENCE"]
  end
  V -->|verified + owner decision| DF["Demo forward test, owner CONFIRM per ticket"]
  P7 --> DF
```

Corrections to the source:

| Source item | Here |
|---|---|
| Phase 9 "controlled deployment" (live) | Not in scope. Live trading is not authorized (OBJECTIVE). The flow ends at the Demo forward test. |
| P7 R1 and integration fixes missing | Added as a parallel operations track. R1 is the only hard gate, and T-I1 must land before B1 can run in sessions. |
| "Data/research custodian" role | No such role. Data admission and exposure evidence come from the Maker; the Checker verifies; the owner decides OD-3 ([ROLES.md](../01-charter/ROLES.md)). |
| "AI researcher" role | Hypotheses come from the Maker or the planner as proposals. Each evaluated one is a ledger trial (D33 item 2). |
| "Operational risk: loss limits" | Owner-managed. |
| Timeline (days to weeks) | Not adopted. No dates are committed. |
| Watch-only AIFO funnel dashboard | D33 item 3: held until C-1 passes; needs its own card. |
| Failure at the development gates | `DEV_REJECTED`; `NO_EDGE` only from complete verification evidence. |

## 6. Architecture (adapted from an owner-supplied design, 2026-12-03)

The system has two logical planes. The only link between them is an
owner-approved frozen release.

- **Research plane.** Data and evidence, strategy engines, the backtest engine
  with `costs-v1`, funnel diagnostics, report-only AI proposals, the trial
  ledger, gates V0 to V7, and verification. It holds no credentials and has no
  order interface.
- **Execution plane (Demo only).** Read-only scan and signal, owner `CONFIRM`,
  the Demo-only order path, submit and journal, reconciliation, and monitoring.

Checked against the code:
- **Gate wiring.** `evaluate_all` only judges the gates it is given, and
  `backtest_trend.py` passes V0 to V5 (GATES.md line 20). So "adopted" is not
  "V0 to V7 passed".
- **Cost stress.** The V2 cost-stress gap is T-I8.

Open boundary defects: T-I1 (runner), T-T1c/d/e (submit), and T-I6 (an import
boundary test, proposed).

Not adopted:
- extra roles (data custodian, risk Checker);
- separate machines or cloud environments (logical separation comes first);
- live deployment.

The status of each layer is shown on the strategy development plan page.
