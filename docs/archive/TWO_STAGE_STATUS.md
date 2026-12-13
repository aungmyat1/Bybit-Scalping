> **Superseded 2026-12-02.** Kept for history; do not follow it as current. This was the two-stage plan status tracker. Current document: [ROADMAP.md](../06-plans/ROADMAP.md).

# Two-stage plan status

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026). This document tracks the plan's own tasks and gates against what
the repository actually contains.

The plan splits the work into two stages that must be optimised separately:

- **Stage 1, trade foundation** — connectivity, guards, risk limits, sizing,
  order lifecycle, reconciliation, journal, measured costs, data, operations.
  Strategy-agnostic.
- **Stage 2, strategy method** — what to trade and on which timeframe.

The contract between them: a spec is the only way a strategy reaches the order
path; `costs.py` and `limits.py` are owned by Stage 1 and read by Stage 2; a
ticket is the only output toward the owner, and the AI never arms a session,
confirms a ticket, or places an order.

> **Status: demo-ready plumbing. Live is NOT authorized. No strategy is approved.**
>
> Stage 1 is ready for supervised trading on Bybit **Demo** with no strategy
> attached. The order path refuses any environment that is not demo, and
> `bybit-ai-exec preflight` must exit 0 before a session starts. Nothing here
> authorizes mainnet trading.

## Stage 1

| Task | State | Evidence |
|---|---|---|
| S1-01 baseline, tag, real test count | **done** | tag `baseline-pre-two-stage` on `9008267`; 335 tests at that commit, 950 now |
| S1-02 environment truth table | **done** | `environment.py`, [ENVIRONMENT.md](../02-architecture/ENVIRONMENT.md), banner on every command |
| S1-03 documentation sync | **done** | README, OBJECTIVE, copilot-instructions agree on endpoint and limits |
| S1-11 single source of truth for risk | **done** | `limits.py`; a test scans the package for competing constants |
| S1-12 owner picks values | **partial** | stricter-of-both defaults applied; the owner has not recorded a decision |
| S1-13 property test: no path bypasses the limits | **done** | `test_no_other_module_defines_a_competing_limit_constant` |
| S1-14 sizing tests | **done** | `test_sizing.py`, 26 tests |
| S1-2 order lifecycle on Demo | **partial** | 11 of 12 scenarios pass live; partial fill is NOT RUN because it needs a counterparty. See [LIFECYCLE_EVIDENCE.md](../evidence/LIFECYCLE_EVIDENCE.md) |
| S1-3 measured execution costs | **partial** | `execution_costs.py` + `scripts/measure_costs.py`; 20 fills measured, below the 50-order floor |
| S1-4 data foundation | **partial** | `dataset.py` + `scripts/verify_data.py`; BTCUSDT, ETHUSDT and SOLUSDT H1/H4 from 2020/2021, plus funding history. Open interest is still missing |
| S1-5 operations and observability | **partial** | signer vendored; real process-kill drill against a live Demo position passes ([LIVE_KILL_DRILL.md](../evidence/LIVE_KILL_DRILL.md)); `preflight` is the required first step ([RUNBOOK.md](../05-operations/RUNBOOK.md)); no external alert sink, no scheduler |
| S1-6 qualification | **partial** | R2 harness built (`conformance.py`); R1 not run live; R3 has no fills |

### Stage 1 gates

| Gate | Requirement | State |
|---|---|---|
| G1.0 | baseline tagged, environment unambiguous | **pass** |
| G1.1 | one limits file, hash visible in every session record | **pass** |
| G1.2 | every lifecycle scenario passed once with evidence | **partial** - 11 of 12 pass live with recorded evidence; partial fill is NOT RUN because it needs a counterparty |
| G1.3 | cost defaults trace to a measurement | **fail** — 20 fills, floor is 50 |
| G1.4 | data verify passes, all three symbols span the same dates | **pass** - BTCUSDT, ETHUSDT and SOLUSDT H1/H4 all run from 2020/2021, plus funding history |
| G1.5 | kill drill passed and documented | **pass** - a real `taskkill /F` mid-write against a live Demo position, journal integrity ok, restart reconciles, orphan detected with a flatten plan |
| G1.6 | owner sign-off | **not reached** |

## Stage 2

