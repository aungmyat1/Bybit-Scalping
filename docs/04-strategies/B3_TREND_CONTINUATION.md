# B3: BTCUSDT trend continuation (breakout and retest), funnel draft

Status: **candidate draft, not run.** No rule is implemented, no backtest
exists and no trial is in the ledger. Adding B3 as a return source in
[OBJECTIVE.md](../01-charter/OBJECTIVE.md) is an owner decision.

Source: Sample 2 in
[FUNNELIZATION_SAMPLE.md](../03-methodology/FUNNELIZATION_SAMPLE.md), adapted to
this project's cost reality.

All thresholds below are research hypotheses, not optimized values. Each
variant run later counts as a ledger trial.

## Adaptation

| Sample (M5 entry) | B3 draft | Reason |
|---|---|---|
| H1 trend / M15 structure / M5 entry | **H4 trend / H1 structure / H1 entry** | M15 cost was 0.552R against a V0 limit of 0.15R; M5 is worse. H4 passes V0 (cost 0.120R). |
| Cost check implicit | **Cost floor as stage F0**, before confirmation | Drop setups whose stop is below the cost floor before spending rules on them |
| Tick volume | Exchange volume (Bybit bars) | Crypto has real volume |
| Bid/ask, order book | `costs-v1` (fees, spread, slippage) + funding history | No quote history is stored |
| Breakout + retest and EMA pullback | **Breakout + retest only** | The sample's recommendation. EMA pullback stays separate (`strategy/ema_pullback.py`) |

Data on disk: `data/BTCUSDT_240m_bars.csv`, `data/BTCUSDT_60m_bars.csv`,
`data/BTCUSDT_funding.csv`.

## Funnel stages

Market condition (opportunity window):

| Stage | Rule (hypothesis) | Rejection reason |
|---|---|---|
| F1 Trend context | H4 close above EMA 50 and EMA 50 rising (mirror for shorts) | `NO_TREND` |
| F2 Breakout | H1 close above the prior H4 swing high | `NO_BREAKOUT` |
| F3 Retest location | Price returns to the breakout zone within N H1 bars without closing back below it | `NO_RETEST` / `RETEST_FAILED` |

Rules:

| Stage | Rule (hypothesis) | Rejection reason |
|---|---|---|
| F0 Cost floor (applied first after F3) | Stop distance ≥ cost floor from `costs-v1` | `BELOW_COST_FLOOR` |
| F4 Trigger | H1 higher low then a close above the retest high | `NO_TRIGGER` |
| F5 Confirmation | Relative volume ≥ 1.2 on the trigger bar | `LOW_RVOL` |
| F6 Geometry | Stop below the retest low; target is the prior H4 liquidity high, known at signal time; net R:R ≥ 1.5 | `RR_TOO_LOW` |

Engine:

| Stage | Rule | Rejection reason |
|---|---|---|
| F7 Fill | Next-bar entry under the `costs-v1` fill model | `NO_FILL` |
| F8 Outcome | Stop, target or time exit after M H1 bars; censored trades reported separately | — |

Opportunity identity: one opportunity per closed H1 bar. The scan already
records `NO_SETUP` per bar.

Stand-in outcome for rejected candidates: a fixed-horizon R using the same stop
geometry, plus MFE and MAE. It is defined before any run and never counted as
a trade.

Variables, at most two to three per layer with coarse steps:

| Layer | Variables |
|---|---|
| Market condition | EMA period 50 / 100 / 200; retest window N 3 / 6 / 12 |
| Rules | RVOL 1.0 / 1.2 / 1.5; R:R floor 1.5 / 2.0 |
| Engine | None. The engine stays fixed. |

## Not authorized

D31 authorizes no research campaign and no rule-removal experiment. Before any
real-data run, the owner must:

1. Add B3 as a candidate.
2. Authorize development.
3. Name the protected population (OD-3).

Funnelization is a diagnostic; verification of any edge is a separate
procedure ([GATES.md](../03-methodology/GATES.md)).

## Backtest plan (adapted from an owner-supplied plan, 2026-12-03)

The source plan was written for the ag-edgelab repo. It proposes BTCUSDT, an
M5 primary timeframe, taker/taker execution, 2023-2026 data and gates G0 to
G11. What follows keeps what fits this project and states what changes.

### 1. Cost check: the plan's M5 taker baseline fails before any backtest

The cost model is `costs-v1` (`src/bybit_ai_exec/costs.py`): maker 0.020%,
taker 0.055%, slippage 0.10% per side for taker, 0.02% for limit. V0 allows at
most 0.15R of cost, so stop distance ≥ round-trip cost ÷ 0.15.

