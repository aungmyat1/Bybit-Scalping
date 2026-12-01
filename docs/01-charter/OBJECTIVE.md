# Project Objective - Bybit AI Manual Trading System

Status: proposed 2026-11-30; revised 2026-11-30 to remove profit as the
objective; revised 2026-12-01 to record that the scalping method was tested and
retired (defect D4); revised 2026-12-01 to record the Stage 1 readiness state.

> **Demo-ready plumbing. Live is NOT authorized. No strategy is approved.**
>
> Stage 1 is ready for supervised trading on Bybit **Demo** with no strategy
> attached. The order path refuses any environment that is not demo, and
> `bybit-ai-exec preflight` must exit 0 before a session starts. Nothing in this
> document authorizes mainnet trading, and no strategy has passed its gates.

## 1. Mission

Build a **reliable AI-assisted manual trading system** on Bybit. The AI scans,
analyses, and proposes; the owner decides and confirms every trade.

The system's job is to make the owner's trading decisions **faster, better
documented, and safer** - not to trade on its own, and not to promise profit.

Success is measured in decision quality and operational reliability. Profit is an
outcome the owner may or may not achieve; it is recorded, never promised.

### 1a. On the word "scalping"

The objective originally said *scalping*. That method has now been tested and
retired, so the objective no longer names it. The evidence:

- A pre-registered test (`specs/scalping-feasibility-v1.json`) measured the
  opening-range fade family on **BTCUSDT only**, over about 13 months of falling
  price, on M15, H1 and H4. Net expectancy was negative on all three.
- At M15 and H1 the venue cost alone exceeds the risk: 0.552R and 0.263R at the
  median stop, against a 0.15R cap.
- At H4 the cost is not binding (0.120R, 65.6% of setups clear the floor) and the
  rule still loses 0.533R. That separates the two failures: cost binds at the
  short timeframes, and the absence of a gross edge binds everywhere.

**The claim is narrow and must be stated narrowly.** It is not "scalping is
impossible". It is: *this rule family, on this symbol, over this period, at this
fee tier, at these stop sizes, has no edge.* A different family, a different
symbol, a different fee tier, or order-flow data are all untested.

See [SCALPING_CLOSURE.md](../04-strategies/SCALPING_CLOSURE.md) and
[SCALPING_REALITY.md](../archive/SCALPING_REALITY.md).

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

## 4. Mechanical guards (values owner-managed, as actually enforced)

There is one risk module. The original `risk/engine.py` was deleted: only
`assert_leverage` was ever called, and its other constants (`MAX_RISK_PCT=1.0`,
`MAX_DAILY_LOSS_PCT=3.0`, `MAX_OPEN_POSITIONS=1`, `MAX_CONSEC_LOSSES=3`)
disagreed with the live system. `assert_leverage` now lives in `sizing.py`,
where the margin arithmetic is. The live limits are in `guard.py`, `account.py`
and `.env`.

| Guard | Limit | Enforced by | Live? |
|---|---:|---|---|
| Demo only | refuses any non-demo endpoint | `orderpath.assert_demo_environment` | ✅ |
| Risk per trade | 0.5% of equity | `ticket.size_ticket` | ✅ |
| Daily realised loss | lower of 30 USDT and 3% of equity | `limits.effective_daily_loss_usdt` via `orderpath` | ✅ |
| Open positions | 1 | `account.check_open_positions` via `orderpath` | ✅ |
| Order notional | 1000 USDT | `account.check_order_size` via `orderpath` | ✅ |
| Order quantity | 0.01 BTC | `account.check_order_size` via `orderpath` | ✅ |
| Account identity | UID ...6168 | `account.verify_account` via `orderpath` | ✅ |
| Symbol allowlist | BTCUSDT | `account.check_symbol` via `orderpath` | ✅ |
| Consecutive losses | 3 → 24h halt | `guard.evaluate` | ✅ |
| Consecutive violations | 2 → halt | `guard.evaluate` | ✅ |
| Trades per session | 10 → halt | `guard.evaluate` | ✅ |
| Leverage | 10x, isolated only | `sizing.assert_leverage` via `orderpath` | ✅ |
| Kill switch | `HALT` file halts submission | `submit.make_kill_switch_check` | ✅ |
| Human confirmation | literal `CONFIRM` after printed card | `workflow.py` + `ticket.py` | ✅ |
| Dry run | blocks submission before the workflow exists | `ticket.py` + `submit.py` | ✅ |