| Task | State | Evidence |
|---|---|---|
| S2-0 frame the decision, pre-registration template | **done** | `preregistration.py`, `specs/scalping-feasibility-v1.json` |
| S2-1 research harness upgrades | **partial** | `ledger.py` is wired into both research scripts and holds 19 distinct trials; `gates.py` V0-V5 are wired into the B1 backtest. The maker fill model is still not wired into the walk-forward |
| S2-2 scalping feasibility closure | **done** | [SCALPING_CLOSURE.md](../04-strategies/SCALPING_CLOSURE.md) — Method A retired |
| S2-3 candidate validation gates | **partial** | V0-V5 implemented and run on B1 across three symbols: V0/V1 pass everywhere, V2 fails on ETH and SOL, V3 undetermined (one cell), V4 passes on BTC, V5 passes. V6/V7 not run. B2 not started |
| S2-4 portfolio and risk integration | **not started** | `exposure.py` treats correlated pairs as one bet; no time stops or funding limit |
| S2-5 method decision memo | **done** | [METHOD_DECISION.md](../04-strategies/METHOD_DECISION.md) — adopt none, today |

## The defects the plan named

| ID | Finding | State |
|---|---|---|
| D1 | environment contradiction | **fixed** — `environment.py`, one resolver, banner on every command |
| D2 | two risk modules disagreeing | **fixed** — `risk/engine.py` deleted, `limits.py` is the only definition |
| D3 | no order has ever filled | **partially fixed** — one demo order filled; the lifecycle scenarios are not all exercised |
| D4 | objective says scalping, evidence says infeasible below H4 | **fixed** — Method A retired with a pre-registered test |
| D5 | costs are assumptions | **partial** - measurement exists, sample below the floor. Measured fees are 1.10x the defaults, i.e. the model understates cost |
| D6 | data windows differ by timeframe | **fixed** — `dataset.py` detects it, `--restrict-to` applies it |
| D7 | walk-forward folds too short; template text contradicts its tables | **fixed** - the template is fixed and every report regenerated; `anchored_splits` gives expanding train windows with 6-month test folds (133-172 trades per fold on H4, against ~20 before) |
| D8 | unversioned dependency (external signer) | **fixed** — vendored as `rsa_signer.py`, preferred by default |
| D9 | no baseline, test counts disagree | **fixed** - baseline tagged `baseline-9008267`; `STATUS.md` is generated from a real `pytest --collect-only` |
| D10 | stale statements in copilot-instructions and READINESS | **fixed** — both rewritten against the code |

### D9: where 423, 474 and 924 came from

Three numbers, two of them measurements. Traced through every commit that
touched `docs/STATUS.md`, which is generated from a real `pytest --collect-only`:

| Commit | Tests collected | Measured? |
|---|---:|---|
| `9008267` (tag `baseline-pre-two-stage`) | 335 | yes |
| `3541590` | 423 | yes |
| `bb61b22` | 924 | yes |
| `ca3143f` | 941 | yes |
| `29d27eb` | 950 | yes |

The **474** is the only one that was never measured. It appeared in a hand-typed
sentence inside the walk-forward report template ("474 tests, a pinned spec, a
closed fault vocabulary"), written at `2e780e7` when the generated count was
still 423. It was prose, not a result.

The template has since been rewritten to read its own summary rather than assert
a number, and every generated report was regenerated. The current count is
**950**, measured by `pytest tests -q` and by `scripts/update_status.py`. The
lesson is the one D9 names: a number in prose drifts, a number in a generated
file does not.

## What is left, in the plan's order

1. **S1-2 and S1-3 evidence.** Exercise the remaining lifecycle scenarios on
   Demo and record 50+ fills per path. Both are evidence-gathering, not code.
2. **S1-4 data.** Three years for BTCUSDT, then ETHUSDT and SOLUSDT, with
   funding and open interest. This is the gate that blocks B1's V1.
3. **S2-1 harness upgrades.** Wire the trial ledger and the cost multipliers into
   the walk-forward so V2 becomes evaluable.
4. **S2-3 B1 properly.** Anchored walk-forward windows, a trial ledger, a
   drawdown tolerance chosen in advance.
5. **S2-4 portfolio integration.** Time stops and a funding limit for multi-day
   holds.

## The honest summary

**Stage 1 is demo-ready.** The guards, limits, environment, signer,
reconciliation, preflight and kill drill are done and tested, and every
essential limit has an enforcing call site and a test. What remains is
*evidence* — 50+ fills per cost path, one lifecycle scenario that needs a
counterparty, and the owner's recorded decision on the limit values — not
construction.

**Live is not authorized.** The order path refuses any environment that is not
demo, and that refusal is tested at the submit boundary rather than only at the
first gate.

Stage 2 has produced one clear negative (Method A, retired on a pre-registered
test) and one positive measurement (B1, +0.221R on 149 trades over 6.4 years, failing V2 on two of three symbols). Neither is adoptable.
The project's most valuable output so far is the demonstration that the scalping
family cannot work here, with the arithmetic and an independent replication
behind it.
