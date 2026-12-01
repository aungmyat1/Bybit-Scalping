# External repos: what applies to the Bybit daily-trade system

Status: reviewed 2026-12-02. Read-only review of shallow clones of the owner's three repos
(`mt5-1144985`, `AG-profit-trading-assit`, `ag-edgelab`). No code was copied or run.
Risk management is owner-managed and is not part of this mapping.

## What the three repos are

| Repo | Purpose | State they report |
|---|---|---|
| `AG-profit-trading-assit` | Deterministic scanner and manual-ticket assistant: two daily FX session cycles, scheduled BTC/ETH decisions, a Large-SMC watch, ticket lifecycle store, Telegram delivery (disabled by default) | Informational outputs only. `LOGIC_VERIFIED` means the code matches the contract, explicitly not profitable. Execution disabled, per-order owner confirmation required |
| `ag-edgelab` | Strategy-agnostic research funnel and edge-verification engine. Verdicts: `EDGE_VERIFIED`, `NO_EDGE`, `INSUFFICIENT_EVIDENCE` | Its own plan records 0 FX and 0 crypto strategies `EDGE_VERIFIED`; crypto data authority and measured friction authority incomplete |
| `mt5-1144985` | MT5 demo programme: EAs, PortfolioGuard, PLANNER/MAKER governance, Objective A and B | No verified edge. Governance and EAs are MT5-specific |

None of the three has produced a verified edge. They supply process, not profit. Applying them
cannot create the edge B1 lacks.

## What applies (adopt as patterns, not code)

| From | Pattern | Use in the Bybit daily system |
|---|---|---|
| AG-profit | **Never force a ticket.** A blocked gate or no setup is a valid daily outcome | Already the rule in `DAILY_ENTRY_REQUIREMENTS.md` section 1 |
| AG-profit | **Lifecycle vocabulary** `WATCH` / `OPPORTUNITY` / `TICKET_READY`, each informational | Map onto the scanner states: forming setup = `WATCH`, rule fired but not yet confirmable = `OPPORTUNITY`, owner-confirmable = `TICKET_READY` (this project's `TICKET`) |
| AG-profit | **`LOGIC_VERIFIED` is not `EDGE_VERIFIED`** | Label every card with both: spec-matches-code status, and gate status. B1 today: logic-matched, edge unproven |
| AG-profit | **Signal-time source recorded, never inferred** (`ENGINE` / `MISSING` / `NOT_APPLICABLE`) | Journal the originating bar and mark a missing signal time as a `DATA_ERROR`, not a guess |
| AG-profit | **Contract + engine identity hash** bound to each ticket | Same idea as `specs/*.sha256`; stamp the spec hash on every ticket |
| AG-profit | **Owner decision record** required before a scope produces tickets | One record per card x symbol before enabling it (S4 in the requirements) |
| AG-profit | **One order call site; unknown send outcome halts and reconciles, never resends** | Already how `orderpath.py` and `reconcile.py` work; keep |
| AG-profit | **Daily cycle status message even when nothing fires** | The daily summary and entry-gap report (F8, F9) |
| EdgeLab | **Verdict vocabulary**: `EDGE_VERIFIED`, `NO_EDGE`, `INSUFFICIENT_EVIDENCE`, plus `DATA_BLOCKED`, `FRICTION_BLOCKED` | Use as the terminal verdicts for each card in `METHOD_DECISION.md`. B1 is `INSUFFICIENT_EVIDENCE` today |
| EdgeLab | **Develop on DEVELOPMENT data, freeze, verify once on unseen data**; never use OOS/holdout to optimize | This is the forward-test pre-registration (Phase 2 and 4 of `PROFIT_PATH_PLAN.md`) |
| EdgeLab | **Friction must be measured, not assumed** | Same as G1.3: 50 measured Demo fills |
| EdgeLab | **Fast falsification**: reject weak parents before optimizing | The V0 cost check runs before any new card is built |
| EdgeLab / AG reuse matrix | **VectorBT only for DEV screening; never fill-level certification** | Matches the plan: VectorBT is an independent replication of B1, not evidence |
| mt5-1144985 | **Missing authority = BLOCKED, never reconstruct** | Keep: a missing spec or data file blocks the session |

## What does not apply

| Item | Why |
|---|---|
| MT5 EAs, ChatExec, PortfolioGuard presets, magic numbers, `order_check`/`order_send` adapter | MT5-specific; Bybit uses its own transport and guarded order path |
| FX session scanner (EURUSD, GBPUSD, USDJPY, XAUUSD) and the S1 GBPUSD scope | Different venue and data; this project is BTCUSDT on Bybit |
| LSMC / ASW / SMC sweep strategies | Sweep-and-retest families failed this project's cost check at M5/M15 stops (0.552R at the M15 median stop vs the 0.15R cap) |
| MTF control-shift funnel strategies | Built for rule-funnel strategies; B1 has no funnel phases to diagnose |
| Telegram delivery | Reasonable alert sink, but it is a decision for the owner (open decision 3 in the requirements); start with a local alert |
| PLANNER / MAKER / VERIFIER role process with hashed LOG entries | Heavy; adopt only the gate rules unless the owner chooses the process |

## Daily-trade integration (what changes in this project)

1. Scanner states: `OBSERVING`, `WATCH`, `OPPORTUNITY`, `TICKET_READY`, `EXPIRED`, `INVALIDATED`, `BLOCKED`.
2. Each ticket carries: spec hash, originating bar ID, signal-time source, validity window, and the two labels `logic: matched|unverified` and `edge: INSUFFICIENT_EVIDENCE|NO_EDGE|EDGE_VERIFIED`.
3. Daily summary lists, per symbol x card, the state reached and the first gate that blocked it.
4. Terminal verdict vocabulary in `METHOD_DECISION.md`.
5. Cards enabled only with an owner decision record per card x symbol.

These feed Phase 3 of [PROFIT_PATH_PLAN.md](./PROFIT_PATH_PLAN.md). Nothing here authorizes live trading.