Every row above has an enforcing call site and a test. The full table, with the
file and function for each, is [LIMITS_ENFORCEMENT.md](../02-architecture/LIMITS_ENFORCEMENT.md).
A limit that is documented but never checked is worse than a duplicate, because
it reads as protection.

**Resolved.** The two-module inconsistency is gone: `risk/engine.py` was
deleted and its one live function moved to `sizing.py`. Every limit in the table
above now has exactly one definition.

## 5. Design rules

Risk management (position sizing, leverage, loss limits, stop placement relative
to account size) is **owner-managed**. The project does not derive a strategy's
viability from risk sizing and does not claim any risk figure is correct for the
owner. The mechanical guards in section 4 stay in code as a safety net; their
values are the owner's to set.

- Every decision, including `NO_SETUP` and `BLOCKED`, is journaled with a reason code.
- Every setup states its expected gross move and its round-trip cost, and is rejected when it cannot clear cost (gate V0).
- Entry type (maker or taker) is stated on the ticket, and the cost model uses the matching fee.
- Fee schedule is re-verified against the live account tier before any cost claim.
- A strategy reaches the order path only as a frozen, hash-pinned spec.

## 6. What exists vs what must be built

Updated 2026-12-01 against the actual code. Every capability the original table
listed as missing now exists.

| Capability | State | Module |
|---|---|---|
| Signed V5 transport, POST allowlist, rate-limit backoff | ✅ exists | `transport.py` |
| Clock-offset measurement **and application** | ✅ exists | `transport.py` |
| Margin/position-mode verification | ✅ exists | `transport.py` |
| Instrument/tick/notional validation, PostOnly price check | ✅ exists | `validate.py` |
| 7-stage workflow, confirmation card, `CONFIRM` gate | ✅ exists | `workflow.py` |
| SQLite journal, deterministic `orderLinkId` | ✅ exists | `journal.py` |
| Session object + watch list (symbols, windows) | ✅ exists | `session.py` |
| Scan → decision record (`NO_SETUP` / `BLOCKED` / `TICKET`) | ✅ exists | `scan.py` |
| Signal generation (5 rule families) | ✅ exists | `strategy/` |
| Alert surface (time, pair, entry) | ✅ exists | `alert.py` |
| Cost model (fees, funding, slippage) | ✅ exists | `costs.py` |
| Decision-quality reporting | ✅ exists | `report.py` |
| R1 session audit record | ✅ exists | `runner.py`, `scripts/readiness.py` |
| Frozen, hash-pinned rule spec | ✅ exists | `spec.py`, `specs/` |
| Closed fault vs outcome vocabulary | ✅ exists | `faults.py` |
| Trade management (partial, fee-buffered breakeven) | ✅ exists | `management.py` |
| Correlated exposure caps | ✅ exists | `exposure.py` |
| Account identity + order-size caps | ✅ exists | `account.py` |
| State reconciliation + flatten plan | ✅ exists | `reconcile.py` |
| Ticket → CONFIRM → submission | ✅ exists | `ticket.py`, `submit.py` |
| Walk-forward evaluation | ✅ exists | `walkforward.py` |
| **A rule family with positive net expectancy** | ❌ **missing** | — |
| **A filled position, hence R3 outcomes** | ❌ **missing** | — |

The build order in the original table is complete. What remains is not
construction: it is the two rows at the bottom, and neither is a coding task.

## 7. Non-goals

- No autonomous trading; owner confirmation stays mandatory.
- No profit target, no performance guarantee, no "profitable system" claim.
- No leverage above 10x, no cross margin.
- No transfers, withdrawals, or main-account operations.
- No multi-exchange scope.
- No strategy promoted to live on the strength of R1 or R2 alone.

## 8. Definition of done

The method is not fixed to scalping. The project is done when, for at least one
strategy that has passed the Stage 2 gates (V0-V5, risk-independent):

1. R1 holds: 10 consecutive fault-free sessions on record.
2. R2 holds: 20 tickets at 100% rule agreement.
3. R3 holds: a complete decision-quality record exists, reproducible from the journal alone.
4. The owner can state, from that record, whether the setup is worth continuing, without the system having made that judgement for them.

Until a strategy passes the gates, the project's done-state is Stage 1 only:
supervised Demo plumbing with the plumbing card and no strategy attached.
