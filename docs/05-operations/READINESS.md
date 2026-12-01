# Operational readiness

This document records whether the system is **ready to trade**, which is a
different question from whether the strategy is profitable. The distinction is
the whole point: a system can be safe to operate while its rule has no edge,
and conflating the two is how a broken system gets funded.

## The two questions, kept apart

| Question | Answered by | Current answer |
|---|---|---|
| Does the plumbing work end to end? | `scripts/readiness.py` | **Yes** - simulated integration pass |
| Does the rule make money? | `scripts/walk_forward.py` | **No** - out-of-sample negative |
| Are the objective's R1/R2/R3 gates met? | this document | **No** - see below |

**The readiness run is a simulated integration pass, not completion of the
objective's gates.** It replays historical CSV bars with a simulated clock. The
objective requires ten consecutive fault-free sessions against the live demo
feed, and it requires R3 outcomes from executed tickets. Neither exists.

| Objective gate | Requirement | Status |
|---|---|---|
| R1 | 10 consecutive fault-free **live** sessions | ? not established - only a simulated replay |
| R2 | 20 tickets **per strategy** at 100% agreement | ?? partial - 20 tickets for one strategy, one spec |
| R3 | Outcomes for executed tickets (entry, exit, MAE/MFE, cost) | ? no position has ever filled |

The infrastructure is sound and the strategy layer has no measured edge. Both
are true at once, and neither substitutes for the other.

## R1 / R2 / R3

Measured by `python scripts/readiness.py --bars data/BTCUSDT_15m_bars.csv --cycles 150`.
The generated report is `docs/evidence/READINESS.generated.md`.

| Requirement | Target | Measured | Verdict |
|---|---|---|---|
| Simulated fault-free sessions | 10 | 10 | PASS |
| Simulated total faults | 0 | 0 | PASS |
| Tickets | 20 | 20 | PASS |
| Tickets pinned to spec hash | all | 20/20 | PASS |
| Sessions closed | 10 | 10 | PASS |
| Decisions recorded | 1500 | 1500 | PASS |
| Alerts recorded | 20 | 20 | PASS |

These are **integration** measurements. They prove the lifecycle runs and the
record is trustworthy. They do not satisfy the objective's R1 (which requires
live sessions) or R3 (which requires executed-ticket outcomes).

**What this proves.** The lifecycle runs end to end: spec pin verified, session
opened, 150 cycles evaluated, every candidate routed through `finalise()`,
every decision recorded, every ticket alerted with the frozen spec hash, every
session closed. No infrastructure error was mistaken for a quiet market.

**What it does not prove.** That the objective's R1 gate is met. R1 requires ten
consecutive fault-free sessions against the live demo feed, with real clock
drift, real gaps and real exchange state. A replay with a simulated clock is an
integration check; calling it R1 would be the same category error as calling a
backtest a live result.

**What this does not prove.** That the tickets were good. R2 counts tickets,
not winners. A rule that offers twenty losing setups passes R2 exactly as a
rule that offers twenty winners.

**What it is not.** This replays historical CSV bars with a simulated clock. It
is an integration check, not ten independent live sessions. A live R1 requires
ten real sessions against the demo feed with real clock drift and real gaps.

## Endpoint isolation

`transport.resolve_base_url` defaults to **demo** (`api-demo.bybit.com`).
Mainnet must be requested explicitly via `BYBIT_ENV=mainnet`, and an
unrecognised value raises rather than falling back - a typo must not decide
which account is traded. `assert_demo_isolation` refuses a demo key configured
against the mainnet endpoint.

## The operational surface

| Command | What it does | What it cannot do |
|---|---|---|
| `bybit-ai-exec clock` | Check the exchange clock offset | - |
| `bybit-ai-exec verify` | Read-only pre-flight: keys, wallet, positions, orders, instruments | Write anything |
| `bybit-ai-exec session` | Run one session; produce tickets and alerts | Submit an order |
| `bybit-ai-exec reconcile` | Compare journal to exchange; print a flatten plan | Execute the plan |

`session` is the operational entry point. It builds a `Runner` from a pinned
spec and a bar file, runs the cycles, and returns a report. It never constructs
a `ScanResult` and never submits an order - submission stays behind the
workflow's literal `CONFIRM` gate, which the owner supplies.

## Reconciliation

`reconcile.py` classifies drift into three cases that need different responses:

- **orphan** - the exchange holds a position the journal does not. The journal
  lost a fill. This is the dangerous one: the position is unmanaged.
- **phantom** - the journal holds a position the exchange does not. Risk is
  overstated, which is safe but wrong.
- **mismatch** - both hold it, but size or side disagrees. Neither can be
  trusted.

The flatten plan cancels before closing, because a resting stop left behind can
re-open exposure after the position is closed. The plan is printed for the
owner to execute; nothing in this project flattens automatically, because an
automatic flatten that misfires is worse than a stale position.

## Bugs this work found

The readiness harness earned its place by finding four real integration faults
that no unit test could have caught, because each one only appears when the
runner, the spec and the strategy are wired together:

1. **Spec parameters did not match the adapter signature.** The spec names
   `min_range_to_atr`; the strategy takes `min_ratio`. The runner spread the
   spec's vocabulary into the strategy's keyword arguments and raised. Fixed
   with an explicit alias table in `operate.PARAM_ALIASES`, so the frozen spec
   keeps its vocabulary and the strategy keeps its own.
2. **Spec numbers are strings.** The spec stores every number as a string so
   the canonical hash is stable across JSON serialisers. The strategies compare
   against `Decimal`, so `Decimal < str` raised. Fixed by coercing in the
   wiring, not in each rule.
3. **The adapter returned `Setup | None`, the runner needs `ScanResult`.** Two
   different contracts: the harness owns scoring and only needs the setup, the
   runner records *why* a candidate was rejected. Fixed by dispatching to the
   strategy `scan` functions directly and keeping the adapters for the harness.
4. **The same sweep re-fired every cycle.** `find_sweep` scans a window from
   the session start, so a sweep found at offset 1 stays "in the window" as the
   session grows. A live runner would have offered the same ticket 150 times.
   Fixed with `find_sweep(trigger_only=True)`, which restricts the search to the
   bar that just closed.

The fourth is the one that matters. It was invisible in the calibration because
the calibration walks the session forward and scores each sweep once; it only
appears when a session is evaluated repeatedly against a growing history, which
is exactly what a live runner does.

## Sign-off sequence

1. `pytest tests -q` - 528 tests, zero failures.
2. `python scripts/readiness.py` - R1, R2, R3 pass.
3. `bybit-ai-exec verify` against the demo endpoint - keys, wallet, positions,
   orders and instruments all readable, clock offset inside the recv window.
4. `bybit-ai-exec reconcile` with a real exchange snapshot - clean, or a
   flatten plan the owner understands.
5. Only then take a confirmed trade.

Steps 3 and 4 require demo credentials and have not been run here. They are the
remaining gap between "the harness passes" and "the operator has signed off".
