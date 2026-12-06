# Documentation index

Bybit AI Exec: a supervised, Demo-only trading toolkit whose aim is net profit,
reached only through return sources that are measured net of cost and
forward-tested. Live is not authorized.

## Reading order

New reader: [OBJECTIVE](./01-charter/OBJECTIVE.md), then [ARCHITECTURE](./02-architecture/ARCHITECTURE.md),
then [ROADMAP](./06-plans/ROADMAP.md). Operator: [RUNBOOK](./05-operations/RUNBOOK.md).

## Authority order

When two documents disagree, the higher one wins. Generated evidence is a dated
record, not a rule.

1. Code and tests (`src/`, `tests/`)
2. Charter: `01-charter/`
3. Architecture and methodology: `02-architecture/`, `03-methodology/`
4. Strategy cards and decisions: `04-strategies/`
5. Operations: `05-operations/`
6. Plans: `06-plans/`
7. Evidence (generated, dated): `evidence/`
8. Archive (superseded, kept for history): `archive/`

## Status vocabulary

| Word | Meaning |
|---|---|
| official | Adopted by the owner; current |
| proposed | Written, not yet approved |
| candidate | A return source that has not passed the gates |
| closed | Tested and retired; kept for the record |
| superseded | Replaced; lives in `archive/` with a banner |
| generated | Produced by a script; do not hand-edit |

## 01 Charter

| Document | Content |
|---|---|
| [OBJECTIVE.md](./01-charter/OBJECTIVE.md) | Aim, return sources, evidence tiers, guards, definition of done |
| [ROLES.md](./01-charter/ROLES.md) | Owner, PM and Planner, Maker, Checker; how to change a role |
| [DECISIONS.md](./01-charter/DECISIONS.md) | Append-only decision log |
| [GLOSSARY.md](./01-charter/GLOSSARY.md) | Terms |

## 02 Architecture

| Document | Content |
|---|---|
| [ARCHITECTURE.md](./02-architecture/ARCHITECTURE.md) | Module map, data flow, trust boundaries |
| [ORDER_PATH.md](./02-architecture/ORDER_PATH.md) | Ordered gates between a ticket and an order |
| [ACCOUNT_GUARDS.md](./02-architecture/ACCOUNT_GUARDS.md) | Account identity and size caps |
| [LIMITS_ENFORCEMENT.md](./02-architecture/LIMITS_ENFORCEMENT.md) | Every limit with its call site and test |
| [ENVIRONMENT.md](./02-architecture/ENVIRONMENT.md) | Demo and mainnet resolution |
| [SUBMISSION.md](./02-architecture/SUBMISSION.md) | Submission path |
| [TICKET_CONFIRM.md](./02-architecture/TICKET_CONFIRM.md) | Ticket and the `CONFIRM` gate |

## 03 Methodology

| Document | Content |
|---|---|
| [GATES.md](./03-methodology/GATES.md) | V0 to V7 definitions and thresholds, plus the report-only PBO gate |
| [EDGE_STATUS.md](./03-methodology/EDGE_STATUS.md) | Mapping onto the ag-edgelab edge-status vocabulary |
| [TRIAL_LEDGER.md](./03-methodology/TRIAL_LEDGER.md) | Trial ledger and deflation |
| [RESEARCH_WORKFLOW.md](./03-methodology/RESEARCH_WORKFLOW.md) | How a strategy is researched and frozen |
| [FUNNELIZATION_SAMPLE.md](./03-methodology/FUNNELIZATION_SAMPLE.md) | Reference sample of strategy funnelization (illustrative counts) |
| [FD1A_FUNNEL_STAGES.md](./03-methodology/FD1A_FUNNEL_STAGES.md) | FD-1a tooling: window scoring, pair ranking, sample floor, holdout guard (D34) |
| [PROFESSIONAL_SOP_MAPPING.md](./03-methodology/PROFESSIONAL_SOP_MAPPING.md) | External professional SOP mapped to existing gates; hypothesis template |

## 04 Strategies

| Document | Content |
|---|---|
| [METHOD_DECISION.md](./04-strategies/METHOD_DECISION.md) | Gate verdicts per candidate |
| [B1_TREND.md](./04-strategies/B1_TREND.md) | B1 card |
| [B2_BREAKOUT.md](./04-strategies/B2_BREAKOUT.md) | B2 candidate |
| [FUNDING_CARRY.md](./04-strategies/FUNDING_CARRY.md) | Carry candidate |
| [CLOSED_SCALPING.md](./04-strategies/CLOSED_SCALPING.md) | Retired family |
| [THREE_METHODS_DECISION.md](./04-strategies/THREE_METHODS_DECISION.md) | Per-cell verdicts for M1, M2, M3 and LSMC |
| [SCALPING_CLOSURE.md](./04-strategies/SCALPING_CLOSURE.md) | Closure memo (generated) |

## 05 Operations