| Execution | Round-trip cost | Minimum stop for V0 |
|---|---:|---:|
| Taker / taker (the plan's baseline) | 0.310% | **2.07%** of price |
| Maker entry / taker exit | 0.195% | 1.30% |
| Maker / maker | 0.080% | 0.53% |

The plan's own example: a $400 stop at $80,000 is 0.5% of price. That gives
0.22R in fees plus 0.04R in slippage, about 0.26R, which fails V0 even on the
plan's lighter 1 bp slippage. Under `costs-v1` it would be about 0.62R.

M5 retest-low stops are usually far below 2%. So B3 keeps H4 trend / H1
structure / H1 entry, and the cost-floor stage F0 stays in place.

`costs-v1` already uses 10 bp per side of taker slippage, more conservative than
the plan's 1 bp / 3 bp. The plan's 1 bp and 3 bp scenarios may be reported as
sensitivities only. They never replace `costs-v1`.

### 2. Data readiness, checked against `data/*_manifest.json`

| Need (from the plan) | Here | Status |
|---|---|---|
| BTCUSDT H4 bars (Bybit kline) | 2020-07 → 2026-12 | ready |
| BTCUSDT H1 bars (Bybit kline) | 2020-11 → 2026-12 | ready |
| BTCUSDT M15 bars (Bybit kline) | 2025-10 → 2026-12 only | too short for 2023-2026 |
| BTCUSDT M5 / 1 m (Bybit) | none (a Binance 5 m proxy covers 2024-01 → 2026-03) | missing; not needed for the H1 design |
| Funding history | 2020-09 → 2026-12 (also ETH, SOL) | ready |
| Mark-price bars | none | missing; needed only for stops triggered on mark price |
| Bid/ask, trades, order book | none | missing; `costs-v1` stands in, labelled as an assumption |
| Instrument spec, fee schedule | fee constants in `costs-v1`; no effective-dated history | gap; record as an assumption |

The H1/H4 design needs **no new download**. The plan's M5 design would need
Bybit 1 m data, which this project does not have.

### 3. Partitions: feed into OD-3, do not decide here

The plan proposes:

| Partition | Period |
|---|---|
| DEV | 2023-2024 |
| Validation | 2025 |
| Sealed holdout | 2026 to 30 Nov |

This is a useful input to OD-3 (naming the protected population). But the
B1 grid already used the full BTC H4 and H1 history, so 2025-2026 is not
untouched for this data. The OD-3 exposure audit must decide which periods
still count as protected. The purge/embargo rule in the plan matches T-V1
(D32).

### 4. Execution rules: already present or to keep

| Plan rule | Here |
|---|---|
| Signals from closed bars only; no fill inside the signal bar | Scan and backtest rule; a static look-ahead check before freeze (T-L1, D32) |
| Stop and target both hit in one bar → stop first | `management.py` already resolves contested bars stop first |
| Fees per fill | `costs-v1` round trip; per-fill notional is a refinement |
| Funding only when the position is held through a settlement, sign by side | Required; use `data/BTCUSDT_funding.csv` timestamps |
| Missing execution data → blocked, never a free fill | Keep (`NOT_EVALUABLE` / `BLOCKED`) |
| Long-only and short-only reported before combining | Keep |

### 5. Gates: map onto the existing gates, no new thresholds

| Plan gate | Project equivalent |
|---|---|
| G0 governance | Owner decision + card (not yet given) |
| G1 data | Data readiness above + manifests |
| G2 causality | T-L1 static look-ahead check |
| G3 / G4 sample | Sample floor (OD-b, still open) |
| G5 net expectancy | V2 (mean > 0, bootstrap lower bound > 0, DSR ≥ 0.95) |
| G6 cost robustness | V0 + `costs-v1`; 1 bp / 3 bp as sensitivities |
| G7 regime | Stability and regime checks in verification |
| G8 risk (10% drawdown, 0.125% risk per trade) | **Not adopted.** Risk sizing and limits are owner-managed. |
| G9 / G10 validation, holdout | Verification after freeze (T-X9), one pass, on the OD-3 population |
| G11 demo readiness | Existing R1/R2 gates and the owner's `CONFIRM` |

### 6. Outputs: map onto this repo

| Plan artifact | Here |
|---|---|
| `data_manifest.json` | `data/*_manifest.json` |
| `strategy_contract.json` | a frozen spec in `specs/` + sha256 (at freeze only) |
| `event_table.jsonl` (every opportunity and its stage outcome) | new: the funnel event table, with a rejection reason per stage |
| `trades.jsonl` gross/net R, fills, funding ledger | backtest report fields; gross and net R with each cost component |
| `stress_report.json` | cost sensitivities |
| `acceptance_matrix.json` | gate results from `gates.py` |

The plan's file paths (`src/ag_edgelab/...`) belong to the other repository and
are not used here.

### 7. Dropped from the plan

- M5 primary timeframe and the taker/taker baseline (fails the cost check, §1)
- Risk-per-trade and drawdown limits (owner-managed)
- The five-week timeline and the ag-edgelab file layout
- The SaaS idea (out of scope)

### 8. Next step (needs owner approval)

Run a read-only **B3 D0 readiness check**:

1. Confirm the H1/H4 bar and funding coverage and gaps for the chosen periods.
2. Write the stand-in outcome definition for rejected candidates.
3. Draft the funnel event-table format.
4. List the inputs the OD-3 exposure audit needs.

No backtest, no file changes outside docs, no new data. Development runs wait
for B3 to be added as a candidate, development authority, and OD-3.

Family comparison and experiment design: [TREND_FAMILY_COMPARISON.md](TREND_FAMILY_COMPARISON.md).
