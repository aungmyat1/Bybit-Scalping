# B2: H1 compression breakout

Status: candidate, not run. No rule is implemented, no backtest exists, no trial is in the ledger.
Source of truth: [METHOD_DECISION.md](METHOD_DECISION.md) (scorecard row B2) and [COST_REALITY.md](../evidence/COST_REALITY.md).

## 1. What is recorded

| Item | Value | Source |
|---|---|---|
| Family | H1 compression breakout (breakout continuation) | METHOD_DECISION.md section 1 |
| Holding | Hours to days | METHOD_DECISION.md |
| Typical stop | 0.3% to 0.6% of price | METHOD_DECISION.md |
| V0 cost | Marginal | METHOD_DECISION.md |
| V1 sample | Not run | METHOD_DECISION.md |
| V2 and later | Not run | METHOD_DECISION.md |
| Verdict | Not started | METHOD_DECISION.md |
| Priority | Third of three profit sources; after V0 and V1 checks | [PROFIT_FIRST_PLAN.md](../06-plans/PROFIT_FIRST_PLAN.md) |
| Code | None. There is no `strategy/` module for B2 | `src/bybit_ai_exec/strategy/` |
| Data | `data/{BTC,ETH,SOL}USDT_60m_bars.csv` exist | `data/` |

## 2. Why V0 is marginal

[COST_REALITY.md](../evidence/COST_REALITY.md) gives cost in R as round-trip cost
divided by stop fraction. With the maker round trip of 0.080% (`costs.py`):

| Stop (fraction of price) | Maker cost in R (0.080% / stop) |
|---|---:|
| 0.30% | 0.267R |
| 0.40% | 0.200R |
| 0.53% | 0.151R |
| 0.60% | 0.133R |

These values are arithmetic on the two inputs above, not measurements. The V0
limit is 0.15R (`gates.V0_MAX_COST_R`) and COST_REALITY.md derives a minimum stop
of 0.533% of price on the maker path. The 0.3% to 0.6% stop range therefore
straddles the limit: only the wider part of the range passes, and a taker entry
fails at any stop in the range (taker round trip 0.310%).

PROFIT_RESEARCH.md (section 7) says B2 is marginal on cost by construction and
should be pre-registered with a small grid and a cost stress before it is run.

## 3. What is not known

- The definition of "compression" (range percentile, ATR ratio, Bollinger width, box height) is not written anywhere.
- The entry style (stop-entry on the break, close-entry, limit retest) and exit rule are not specified.
- Whether the median stop on BTC/ETH/SOL H1 clears 0.533% has not been measured. A `scripts/stop_distribution.py` run on the H1 files is the first measurement.
- Funding and measured Demo costs are not applied.

## 4. Checks required before any strategy code

| Step | Check | Pass condition |
|---|---|---|
| 1 | Pre-register the rule, grid (small, fixed in advance), kill criteria and cost stress, hash it ([preregistration.py](../../src/bybit_ai_exec/preregistration.py)) | Hash committed before the run |
| 2 | V0: median stop of candidate setups on H1 data, with maker round trip | Cost at median stop at or below 0.15R |
| 3 | V1: sample size and span | At least 100 pooled trades over 3 or more years including a bull and a bear leg |
| 4 | Record every grid cell in the ledger so deflation uses the true trial count | Ledger entry per cell |
| 5 | V2 to V5, in order, stopping at the first non-pass | See [GATES.md](../03-methodology/GATES.md) |
| 6 | Model the signal-bar-close baseline and any LIMIT-entry variant as separate trials | D4 in [DECISIONS.md](../01-charter/DECISIONS.md) |

If V0 fails at the measured median stop, B2 is closed on cost grounds in the same
way the scalping family was ([CLOSED_SCALPING.md](CLOSED_SCALPING.md)); no tuning
of entries changes cost in R (COST_REALITY.md section 3).

Last verified against code: 2026-12-02
