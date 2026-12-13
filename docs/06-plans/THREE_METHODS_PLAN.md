# Three-methods plan: validate profit from M1, M2, M3 and LSMC

Status: official, approved by the owner 2026-12-02. Written for the owner. Demo only; no orders.
Full approved plan text: task cards T3-0 to T3-8 in [ROADMAP.md](./ROADMAP.md).

## 1. The three methods

Source: the strategy contracts in the owner's MT5 repository (`mt5-1144985`, read-only) and
`FX and Crypto Trading Guide.pdf`.

| ID | Contract | Rule summary | Contract status | Instruments in contract |
|---|---|---|---|---|
| M1 | ST_LARGE_SMC_V1 v1.1.3 | D1 context, H1 bias and point of interest, M5 sweep then change of character, RR >= 2 | CANDIDATE_PENDING_OWNER_CONFIRM, economics NOT_EVALUATED | MT5 symbols incl. BTC/ETH CFDs |
| M2 | ST_ASIAN_SWEEP_5R_V1 v1.2.0 | M15, Asian range sweep, London-open reclaim, 75% to opposite boundary, 25% to 5R | LOGIC_FREEZE, edge NOT_VERIFIED | EURUSD, GBPUSD, USDJPY, XAUUSD |
| M3 | ST_CRYPTO_CFD_SWEEP_RETEST_V1 v1.1.0 | Previous-UTC-day levels, sweep, M5 market-structure shift, zero-touch retest | RESEARCH_ONLY, EDGE_VERIFIED false | BTC, ETH (CFD and USDT) |
| LSMC | MT5 strategy 3 family | Liquidity-sweep family; protocol v1.3 (one variant at a time, DEV only) | S3 LSMC EURUSD D0_ADMITTED_DEV, others BLOCKED_D0 | EURUSD, GBPUSD, USDJPY, BTC, ETH (XAUUSD needs a new unit) |

Owner scope: the 3 FX majors, gold and 2 crypto, each method with its relevant instruments, plus LSMC on all.

## 2. Validation of the objective

"Make profit from these methods" is a hypothesis, not yet an objective. See the finding in the approved plan:
no method has verified edge; all three are M5-M15 sweep rules and this project already measured that
cost arithmetic (M15 median stop 0.172%, maker cost 0.47R, 7.2% of setups clear the floor); FX majors
are not on Bybit; XAUUSD has no admitted data in the MT5 programme (it does in EdgeLab, see section 6); VT Markets commission terms are OPEN.

Working objective: **find which method x instrument cells survive the cost gate (V0) and then the
evidence gates, and enable only those.**

## 3. Matrix (cells to test)

| Method | EURUSD | GBPUSD | USDJPY | XAUUSD | BTC | ETH |
|---|---|---|---|---|---|---|
| M1 LARGE_SMC | EdgeLab evidence | EdgeLab evidence | EdgeLab evidence | EdgeLab evidence | Bybit M5 and MT5 CFD | Bybit M5 and MT5 CFD |
| M2 ASIAN_SWEEP | EdgeLab evidence | EdgeLab evidence | EdgeLab evidence | EdgeLab evidence | n/a | n/a |
| M3 CRYPTO_SWEEP_RETEST | n/a | n/a | n/a | n/a | Bybit M5 and MT5 CFD | Bybit M5 and MT5 CFD |
| LSMC | EdgeLab evidence | EdgeLab evidence | EdgeLab evidence | EdgeLab evidence | Bybit M5 and MT5 CFD | Bybit M5 and MT5 CFD |

## 4. Rules for this plan

- Demo only. No orders, no `CONFIRM`, no `.env`, no MT5 Tester or terminal launches, no edits to the MT5 repository.
- Crypto cells use Bybit data fetched by this repo; FX and gold cells use ag-edgelab evidence. If the MT5 tick archive is ever read, only before the exploratory DEV cut-off 2026-03-31 23:59 UTC. The MT5 programme's validation window (2026-04-01 onward) and hold-out are not read. The owner has not selected the MT5 DEV/VAL/HOLD dates; this cut-off is an agent choice, so results are exploratory and are not gate evidence for the MT5 programme.
- Risk sizing is owner-managed.
- Every variant is a trial in `docs/evidence/trials.jsonl`. A failed cell is closed, not re-tuned. Gates stop at the first non-pass, V0 first.
- Roles: decision D10 in [DECISIONS.md](../01-charter/DECISIONS.md). Claude agents are the temporary Maker and a separate Checker; they never check their own work.
- Nothing here states or implies profit.

## 5. Reuse of ag-edgelab (owner request 2026-12-02)

`aungmyat1/ag-edgelab` is a strategy-agnostic edge-verification system: funnel diagnosis, a pre-OOS
robustness gate, sealed hold-out, verdicts `EDGE_VERIFIED | NO_EDGE | INSUFFICIENT_EVIDENCE`, and a
friction authority for VT Markets. Read-only clone; it is not modified. What it changes here:

| Finding in EdgeLab | Consequence for this plan |
|---|---|
| Multi-year HistData M1 corpus for EURUSD, GBPUSD, USDJPY and **XAUUSD** (63 symbol-years, 18 DEV years, partition `[Y-01-01, Y-09-01)`) with data authority and hashes | FX and gold cells use EdgeLab's recorded evidence. Do not rebuild FX bars from the MT5 tick archive. |
| The Asian-session liquidity-displacement family (closest to M2) was run in two generations: V2 pooled structural expectancy **-0.0042 R**, 95% bootstrap interval [-0.0619, +0.0550], PRE_OOS FAIL, before any friction | M2 starts from a prior of no demonstrated edge. A new M2 run is justified only by a rule difference the contract states. |
| ST_MTF_CONTROL_SHIFT V1 (SMC-like) on 2017 data: all DEV cells INSUFFICIENT_SAMPLE | M1 FX cells: count gate is the first risk, not cost. |
| Its crypto path (`ST_CRYPTO_MTF_SMC_V1`) ran only on **synthetic** BTCUSDT data | Real crypto evidence is missing there. This repository supplies real Bybit M5 data, funding and measured costs, so crypto cells are where new work adds value. |
| Pre-OOS robustness gate (12 causality attacks, bootstrap, symbol split; C3 was refused as INSUFFICIENT_EVIDENCE) | Use as the independent Checker method for any cell that passes V0 to V3. |
| Pooled means can hide per-symbol sign flips (C3: EURUSD negative, XAUUSD positive) | Report every cell per symbol, never pooled only. |

Governance patterns adopted (also in [EXTERNAL_REPOS_APPLICABILITY.md](./EXTERNAL_REPOS_APPLICABILITY.md)): freeze before verify, branches partition one event with no selection between them, filters as strata not gates until counts pass, verdict vocabulary, sealed partitions.

## 6. Expected outcome

Most M5-M15 sweep cells on Bybit are expected to fail V0 by arithmetic. FX and gold cells depend on VT
costs that are still open, so they end as unproven stress ranges. B1 and funding carry remain the live
candidates ([PROFIT_FIRST_PLAN.md](./PROFIT_FIRST_PLAN.md)).
