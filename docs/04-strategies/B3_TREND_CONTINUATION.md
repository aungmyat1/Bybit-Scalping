# B3: BTCUSDT trend continuation (breakout and retest), funnel draft

Status: **candidate draft, not run.** No rule is implemented, no backtest
exists and no trial is in the ledger. Adding B3 as a return source in
[OBJECTIVE.md](../01-charter/OBJECTIVE.md) is an owner decision.

Source: Sample 2 in
[FUNNELIZATION_SAMPLE.md](../03-methodology/FUNNELIZATION_SAMPLE.md), adapted to
this project's cost reality.

All thresholds below are research hypotheses, not optimized values. Each
variant run later counts as a ledger trial.

**Data provenance note.** No B3 result exists. The `0.552R` (M15), `0.263R` (H1)
and `0.120R` (H4) cost readings quoted below come from the **retired scalping
feasibility experiment** ([SCALPING_CLOSURE.md](SCALPING_CLOSURE.md)), at that
experiment's stops and on that experiment's data. They are not B3 evidence, and the
H4 reading does not show that B3 is feasible. M5 was not measured in that grid
(see [TREND_FAMILY_COMPARISON.md](TREND_FAMILY_COMPARISON.md) §3).

## Adaptation

| Sample (M5 entry) | B3 draft | Reason |
|---|---|---|
| H1 trend / M15 structure / M5 entry | **H4 trend / H1 structure / H1 entry** | The retired scalping experiment measured a V0 **fail** at M15 (0.552R against a 0.15R limit) and a V0 **pass** at H4 (0.120R). M5 was not measured there. The draft chooses H1 entry on that cost evidence, not on a B3 result and not on a measured M5 comparison. |
| Cost check implicit | **Preliminary cost screening before the trigger; definitive cost admission only after a causal entry reference and initial stop exist** | An early screen can only use what is causally available at that point. It cannot be a definitive rejection while the entry and stop are still unspecified (see §1a and §1c). |
| Tick volume | Exchange volume (Bybit bars) | Crypto has real volume |
| Bid/ask, order book | `costs-v1` (fees, spread, slippage) + funding history | No quote history is stored |
| Breakout + retest and EMA pullback | **Breakout + retest only** | The sample's recommendation. EMA pullback stays separate (`strategy/ema_pullback.py`) |

Data on disk: `data/BTCUSDT_240m_bars.csv`, `data/BTCUSDT_60m_bars.csv`,
`data/BTCUSDT_funding.csv`.

## Funnel stages

Every stage below is an **unresolved hypothesis**, not a decided rule. Where the
entry reference, stop, trigger or fill semantics are not yet specified, the stage
inherits that gap and is labelled accordingly.

Market condition (opportunity window):

| Stage | Rule (hypothesis) | Rejection reason | Contract status |
|---|---|---|---|
| F1 Trend context | H4 close above EMA 50 and EMA 50 rising (mirror for shorts) | `NO_TREND` | H4 swing availability is **unresolved**; causal H4 swing confirmation is required before this can be definitive (§1d) |
| F2 Breakout | H1 close above the prior H4 swing high | `NO_BREAKOUT` | dependent on the same causal H4 swing question |
| F3 Retest location | Price returns to the breakout zone within N H1 bars without closing back below it | `NO_RETEST` / `RETEST_FAILED` | retest completion is only causal at a **closed bar**; N is unresolved |

Rules, cost handling, and admission:

