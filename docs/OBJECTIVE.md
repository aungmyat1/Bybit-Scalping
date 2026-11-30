# Project Objective — Bybit AI Manual Scalping System

Status: proposed 2026-11-30; revised 2026-11-30 to remove profit as the objective. Sits alongside [objectives-A-and-B.md](./objectives-A-and-B.md); it does not supersede the MT5 research lane.

## 1. Mission

Build a **reliable AI-assisted manual scalping system** on Bybit. The AI scans, analyses, and proposes; the owner decides and confirms every trade.

The system's job is to make the owner's scalping decisions **faster, better documented, and safer** — not to trade on its own, and not to promise profit.

Success is measured in decision quality and operational reliability. Profit is an outcome the owner may or may not achieve; it is recorded, never promised.

## 2. What the system is and is not

| Is | Is not |
|---|---|
| A decision-support and execution-safety system | An autonomous trader |
| Owner-confirmed, one ticket at a time | A signal service that fires orders |
| Auditable: every scan, decision and refusal recorded | A black box |
| Cost-aware: rejects setups that cannot clear fees | A profit guarantee |

The AI never arms a session, never confirms a ticket, never places an order. Those remain owner actions, enforced in code by the literal `CONFIRM` gate.

## 3. Three result tiers

| Tier | Question | Claim allowed when |
|---|---|---|
| **R1 Operational** | Does the system run correctly? | 10 consecutive fault-free sessions |
| **R2 Conformance** | Are the signals the signals we specified? | 20 tickets per strategy, 100% rule agreement |
| **R3 Decision quality** | Was the AI's advice sound? | Complete decision + outcome record |

R3 is **reporting, not a profit claim**. It answers "was the advice sound?" — never "did we make money?".

### R1 — Operational qualification

- 10 consecutive sessions with zero operational faults; a fault resets the count to zero.
- Each session records: start/end UTC, symbols scanned, per-symbol decision, tickets, orders, reconciliation status, blocking reasons.
- `NO_SETUP` is a valid session outcome. Skipped coverage is not a passing session.

### R2 — Signal conformance

- 20 tickets per strategy compared against the frozen rule specification.
- 100% agreement on: direction, location, closed-bar trigger, entry, stop, target.
- Disagreement means REWORK, never strategy tuning.

### R3 — Decision quality record

- Every decision recorded with a reason code, including `NO_SETUP` and `BLOCKED`.
- Every executed ticket records its outcome: entry, exit, MAE/MFE in R, cost paid.
- Reported by strategy, session window and symbol: hit rate, average R, cost drag.
- **No threshold is a pass/fail gate.** The record exists so the owner can judge whether to keep, change, or retire a setup.

A clean R1 proves the plumbing. It says nothing about the advice. Keep the two judgements separate.

## 4. Hard limits (non-negotiable, already enforced)

| Guard | Limit | Source |
|---|---:|---|
| Risk per trade | 1% of equity | `risk/engine.py` |
| Daily realized loss | 3% of equity | `risk/engine.py` |
| Open positions | 1 | `risk/engine.py` |
| Leverage | 10x, isolated only | `risk/engine.py` |
| Consecutive losses | 3 → 24h halt | `risk/engine.py` |
| Notional warning | > 20% of equity | `validate.py` |
| Notional rejection | > 100% of equity | `validate.py` |
| Kill switch | sentinel file halts operation | `risk/engine.py` |
| Human confirmation | literal `CONFIRM` after printed card | `workflow.py` |

## 5. Scalping-specific design rules

- One position at a time. No pyramiding, no averaging down, no adding to a loser.
- Stop distance defines size, never the reverse.
- Time stop: a scalp that has not worked within its stated horizon is closed, not held.
- Maker entry by default; taker entry is an explicit, justified exception.
- Every decision — including `NO_SETUP` and `BLOCKED` — is journaled with a reason code.
- Every setup states its expected gross move and its round-trip cost. A setup whose expected move is below 3× round-trip cost is not a scalping setup; it is noise.
- PostOnly maker entry is the default because it is the only entry that does not pay the taker fee twice.
- Fee schedule is re-verified against the live account tier before any cost claim.

## 6. What exists vs what must be built

| Capability | State |
|---|---|
| Signed V5 transport, POST allowlist, rate-limit backoff | ✅ exists |
| Clock-offset guard, margin/position-mode verification | ✅ exists |
| Risk engine, sizing, kill switch | ✅ exists |
| Instrument/tick/notional validation, PostOnly price check | ✅ exists |
| 7-stage workflow, confirmation card, `CONFIRM` gate | ✅ exists |
| SQLite journal, deterministic `orderLinkId`, close reconciliation | ✅ exists |
| Read-only `verify` / `clock` CLI | ✅ exists |
| **Session object + watch list (symbols, windows)** | ❌ missing |
| **Scan → decision record (`NO_SETUP` / `BLOCKED` / `TICKET`)** | ❌ missing |
| **Signal generation (scalping setups)** | ❌ missing |
| **Alert surface (time, pair, entry)** | ❌ missing |
| **Cost model (fees, funding, slippage)** | ❌ missing |
| **Decision-quality reporting** | ❌ missing |
| **R1 session audit record** | ❌ missing |

Build order: session + watch list → scan/decision record → cost model → signal generation → alert surface → decision-quality reporting.

Session and decision record come first because a system that cannot record `NO_SETUP` can never satisfy R1, and R1 is the only tier that is a hard gate.

## 7. Non-goals

- No autonomous trading; owner confirmation stays mandatory.
- No profit target, no performance guarantee, no "profitable system" claim.
- No leverage above 10x, no cross margin.
- No transfers, withdrawals, or main-account operations.
- No multi-exchange scope.
- No strategy promoted to live on the strength of R1 or R2 alone.

## 8. Definition of done

The project is done when, for at least one scalping strategy:

1. R1 holds — 10 consecutive fault-free sessions on record.
2. R2 holds — 20 tickets at 100% rule agreement.
3. R3 holds — a complete decision-quality record exists, reproducible from the journal alone.
4. The owner can state, from that record, whether the setup is worth continuing — without the system having made that judgement for them.
