# Project Objective - Bybit AI-Assisted Trading System

Status: **official, restructured 2026-12-02.** Supersedes the 2026-11-30 and
2026-12-01 revisions (the "decision quality, not profit" objective and the
scalping-specific wording). Earlier text is in git history.

> **Demo-ready plumbing. Live is NOT authorized. No strategy is approved.**
>
> Demo only: the order path refuses any environment that is not demo, and
> `bybit-ai-exec preflight` must exit 0 before a session starts. Nothing in this
> document authorizes mainnet trading.

## 1. Aim

**Make net profit on Bybit**, through an AI-assisted system the owner supervises.

Profit is the aim. It is reached only through return sources that have been
measured net of cost and forward-tested on Demo. The reason is arithmetic, not
caution: after fees, slippage and funding, a rule with no net edge loses money,
and a profitable-looking backtest is not evidence until it survives deflation
for the number of variants tried.

| The system is | The system is not |
|---|---|
| A supervised decision and execution system | An autonomous trader |
| Owner-confirmed, one ticket at a time | A signal service that fires orders |
| Auditable: every scan, decision and refusal recorded | A black box |
| Cost-aware: rejects setups that cannot clear fees | A profit guarantee |

The AI never arms a session, never confirms a ticket and never places an order.
Those are owner actions, enforced in code by the literal `CONFIRM` gate.

### Return sources

A return source is any rule or carry structure that can earn net of cost. Each
source is a **card**: a frozen, hash-pinned spec that must pass the gates in
[GATES.md](../03-methodology/GATES.md) before it is enabled.

| Source | Status | Card |
|---|---|---|
| B1 H4 trend follower | Positive in backtest; fails deflation on BTC (V2); unproven | [B1_TREND.md](../04-strategies/B1_TREND.md) |
| Funding carry | Candidate; not backtested | [FUNDING_CARRY.md](../04-strategies/FUNDING_CARRY.md) |
| B2 H1 compression breakout | Candidate; not run | [B2_BREAKOUT.md](../04-strategies/B2_BREAKOUT.md) |
| Scalping family (M15-H4 fade) | **Retired**; no edge, cost binds | [CLOSED_SCALPING.md](../04-strategies/CLOSED_SCALPING.md) |

Current plan: [PROFIT_FIRST_PLAN.md](../06-plans/PROFIT_FIRST_PLAN.md).

### Expected result in plain language

The intended result is a repeatable trading process: reliable prices arrive,
the system follows a precisely written method, the owner reviews eligible
trades, and the record shows whether that method earns after execution costs.
More signals, faster backtests and a working order connection are useful
capabilities; they do not establish the profit result.

| Result | What the owner receives | How it is validated |
|---|---|---|
| A clearly defined method | Written entry, exit, cancellation and execution rules | A pinned spec and independent comparison against the rules |
| Reliable observation | Every completed H4 bar checked, with a reason when no trade is proposed | Coverage records, visible data failures and the approved collection-readiness checks |
| A reviewed trade opportunity | Instrument, direction, entry, stop, expiry and estimated costs | Rule-conformance checks and owner review; no automatic submission |
| Honest performance evidence | Historical, paper and executed Demo results shown separately | Reproducible records including missed fills, actual fees, slippage and funding |
| A decision supported by evidence | Continue, retire or remain inconclusive | Existing gates and the approved evaluation rules, without changing thresholds after results |

### Path from objective to evidence

This diagram shows the target process and its approval boundaries, not a claim
that every connection is operational today.

```mermaid
flowchart TD
    A[Objective: earn net of trading costs] --> B[Define exact method and execution rules]
    B --> C[Historical tests, independent checks and cost stress]
    C --> D{Evidence supports next step?}
    D -->|No or insufficient| E[Retire, resolve gaps or collect more evidence]
    D -->|Preliminary observation authorized| F[Reliable H4 prices and prospective signal log]
    F --> G[Paper outcomes and missed fills recorded]
    G --> H[Apply approved preliminary study rules]
    H --> I{Further evaluation justified?}
    I -->|No or inconclusive| E
    I -->|Yes| J[Complete remaining gates and execution qualification]
    J --> K[Owner-authorized Demo tickets and measured fills]
    K --> L[Assess net results under the approved profit-evidence protocol]
    L --> M[Owner decision: continue, retire or extend]
```

B1 is currently an unverified candidate. Its approved preliminary paper study
can support further evaluation, but cannot by itself satisfy tier P. The
historical close-price reference, the limit-entry paper variant and actual
owner-confirmed Demo trades must remain separate. Demo results do not establish
live profitability or authorize a move beyond Demo.

The approved study thresholds and start conditions are recorded in
[DECISIONS.md](DECISIONS.md) D14-D20 and explained in the
[OWNER_DECISION_SHEET.md](../06-plans/OWNER_DECISION_SHEET.md). The start requires
the collection checks, a three-day dry run covering 18 closed H4 bars and an
externally saved signal-log checkpoint. Approval alone does not start the clock.

### Operating routine

- Each completed H4 bar: receive and verify prices, scan, and record the decision or blocking reason.
- Daily: check coverage, data freshness, alerts and operating faults. No setup is a valid result.
- Weekly: review rule adherence and execution costs; record findings without tuning the running study.
- At approved checkpoints: apply the fixed evaluation rules and report uncertainty, including inconclusive results.

Automatic bot execution for crypto or FX/Gold and prop-firm capital scaling are
owner-recorded future directions in
[PROFIT_PATH_PLAN.md](../06-plans/PROFIT_PATH_PLAN.md). They require separate
scope and authorization; they are not acceptance criteria for this Demo project.