| Stage | Rule (hypothesis) | Rejection reason | Contract status |
|---|---|---|---|
| F0a Preliminary cost screening (optional, after F3) | Screen the stop width still being formed against `costs-v1`. Result is **unresolved** while the entry reference and initial stop are not causally defined | none — a screen cannot reject definitively here | preliminary only; not a definitive rejection (§1a) |
| F4 Trigger | H1 higher low then a close above the retest high | `NO_TRIGGER` | trigger timing and closed-bar confirmation **unresolved** |
| F5 Confirmation | Relative volume ≥ 1.2 on the trigger bar | `LOW_RVOL` | RVOL definition on exchange volume **unresolved** |
| F6 Geometry | Stop below the retest low; target is the prior H4 liquidity high, known at signal time; net R:R ≥ 1.5 | `RR_TOO_LOW` | initial stop and any buffer **unresolved**; R:R floor is an untuned hypothesis |
| F0b Definitive cost admission | Only once a causal entry reference **and** the initial stop exist: compare the modeled round-trip cost against the applicable limit | `BELOW_COST_FLOOR` | boundary behaviour across the three code paths is an **open contract decision** (§1c). Aggregate V0 is a different, population-level test |
| F7 Entry | Order type, reference price and fill semantics per the execution contract | `NO_FILL` | **unresolved**: `costs-v1` is a fee/slippage model, not a fill simulator (§1b). Fill assumptions are a separate execution-contract requirement |
| F8 Outcome | Stop, target or time exit after M H1 bars; censored trades reported separately | — | M, and gap handling around the stop, **unresolved** (§1d) |

F0a is optional and may be skipped; F0b is the admission check and cannot run
before F6. Neither F0a nor F0b replaces aggregate V0 feasibility, which uses a
population-level **median** stop over a whole strategy/timeframe and is not a
per-opportunity admission (§1a).

**Never widen a stop to clear a cost boundary.** A widened stop changes the
strategy's risk definition; it is a different variant and a different trial, not a
cost fix.

Opportunity identity: one opportunity per closed H1 bar. The scan already
records `NO_SETUP` per bar.

Stand-in outcome for rejected candidates: proposed as a fixed-horizon R using the
same stop geometry, plus MFE and MAE. It is **not yet defined** in a frozen form;
the definition has to be written before any run, and this draft is not that
definition.

Variables, at most two to three per layer with coarse steps:

| Layer | Variables |
|---|---|
| Market condition | EMA period 50 / 100 / 200; retest window N 3 / 6 / 12 |
| Rules | RVOL 1.0 / 1.2 / 1.5; R:R floor 1.5 / 2.0 |
| Engine | None. The engine stays fixed. |

## Not authorized

D31 authorizes no research campaign and no rule-removal experiment. D35 adds no
execution authority either: B3's 8 child slots are **planned, not reserved**, and
a reference to them is not permission to run
([TREND_FAMILY_COMPARISON.md](TREND_FAMILY_COMPARISON.md) §4). Before any
real-data run, the owner must:

1. Add B3 as a candidate.
2. Authorize development.
3. Name the protected population (OD-3). The OD-3 audit found
   `NO_PROTECTED_VERIFICATION_POPULATION_ESTABLISHED`
   ([OD3_EXPOSURE_AUDIT.md](../06-plans/OD3_EXPOSURE_AUDIT.md)), so this step
   requires a population to be established and protected first. OD-5 stays deferred.

Funnelization is a diagnostic; verification of any edge is a separate
procedure ([GATES.md](../03-methodology/GATES.md)). No B3 backtest exists and no
B3 trial is in the ledger.

## Backtest plan (adapted from an owner-supplied plan, 2026-12-03)

The source plan was written for the ag-edgelab repo. It proposes BTCUSDT, an
M5 primary timeframe, taker/taker execution, 2023-2026 data and gates G0 to
G11. What follows keeps what fits this project and states what changes.

### 1. Cost check: the plan's M5 taker baseline demands a stop width the plan's own example does not meet

The cost model is `costs-v1` (`src/bybit_ai_exec/costs.py`): maker 0.020%,
taker 0.055%, slippage 0.10% per side for taker, 0.02% for limit. V0 allows at
most 0.15R of cost, so stop distance ≥ round-trip cost ÷ 0.15.

