# BTCUSDT stop-size distribution

The measurement that decides whether any scalp rule can clear Bybit's
fees. Stops are the Opening Range Fade's own stop distance as a
fraction of entry, on real BTCUSDT M15 bars.

Setups measured: 222

| Statistic | Stop as % of price |
|---|---|
| Minimum | 0.012% |
| 25th percentile | 0.095% |
| **Median** | **0.172%** |
| 75th percentile | 0.309% |
| Maximum | 0.989% |

## Against the viability floors

| Path | Required stop | Setups clearing it |
|---|---|---|
| Taker | 2.067% | 0 (0.0%) |
| Maker | 0.533% | 16 (7.2%) |

**The maker path is closed at this timeframe.** The median stop of 0.172% is below the 0.533% floor, so the runner will correctly block most candidates.

## Cost in R at the median stop

| Path | Cost in R | Breakeven win rate at 2R |
|---|---|---|
| Taker | 1.81R | 93.6% |
| Maker | 0.47R | 48.9% |


## Timeframe comparison — the answer to "which timeframe"

The same rule, same cost model, three timeframes of real BTCUSDT bars:

| Timeframe | Setups | Median stop | 75th pct | Max | Clearing the 0.533% maker floor |
|---|---|---|---|---|---|
| M15 | 222 | 0.172% | 0.309% | 0.989% | 16 (7.2%) |
| H1 | 280 | 0.301% | 0.559% | 2.813% | 74 (26.4%) |
| **H4** | 240 | **0.955%** | 1.683% | 5.584% | **167 (69.6%)** |

**H4 is the only timeframe where the maker path is open.** The median H4 stop
of 0.955% is 1.8x the 0.533% floor, and 69.6% of setups clear it. At M15 only
7.2% clear it, and at H1 only 26.4%.

This is not a tuning result. It is the arithmetic of the venue: a stop must be
wide enough that the round-trip fee is a minority of the risk, and only the H4
wick is wide enough on BTCUSDT.

### What this means for the objective

The objective's "scalping" framing assumed a short holding period. H4 stops
imply a holding period of hours to days, not minutes. That is a **swing**
trade, not a scalp, and the objective should say so rather than pretend
otherwise.

Two honest options:

1. **Accept the timeframe change.** Retarget the objective from scalping to
   short-term swing trading on H4, where the cost arithmetic works. The
   infrastructure built so far — spec, runner, faults, management, exposure —
   is timeframe-agnostic and carries over unchanged.
2. **Keep scalping and accept the taker path.** The taker floor is 2.067%,
   which no timeframe below H4 reaches. This option does not exist.

Option 2 is not available, so the choice is really between option 1 and
abandoning the project. Option 1 is the only one consistent with the evidence.

### The measurement is now reproducible

`scripts/fetch_bars.py` stores the raw response, writes the CSV, and records
the SHA-256 of both in a manifest. The three datasets:

| Dataset | Rows | SHA-256 (first 16) |
|---|---|---|
| BTCUSDT M15, 400 days | 38,999 | `6a713ef45f6825b0` |
| BTCUSDT H1, 400 days | 9,999 | `3d8defbe404ddb45` |
| BTCUSDT H4, 400 days | 2,999 | `64341eec10cc26c8` |

The unclosed final bar is excluded from every dataset, because its close is the
last traded price rather than a settled close.
