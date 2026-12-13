# Profit-first plan (restart on the existing system)

Status: proposed 2026-12-02. Written for the owner. Demo only; live is not
authorized. Risk management (sizing, leverage, loss limits) is owner-managed and
is not part of this plan.

## 1. Objective (changed)

Old aim: produce evidence about whether a strategy has a net edge.
New aim: **make net profit on Bybit as soon as the evidence allows it.**

What stays the same, because it is what stops a bull market being mistaken for
skill: nothing moves from Demo to real money until a return source has a
measured, cost-adjusted, forward-tested profit record. Speed comes from running
the slow steps in parallel and cutting steps that do not change a decision, not
from lowering the bar.

Profit sources are ranked by how fast each can be measured:

| Rank | Source | What earns the money | Entries / yr | Time to a usable read |
|---|---|---|---|---|
| 1 | B1 trend follower, H4, BTC/ETH/SOL | Trend continuation | about 70 pooled | 6-12 months |
| 2 | Funding carry (long spot / short perp, delta-neutral) | Funding paid to shorts | continuous | 4-8 weeks, if Demo supports a spot leg (to verify) |
| 3 | B2 H1 compression breakout | Breakout continuation | unknown | after V0 and V1 checks |
| closed | Scalping / SMC at M5-M15 | none (cost 0.26R-0.55R) | n/a | do not reopen |

Source 2 is new. Funding history is already in `data/*_funding.csv`, so it can be
backtested without new data. It is carry, not a prediction, so it does not depend
on a strategy edge. It must still pass V0-style cost netting (two legs, fees on
each, basis drift).

## 2. What is reused (already built)

| Need | Existing piece |
|---|---|
| Demo-locked order path, CONFIRM gate, HALT, size caps | `orderpath.py`, `workflow.py`, `guard.py`, `limits.py` |
| Signals, scanner, session | `strategy/`, `scan.py`, `session.py`, `runner.py` |
| Journal, reconcile, report | `journal.py`, `reconcile.py`, `report.py` |
| Cost model and fee measurement | `costs.py`, `execution_costs.py`, `scripts/measure_costs.py` |
| Gates V0-V7, trial ledger | `gates.py`, `ledger.py`, `docs/evidence/trials.jsonl` |
| B1 backtest and grid | `scripts/backtest_trend.py`, `scripts/b1_grid.py` |
| Data H1/H4/M15, funding, 3 symbols | `data/`, `scripts/verify_data.py` |
| Preflight, readiness, conformance | `preflight.py`, `scripts/readiness.py`, `scripts/conformance.py` |

Nothing in this table is rebuilt. New work is listed in section 3 only.

## 3. Plan: four parallel tracks

The previous plan ran phases one after another. These tracks start together.

### Track A - Forward B1 clock (start first; it is the slowest)
- A1. Freeze `specs/b1-btcusdt-h4-v1.json` (base 55/20/200, close-entry, maker
  both sides, as backtested) and write its sha256. Pre-register the endpoint,
  horizon and pass/fail thresholds before the first signal.
- A2. Scan each closed H4 bar (six per day) and **log every eligible signal in an
  append-only, hash-chained file** whether or not a trade is taken. This costs no
  fills and starts the forward sample immediately.
- A3. Owner confirms tickets on Demo; the AI never places or confirms.
- A4. Add ETH and SOL as separate specs (each must pass on its own data).

### Track B - Cost truth (needs owner CONFIRM; runs beside A)
- B1. 30 more Demo fills via `bybit-ai-exec ticket --card plumbing` (20 of 50
  today). Stratify by maker/taker and by breakout-style entries.
- B2. Replace cost defaults with measured values; re-run V0 for every source.

### Track C - Carry test (new, cheap, offline first)
- C1. Backtest delta-neutral funding carry on BTC/ETH/SOL from the existing
  funding files: gross funding, two-leg fees, borrow or spot-leg cost, basis
  drift. Record as one trial in the ledger.
- C2. Check whether Bybit Demo supports the spot leg. If not, carry cannot be
  forward-tested here and is reported as such, not assumed.

### Track D - Honest scorecard
- D1. Independent re-implementation of B1 (VectorBT) matching 149 trades /
  +0.221R, as a bug check.
- D2. Split reporting into long and short and into bull/non-bull periods, because
  B1 BTC is +30.2R long and +2.7R short, which also fits market exposure.
- D3. `scripts/cadence_report.py`: daily summary and decision count from the
  journal only.

## 4. Decision points

| When | Question | If yes | If no |
|---|---|---|---|
| After C1 | Does carry net positive after two-leg cost? | Go to C2 | Drop carry |
| After B2 | Does B1 still clear V0 on measured fees? | Continue A | Stop B1, report |
| 10 and 20 forward B1 trades | Net R and bootstrap lower bound vs pre-registered thresholds | Continue | Retire or extend, per the pre-registered rule |
| Any source passes V0-V5 and forward Demo | Owner decides on live | Separate authorization, outside this plan | Stay on Demo |

## 5. Honest expectation

- Fastest realistic result: a carry read in 4-8 weeks, if the spot leg works on
  Demo, and a first B1 forward read after 10 closed trades (about 5 months at 23
  a year on BTC alone, about 2 months pooled).
- B1 may end as unproven. Carry may net to nothing after two legs of cost. Either
  is a valid result and gets reported as such.
- This plan does not promise profit and does not authorize live trading.

## 6. Owner decisions needed

1. Approve Track A2 now (it only logs signals; no orders).
2. Run the 30 Demo fills for Track B (needs your `CONFIRM`).
3. Pursue carry (Track C), or stay with B1 only.
4. Alert sink for tickets: local file or a push channel.
