# T-D1 — Project overview document (Maker: DeepSeek)

Role: Maker ([ROLES.md](../../01-charter/ROLES.md)). Checker afterwards: Codex.
Follow [AGENTS.md](../../../AGENTS.md) and [TOKEN_POLICY.md](../../05-operations/TOKEN_POLICY.md).
Docs only. No code, no orders, no `.env`, no network.

## Goal

Write one owner-facing overview, `docs/PROJECT_OVERVIEW.md`, that answers on one
page: what the objective is, what result is expected, what exists today, what is
still required, the implementation plan with **minimum time frames**, and one
flowchart showing the path. Every statement must point to its source document.
It summarises; it does not create new decisions, thresholds or scope.

## Read first (sources of truth, in this order)

1. `docs/01-charter/OBJECTIVE.md` — aim, evidence tiers, definition of done (§7)
2. `docs/01-charter/DECISIONS.md` — D1–D28 (D14–D17 thresholds and start rules, D23 no holdout, D24 confirm route, D28 MT5 mission)
3. `docs/STATUS.md` — generated live status (read only; never hand-edit)
4. `docs/06-plans/ROADMAP.md` — card states; line "ORDER" gives the execution order
5. `docs/06-plans/PROFIT_FIRST_PLAN.md` — Tracks A–D and time-to-read estimates
6. `docs/06-plans/B1_FORWARD_PREREGISTRATION.md`, `docs/06-plans/NEXT_STAGE_PLAN.md`
7. `docs/evidence/CHECK_TE1_TE4.md` — latest Checker verdict (T-E1..E4 FAIL round 2)

If two sources disagree, report the conflict in the "Open conflicts" section;
do not pick a winner. `DECISIONS.md` outranks plans; plans outrank STATUS.md.

## Required sections of `docs/PROJECT_OVERVIEW.md`

1. **Objective** — 3–5 lines, quoted or paraphrased from OBJECTIVE §1, with the Demo-only and "no strategy approved" banner.
2. **Expected result** — the result table from OBJECTIVE §1 and tiers R1/R2/R3/P (§2), and the definition of done (§7).
3. **Live status (as of the date you write it)** — what exists, what is in progress, what failed. Show the Git HEAD and test count from STATUS.md. State B1 is INSUFFICIENT_EVIDENCE and fails V2. Note that STATUS phase "DONE" means files exist, not that a gate passed.
4. **Requirements to reach the objective** — table: requirement | why | card | state | blocked by. At minimum: repo repair (DECISIONS conflict, broken links), T-E1..E4 rework → PASS, T-S1/S2/S3, D16 dry run and external hash anchor, T-T1b, T-T1e, T-V7, T-V6, T-B1-S2, T-V3, T-V5, Track B fills (50 measured), Track C funding carry, Track D independent B1 check, R1/R2/R3, owner memo.
5. **Implementation plan with minimum time frames** — table: step | track | depends on | minimum duration | earliest finish (from today) | source of the estimate. Rules:
   - Use only durations stated in the sources, or mechanically implied by them (e.g. 18 H4 bars = 3 days; 20 trades at the stated entry rate). Show the arithmetic.
   - Where no source gives a duration, write `not estimated` — do not invent one.
   - Include these known anchors: D16 dry run 3 days; carry first read 4–8 weeks (if Demo supports a spot leg); B1 first forward read 6–12 months; D14 cap 24 months + one 12-month automatic extension; B1 trade rate (about 70 pooled entries/yr across BTC/ETH/SOL; BTC-only rate from the backtest — 149 trades over the data span).
   - Give a **critical path** line: the shortest calendar route to the definition of done and its minimum total, plus the realistic range.
6. **Flowchart** — one Mermaid `flowchart TD` (see below).
7. **Open conflicts and doc defects** — anything inconsistent you found, with file:line.
8. **Sources** — linked list of every doc used.

## Flowchart requirements

- Start node: current state. End node: owner memo (continue / extend / retire).
- Parallel tracks after repo repair: A forward collection (critical path), execution controls, B cost truth, C funding carry, D profit reporting / independent check.
- D16 start checks → forward B1 paper study → D15 checkpoint decision with the three fixed outcomes (retire ≤ −0.25R / extend −0.25R to +0.10R, once to 40 / continue ≥ +0.10R).
- D24 gate: strategy `confirm --submit` opens only after edge validation.
- Put the minimum duration in each node label where a source gives one (e.g. "3 days", "6–12 months").
- Do not show anything outside Demo. Moving beyond Demo is not a node.
- Must render on GitHub (no HTML except `<br/>`; quote labels containing `( ) : ≥`).

A starting draft the Planner checked against the docs is below. Correct it if the sources say otherwise, and add durations.

```mermaid
flowchart TD
    A["CURRENT: Demo plumbing built<br/>B1 INSUFFICIENT_EVIDENCE (fails V2)"]
    A --> B["Repair checkout<br/>DECISIONS conflict, broken links,<br/>T-E1..E4 rework → Codex PASS"]
    B --> S["Track A: T-S1 refresh, T-S2 schedule, T-S3 alerts"]
    B --> X["Execution controls: T-T1b, T-T1e, T-V7 → T-V6"]
    B --> CB["Track B: 30 more Demo fills → measured costs, re-run V0"]
    B --> CC["Track C: funding-carry backtest + Demo spot-leg check"]
    S --> H["D16 start checks: 18-bar dry run, external hash anchor"]
    H --> I["Forward B1 paper study (D14/D15)"]
    X --> D["Realistic profit reporting: T-B1-S2, T-V3, T-V5, Track D"]
    CB --> D
    CC --> D
    I --> E{"D15 checkpoint at 20 trades"}
    D --> E
    E -->|"≤ −0.25R"| F["Retire B1; evaluate carry / B2"]
    E -->|"−0.25R to +0.10R"| I
    E -->|"≥ +0.10R"| G["Edge validated (D24): confirm route opens"]
    G --> J["R1 / R2 / R3 on record"]
    J --> K["Owner memo: continue, extend or retire"]
```

## Publishing (file scope)

You may edit only:
- `docs/PROJECT_OVERVIEW.md` (new)
- `docs/README.md` — add one index line linking it

Do not edit: `specs/`, `DECISIONS.md`, `STATUS.md`, `OBJECTIVE.md`, `trials.jsonl`, any gate threshold, any code. Report the defects you find; don't fix them.

## Acceptance (for the Checker)

1. `python scripts/check_docs.py` reports no new broken links or orphans caused by this card.
2. Each figure, threshold, duration and card state matches the cited source; any duration without a source is marked `not estimated`.
3. The Mermaid block parses (paste into mermaid.live or GitHub preview).
4. No new decision, threshold or authorization appears; Demo-only banner is present.
5. Only the two files above changed (`git status`).

## Report back

The two file paths; the check_docs output as-is; the critical-path minimum and range; the list of conflicts found. Do not mark the card checked.
