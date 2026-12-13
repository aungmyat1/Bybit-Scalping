> **Superseded 2026-12-02.** Kept for history; do not follow it as current. This was an MT5-era objectives note dated 19 Nov. Current document: [OBJECTIVE.md](../01-charter/OBJECTIVE.md).

# Objectives A and B: Description and Implementation Work

Status basis: workspace records reviewed on 19 Nov 2026.

## Objective A: Validate strategy edge

Objective A is the automated strategy research and validation pipeline. It takes registered strategy candidates through controlled testing, checks whether their results survive the agreed validation gates, and determines whether a strategy has evidence of an edge.

The current gate file says only **S3 LSMC on EURUSD is admitted for DEV testing**; other listed strategy and symbol combinations are blocked at D0. The latest report also says the detailed A plan has an unresolved conflict, so the pipeline's next steps should be settled before implementation proceeds.

### Work needed to achieve Objective A

1. Resolve the disagreement between the current status record and the pinned A plan; confirm which plan and strategy are active.
2. Finish the missing research decisions: stage definitions, fixed risk/reward and time-stop rules, per-symbol data requirements, and DEV partitions.
3. Admit each strategy/symbol combination through D0 before testing it.
4. Implement the gated research pipeline: data and configuration checks, controlled DEV runs, frozen settings, out-of-sample validation, and final evidence reports.
5. Keep each result scoped to its strategy and market; a DEV pass alone is not proof of a verified edge.

## Objective B: Build the manual, AI-assisted trading system

Objective B is a manual trading workflow supported by AI and safety tooling. It gathers market context, applies strategy cards, checks risk and execution rules, and produces a trade ticket for the owner to review. Its confirmed plan uses test cards for system validation; **Objective B itself does not establish strategy edge**. The live lane is postponed and demo-only.

### Work needed to achieve Objective B

1. Implement the scheduled market scans and market-map generation.
2. Run the defined analysis stages and eligible strategy cards.
3. Enforce risk limits and safety gates before producing a ticket.
4. Support the execution and follow-up workflow: owner confirmation, execution checks, trade management, reconciliation, and session audit.
5. Demonstrate the plan's completion criteria: **10 consecutive sessions** with no operational faults and the required coverage of markets, order types, fills, no-trades, risk refusals, and restart behavior.

## How the objectives fit together

Objective A tests whether automated strategies have evidence of an edge. Objective B helps the owner analyze and manage manual trades safely. A verified strategy may later be used as a B card, but B can be built and validated as a workflow without claiming that its cards are profitable.

## Current implementation priority

The status files indicate that **Objective A needs plan reconciliation and D0/readiness work before broader implementation**, while **Objective B has a confirmed plan but still needs its operational workflow and 10-session demonstration**. Neither status supports treating the system as live-ready.

## Status sources

- `mt5-1144985/claude/handoff/R-20261119-04.md`
- `mt5-1144985/engineering/backtest_package/gate_status.json`