## 2. Evidence tiers

| Tier | Question | Claim allowed when |
|---|---|---|
| **R1 Operational** | Does the system run correctly? | 10 consecutive fault-free sessions |
| **R2 Conformance** | Are the signals the signals we specified? | 20 tickets per card, 100% rule agreement |
| **R3 Decision record** | Is every decision and outcome on file? | Complete record, reproducible from the journal |
| **P Profit** | Does the card earn net of cost? | Passes V0-V5 and a pre-registered forward Demo test |

R1 to R3 prove the plumbing and the record. Only tier P supports a profit claim,
and it is judged against thresholds fixed before the first forward signal.
`NO_SETUP` is a valid session outcome; skipped coverage is not a passing session.

## 3. Mechanical guards (values owner-managed, as enforced)

Risk management (position sizing, leverage, loss limits, stop placement relative
to account size) is **owner-managed**. The project does not derive a strategy's
viability from risk sizing and does not claim any risk figure is correct. The
guards below stay in code as a safety net; their values are the owner's to set.
Every row has an enforcing call site and a test. File and function for each:
[LIMITS_ENFORCEMENT.md](../02-architecture/LIMITS_ENFORCEMENT.md).

| Guard | Limit | Enforced by |
|---|---:|---|
| Demo only | refuses any non-demo endpoint | `orderpath.assert_demo_environment` |
| Risk per trade | 0.5% of equity | `ticket.size_ticket` |
| Daily realised loss | lower of 30 USDT and 3% of equity | `limits.effective_daily_loss_usdt` |
| Open positions | 1 | `account.check_open_positions` |
| Order notional / quantity | 1000 USDT / 0.01 BTC | `account.check_order_size` |
| Account identity | UID pin | `account.verify_account` |
| Symbol allowlist | BTCUSDT | `account.check_symbol` |
| Consecutive losses / violations | 3 (24h halt) / 2 | `guard.evaluate` |
| Trades per session | 10 | `guard.evaluate` |
| Leverage | 10x, isolated only | `sizing.assert_leverage` |
| Kill switch | `HALT` file halts submission | `submit.make_kill_switch_check` |
| Human confirmation | literal `CONFIRM` after the printed card | `workflow.py`, `ticket.py` |
| Dry run | blocks submission | `ticket.py`, `submit.py` |

## 4. Design rules

- Every decision, including `NO_SETUP` and `BLOCKED`, is journaled with a reason code.
- Every setup states its expected gross move and round-trip cost, and is rejected when it cannot clear cost (gate V0).
- Entry type (maker or taker) is stated on the ticket and the cost model uses the matching fee.
- The fee schedule is re-verified against the live account tier before any cost claim.
- A strategy reaches the order path only as a frozen, hash-pinned spec. An edited rule is a new spec and a new trial.
- Every variant tried is recorded in the trial ledger so deflation counts all of them ([TRIAL_LEDGER.md](../03-methodology/TRIAL_LEDGER.md)).
- Pre-register the evidence rules (endpoint, horizon, thresholds) before the first forward signal.

## 5. What exists and what is missing

| Capability | State | Module |
|---|---|---|
| Guarded order path, `CONFIRM` gate, demo lock, kill switch | exists | `orderpath.py`, `workflow.py`, `guard.py` |
| Journal, reconciliation, flatten plan | exists | `journal.py`, `reconcile.py` |
| Session, scan, decision record, alerts, report | exists | `session.py`, `scan.py`, `alert.py`, `report.py` |
| Cost model and fee measurement | exists (16 of 50 fills: 2 maker, 14 taker) | `costs.py`, `execution_costs.py` |
| Gates V0-V7, trial ledger, pre-registration | exists | `gates.py`, `ledger.py`, `preregistration.py` |
| Trend-following signal (B1) | exists | `strategy/trend_following.py` |
| Scheduled per-bar data supply and scan | deployment and readiness not established; source-machine CSV copy chosen in D19 | `scripts/b1_signal_scan.py` |
| Pinned B1 spec and forward evidence rules | spec exists; thresholds approved in D15; final freeze/start awaits D16 readiness | `specs/`, [owner decisions](DECISIONS.md) |
| Tamper-evident signal log | exists; external checkpoints and forward operation still required | `signal_log.py`, `scripts/b1_signal_scan.py` |
| Funding carry backtest | **missing** | - |
| A card that passes V0-V5 | **missing** | - |
| Measured fees from at least 50 fills | **missing** | `scripts/measure_costs.py` |

See [ARCHITECTURE.md](../02-architecture/ARCHITECTURE.md) for the full module map.
See [ORDER_PATH.md](../02-architecture/ORDER_PATH.md) for recorded execution
gaps and [NEXT_STAGE_PLAN.md](../06-plans/NEXT_STAGE_PLAN.md) for the current
work cards. Module presence is not operational qualification.

## 6. Non-goals

- Autonomous order placement or confirmation.
- Mainnet trading, transfers, withdrawals, main-account operations.
- Any claim of guaranteed profit, or a profit claim from R1 to R3 alone.
- Multi-exchange scope.
- Promoting any card to live on backtest evidence alone.

## 7. Definition of done

The project is done when at least one card has:

1. Passed V0-V5 on its own symbol data, net of measured cost.
2. Held up in a pre-registered forward Demo test, judged on the pre-registered thresholds.
3. R1, R2 and R3 on record for that card.
4. A decision memo in which the owner states, from that record, whether to continue, retire or extend it.

Moving beyond Demo is a separate owner decision outside this document.

Until a card passes, the done-state is Stage 1 only: supervised Demo plumbing with
the plumbing card and no strategy attached.
