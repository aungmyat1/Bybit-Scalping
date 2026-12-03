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