| Execution | Round-trip cost | Minimum stop for V0 |
|---|---:|---:|
| Taker / taker (the plan's baseline) | 0.310% | **≈ 2.0667%** of price |
| Maker entry / taker exit | 0.195% | 1.30% |
| Maker / maker | 0.080% | **≈ 0.5333%** of price |

The figures come from `round_trip_cost()`: 0.0008 / 0.00195 / 0.0031 as fractions
of notional, divided by 0.15. They are cost-model outputs, not measurements.

The plan's own example: a $400 stop at $80,000 is 0.5% of price. That gives
0.22R in fees plus 0.04R in slippage, about 0.26R, which fails V0 even on the
plan's lighter 1 bp slippage. Under `costs-v1` it would be about 0.62R.

Whether M5 stops in practice clear that floor is **not measured here**. M5 was not
in the cited feasibility grid. The cost table above establishes only the required
stop widths under the stated execution assumptions; it says nothing about how wide
M5 stops actually are. B3's own feasibility therefore remains **untested** until
its causal entry-and-stop contract is settled (§1a–§1d) and an evaluation is
separately authorized. B3 keeps H4 trend / H1 structure / H1 entry as a draft
choice, not a validated one, and the cost check stays split: optional preliminary
screening (F0a) early, definitive admission (F0b) only after a causal entry
reference and initial stop exist.

`costs-v1` already uses 10 bp per side of taker slippage, more conservative than
the plan's 1 bp / 3 bp. The plan's 1 bp and 3 bp scenarios may be reported as
sensitivities only. They never replace `costs-v1`.

#### 1a. Three different cost checks, and they must not be confused

The single phrase "cost check" hides three different operations. Only the middle
one is a per-opportunity entry admission.

| Check | When it can run | Its inputs | What it does **not** mean |
|---|---|---|---|
| **Preliminary cost screening** | optionally, before any entry exists | only information causally available at that moment — e.g. a candidate stop width and `costs-v1` | it does not imply a final executable entry or stop; if the required inputs are not yet specified, the screening result is **unresolved**, not a pass |
| **Definitive executable cost check** | only once a causally defined entry reference **and** initial stop exist | the causally defined entry reference, the initial stop, and the modeled round-trip cost | it does not imply a fill will occur, and it does not settle funding by itself |
| **Aggregate V0 feasibility** | per strategy/timeframe, over a population | the population-level **median** stop and a round-trip cost | it is not per-opportunity entry admission; a family can pass V0 in aggregate and still reject most individual opportunities |

The distinction matters because a B3 setup has no executable entry until the
retest and trigger complete. Screening before that point can only be
preliminary, and it must be labelled unresolved where required inputs are absent.

#### 1b. `round_trip_cost()` is not a fill simulator

`round_trip_cost()` returns a fraction of notional: fees plus assumed slippage on
each side. It does not model queue position, partial fills, missed maker fills,
latency, or funding settlement. Fees are a schedule assumption (`MAKER_FEE`,
`TAKER_FEE` in `costs.py`), slippage is an assumption (`SLIPPAGE`,
`LIMIT_SLIPPAGE`), and funding is an input the caller supplies, not something the
cost function derives. A cost pass therefore says "the modelled round trip is a
minority of the risk at this stop", nothing more.

#### 1c. Boundary inconsistency, recorded and not resolved here

Three code paths answer the same "is the cost acceptable?" question and disagree
at the exact boundary:

| Path | Boundary behaviour |
|---|---|
| `gates.v0_feasibility` | `cost_r <= cap` → PASS, so exactly 0.15R **passes** |
| `costs.check_stop_viability` | `cost_r >= max_cost_r` → rejected, so exactly 0.15R **fails** |
| `costs.evaluate` | `fr > limit` rejects, so exactly 0.15R **does not** fail on the fee-floor comparison; note that `evaluate` has a **separate** net-EV condition (`ev < min_net_ev_r`) which can still reject the same setup for a different reason |

A stop sitting exactly on the cost floor therefore gets **different** answers
depending on which function a caller uses: `v0_feasibility` passes it,
`check_stop_viability` rejects it, and `evaluate` admits it on the fee-floor test
but can still reject it on the separate net-EV test. This is recorded as an open
B3 contract decision. It is **not** resolved here: no threshold is changed, no code
is edited, and no new boundary value is invented. Whoever drafts the B3 execution
contract must choose one behaviour explicitly and state which function is
authoritative for definitive admission.

#### 1d. Unresolved contract requirements for B3

A definitive executable cost check cannot be specified until each item below is
fixed in the B3 contract. None of them is decided in this document.

| Requirement | Why it blocks a definitive check |
|---|---|
| Closed-bar retest completion | the retest is only complete at a bar close; entries inside the bar would use future information |
| Causal H4 swing availability | the breakout reference swing must be confirmed before it is used; a swing still forming is not causal |
| Trigger timing | which H1 close triggers entry, and whether the entry is next-bar or at-level |
| Initial stop and buffer | the stop price, the structural reference, and any buffer are needed before any cost-in-R can be computed |
| Entry order and reference price | limit vs market, and the price the cost is measured from |
| Fill assumptions | whether the modeled fill is maker or taker, and what happens when a maker order does not fill |
| Gap handling | a bar that gaps through the stop or entry changes realised cost and R |
| Cost recheck timing | whether the cost is checked once at signal time or again at fill, and what happens if the model changed in between |

**Never widen a stop to obtain a cost pass.** A stop widened to clear the floor
is a different strategy with a different risk definition, and it is a new trial,
not a cost fix.

The V0 table above is aggregate feasibility. Per-opportunity admission needs
1a-1d settled.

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

### 3. Partitions: OD-3 has already run and established no population

The source plan proposes these periods:

| Partition | Period |
|---|---|
| DEV | 2023-2024 |
| Validation | 2025 |
| Sealed holdout | 2026 to 30 Nov |

These are **source-plan proposals, not admitted protected populations.** OD-3 is
not pending: the audit is complete and its verdict is
`NO_PROTECTED_VERIFICATION_POPULATION_ESTABLISHED`
([OD3_EXPOSURE_AUDIT.md](../06-plans/OD3_EXPOSURE_AUDIT.md), D31). The recorded
rationale stands:

- The B1 grid already used the full BTC H4 history, so 2025-2026 is documented as
  **exposed for H4**. That exposure is cited for H4 specifically; it is **not**
  evidence that H1 has the same exposure, and H1 exposure is not asserted here.
- Refreshed data bytes do not restore unseen status.
- `UNKNOWN != UNSEEN`: a period nobody has recorded examining is not thereby
  unused.
- Future D16 B1 evidence is not automatically inherited by new children.
- Purge/embargo at partition boundaries (T-V1, D32) applies whenever a population
  is eventually named.

The next work is therefore **population establishment** — identifying a claim,
instrument, data identity and interval, auditing prior exposure, and registering
protection — followed by a separate explicit OD-5 decision. It is not a repeat of
an unperformed audit. OD-5 remains deferred.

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

- M5 primary timeframe and the taker/taker baseline: the plan's own 0.5% stop example
  fails V0 under `costs-v1`, and the required 2.0667% stop is not established for M5
  (M5 was not measured, §1)
- Risk-per-trade and drawdown limits (owner-managed)
- The five-week timeline and the ag-edgelab file layout
- The SaaS idea (out of scope)

### 8. Next step: report-only inspection, then separately scoped drafting

Two different activities, which must not be described as one:

**Report-only inspection (no repository mutation).** An independent reviewer may,
read-only:

1. Confirm what the existing manifests say about H1/H4 bar and funding coverage and
   gaps, and what they do not say.
2. Assess whether a stand-in outcome definition for rejected candidates exists and
   whether it was fixed before any run.
3. Assess whether a funnel event-table format exists.
4. Follow up the OD-3 audit's **recorded unresolved requirements** — it has already
   run, so this is follow-up, not an input list for a future audit.

**Separately scoped drafting (each needs its own instruction; not authorized here).**
Writing the stand-in outcome definition into this document, drafting the funnel
event-table format, drafting the EMA pullback contract, and any reservation
registry are document-writing deliverables. They are not report-only and are not
authorized by this draft or by the documentation rework that edited this file.
D35 authorizes only the EMA pullback contract draft, and even that needs its own
card.

Editing a document is never "read-only". No backtest, no file changes outside a
future card's scope, no new data. Development runs wait for B3 to be added as a
candidate, for development authority, and for a protected verification population
to be established before OD-5.

Family comparison and experiment design: [TREND_FAMILY_COMPARISON.md](TREND_FAMILY_COMPARISON.md).