| Document | Content |
|---|---|
| [RUNBOOK.md](./05-operations/RUNBOOK.md) | Daily operation |
| [DEMO_CHECKLIST.md](./05-operations/DEMO_CHECKLIST.md) | Before a Demo session |
| [READINESS.md](./05-operations/READINESS.md) | R1 readiness |
| [SECRET_SCAN.md](./05-operations/SECRET_SCAN.md) | Secret handling |
| [RUNTIME_FILES.md](./05-operations/RUNTIME_FILES.md) | Files the system writes |
| [B1_SIGNAL_SCAN.md](./05-operations/B1_SIGNAL_SCAN.md) | Running the B1 signal scanner and reading its log |
| [CHECKER_PROMPT.md](./05-operations/CHECKER_PROMPT.md) | Reusable Checker prompt and the B1 review fill |
| [AGENT_PROMPT.md](./05-operations/AGENT_PROMPT.md) | The working brief to paste into any AI role, and why it is written that way |
| [NEXT_STAGE_AGENT_PROMPT.md](./05-operations/NEXT_STAGE_AGENT_PROMPT.md) | Ready-to-paste prompt and card text for the next stage (D14-D20 decided) |
| [MT5_BACKTEST_PROCEDURE.md](./05-operations/MT5_BACKTEST_PROCEDURE.md) | MT5 Strategy Tester procedure (T-X1, D25) |
| [MT5_STRATEGY_DATABASE.md](./05-operations/MT5_STRATEGY_DATABASE.md) | The 32 MT5 candidates and what each needs |
| [MT5_CONNECTION.md](./05-operations/MT5_CONNECTION.md) | Read-only link to the local VT Markets MT5 demo terminal |

## 06 Plans

| Document | Content |
|---|---|
| [ROADMAP.md](./06-plans/ROADMAP.md) | Status and task cards |
| [PROFIT_FIRST_PLAN.md](./06-plans/PROFIT_FIRST_PLAN.md) | Current plan |
| [NEXT_STAGE_PLAN.md](./06-plans/NEXT_STAGE_PLAN.md) | Cards, forward data design and operating routine |
| [OWNER_DECISION_SHEET.md](./06-plans/OWNER_DECISION_SHEET.md) | Concrete owner choices for the B1 study |
| [MT5_OWNER_INPUT_PACK.md](./06-plans/MT5_OWNER_INPUT_PACK.md) | The five owner inputs that unblock the first MT5 run |
| [B1_MT5_FUNNEL.md](./06-plans/B1_MT5_FUNNEL.md) | B1 MT5 funnel: 3 coarse inputs, 27 passes, engineering only (D29) |
| [EDGE_DEV_WORKFLOW.md](./06-plans/EDGE_DEV_WORKFLOW.md) | Edge development workflow, revision 2; scoped work authorized by D31; cards in [EDGE_DEV_CARDS.md](./06-plans/cards/EDGE_DEV_CARDS.md) |
| [OD3_EXPOSURE_AUDIT.md](./06-plans/OD3_EXPOSURE_AUDIT.md) | D31-authorized local exposure audit; no protected verification population established; OD-5 deferred |
| [DEEPSEEK_T-X7b_X8_E5.md](./06-plans/cards/DEEPSEEK_T-X7b_X8_E5.md) | DeepSeek batch: B1 EA rework, MT5 Monte Carlo, funnel metrics |
| [DEEPSEEK_REWORK_T-E1-E4.md](./06-plans/cards/DEEPSEEK_REWORK_T-E1-E4.md) | Historical Maker rework after the first T-E1-E4 Checker FAIL; retained as review history |
| [CODEX_CHECK_T-E1-E4.md](./06-plans/cards/CODEX_CHECK_T-E1-E4.md) | Restored original T-E1-E4 Checker prompt; C-1 applies the current narrow recheck criteria |
| [T-D1_PROJECT_OVERVIEW_DEEPSEEK.md](./06-plans/cards/T-D1_PROJECT_OVERVIEW_DEEPSEEK.md) | DeepSeek card: project overview document |
| [MERGE_READINESS.md](./06-plans/MERGE_READINESS.md) | Whether `restructure` can merge |
| [THREE_METHODS_PLAN.md](./06-plans/THREE_METHODS_PLAN.md) | Validation of the three MT5 methods and LSMC |
| [PROFIT_PATH_PLAN.md](./06-plans/PROFIT_PATH_PLAN.md) | Earlier plan with audit amendments |
| [DAILY_ENTRY_REQUIREMENTS.md](./06-plans/DAILY_ENTRY_REQUIREMENTS.md) | Daily-session requirements |
| [PROFIT_RESEARCH.md](./06-plans/PROFIT_RESEARCH.md) | External research |
| [EXTERNAL_REPOS_APPLICABILITY.md](./06-plans/EXTERNAL_REPOS_APPLICABILITY.md) | What applies from the owner's other repos |
| [REVIEW_D41_PLAN_2026-12-05.md](./06-plans/REVIEW_D41_PLAN_2026-12-05.md) | Independent read-only review and dependency-ordered plan after D41 (proposed; not a Checker verdict) |

## 07 Reference

| Document | Content |
|---|---|
| [CLI.md](./07-reference/CLI.md) | Commands and scripts |
| [CONFIG_ENV.md](./07-reference/CONFIG_ENV.md) | Environment variables |
| [JOURNAL_SCHEMA.md](./07-reference/JOURNAL_SCHEMA.md) | Journal tables |
| [SPEC_SCHEMA.md](./07-reference/SPEC_SCHEMA.md) | Spec and pre-registration format |
| [DATA_DICTIONARY.md](./07-reference/DATA_DICTIONARY.md) | Data files |

## Evidence, status and archive

- [STATUS.md](./STATUS.md): generated live status.
- [evidence/README.md](./evidence/README.md): every generated record and its generator.
- [archive/README.md](./archive/README.md): superseded documents and what replaced them.
