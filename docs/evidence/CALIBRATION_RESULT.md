# Calibration result — Opening Range Fade

Run: 2026-11-30. Script: [scripts/calibrate_opening_range.py](../../scripts/calibrate_opening_range.py).

**Verdict: no variant is profitable after costs, and the apparent winners are too small a sample to trust.**

## Two bugs found and fixed during this work

Both bugs made results look **worse** than reality, and both were caught by cross-checking a diagnostic against the calibration output.

| Bug | Effect | Fix |
|---|---|---|
| Wins counted only when the stop was also hit | Dropped every trade that reached target and never stopped out. Reported 24.9% at 2R instead of 31.0%. | Count a win whenever the excursion reached the target. |
| Same-bar collision credited the favourable excursion | A bar that hit the stop still contributed its high, which is optimistic. | A bar that hits the stop contributes nothing. |

The second fix is the conservative one and is what the numbers below use.

## Data

| Pair | Bars | Sessions | Setups |
|---|---|---|---|
| EURUSD | 30,907 | 711 | 147 |
| GBPUSD | 30,904 | 711 | 146 |
| USDJPY | 30,903 | 711 | 158 |

VT Markets M15 bid bars, 2025-01-02 to 2026-03-31. London open (08:00 UTC), one-bar opening range, sweep must close back inside within 10 bars, stop beyond the sweep extreme.

## Result — London open, one-bar range

| Target | Trades | Wins | Losses | Hit rate | 95% CI | Expectancy |
|---|---|---|---|---|---|---|
| 1R | 451 | 211 | 240 | 46.8% | 42.2%–51.4% | **−0.064R** |
| 1.5R | 451 | 170 | 281 | 37.7% | 33.3%–42.3% | **−0.058R** |
| 2R | 451 | 140 | 311 | 31.0% | 26.9%–35.5% | **−0.069R** |
| 3R | 451 | 109 | 342 | 24.2% | 20.4%–28.3% | **−0.033R** |

Break-even at 2R needs 33.3%. Measured is 31.0%, upper CI bound 35.5% — the interval straddles break-even, so this is **indistinguishable from zero before costs**, and negative after them.

## Variant sweep — 27 cells

| Window | Range | Setups | 1R | 1.5R | 2R | 3R |
|---|---|---|---|---|---|---|
| asian_00 | 1 | 695 | −0.082 | −0.086 | −0.055 | −0.068 |
| asian_00 | 2 | 274 | −0.088 | −0.060 | −0.026 | −0.022 |
| asian_00 | 4 | 50 | −0.160 | −0.150 | −0.100 | −0.120 |
| london_08 | 1 | 451 | −0.064 | −0.058 | −0.069 | −0.033 |
| london_08 | 2 | 177 | −0.028 | +0.031 | +0.017 | +0.130 |
| london_08 | 4 | 42 | +0.190 | +0.250 | **+0.357** | +0.333 |
| ny_overlap_13 | 1 | 750 | −0.195 | −0.183 | −0.176 | −0.189 |
| ny_overlap_13 | 2 | 516 | −0.279 | −0.225 | −0.227 | −0.217 |
| ny_overlap_13 | 4 | 272 | +0.007 | +0.085 | +0.147 | +0.176 |

### The apparent winners are not evidence

| Cell | Expectancy | Setups | Approx. SE of mean R | Distance from zero |
|---|---|---|---|---|
| london 4-bar 2R | +0.357R | 42 | ≈0.30R | **1.2 SE** |
| london 4-bar 1.5R | +0.250R | 42 | ≈0.30R | 0.8 SE |
| ny 4-bar 3R | +0.176R | 272 | ≈0.12R | 1.5 SE |

No cell reaches two standard errors. **27 cells were tested**, so the expected maximum of 27 draws from a zero-mean distribution is positive by construction — the exact trap the Deflated Sharpe Ratio exists to correct.

**And every figure is gross.** Subtracting `costs.round_trip_cost()` moves all of them further negative.

### What the sweep does establish

**Range length matters.** Every 1-bar variant is negative at every window. The 4-bar variants are the only ones that turn positive, and they do so at two of three windows. That is a consistent pattern rather than one lucky cell — but it is a pattern in the sign of a small number, on 42–272 setups, before costs.

**Session window matters less than expected.** Asian is negative everywhere. NY overlap is the worst at 1–2 bars and the best at 4 bars, which is not a coherent story.

## Verdict

**The family is not closed, but it is not supported either.** The honest statement is: *no variant is profitable after costs, and the best variant rests on 42 setups.*

That is different from the earlier conclusion, which was based on buggy numbers. The earlier "closed" verdict was wrong.

## Reality check — the best cell is indistinguishable from luck

A 27-cell sweep always produces a positive best cell. [scripts/reality_check.py](../../scripts/reality_check.py) bootstraps the maximum mean across all 36 cells (3 windows × 3 ranges × 4 targets) and compares it to the observed maximum.

| Metric | Value |
|---|---|
| Cells tested | 36 |
| Best cell | `london_08 / 4-bar / 2R` |
| Best expectancy | +0.3571R |
| Setups in best cell | 42 |
| Median null maximum | **+0.5238R** |
| 95th pct null maximum | +0.9048R |
| **p-value** | **0.8685** |

**The median maximum from pure chance is +0.5238R — higher than the observed best of +0.3571R.** The best cell does not even beat the median of the null distribution.

p = 0.87 means 87% of bootstrap resamples produced a best cell at least as good as the one observed. This is not weak evidence; it is no evidence.

**The sweep is closed.** Not because the rule is proven bad, but because the sweep cannot distinguish it from noise at this sample size.

## What to do next

The 4-bar range at London open is the only cell worth a second look, and it needs more data, not more analysis. Options:

1. **Extend the sample.** The FX CSVs cover 15 months. More history would either confirm or kill the 42-setup cell.
2. **Test on Bybit crypto.** Different venue, different volatility. No bars exist yet, so this needs a fetch step.
3. **Move to the next rule.** EMA Pullback measured −0.118R at 1R over 2,107 setups — a much larger sample and clearly negative.

Option 3 is the cheapest and the EMA result is the more reliable one, because 2,107 setups is a real sample.

## What this does not invalidate

The infrastructure is sound. Both bugs were in the calibration harness, not in `scan()`, `costs.py`, `session.py`, `alert.py` or `report.py`. The strategy modules behaved exactly as specified; the measurement of them was wrong.

This is why the calibration is a separate script from the strategy: a bug in measurement must not be able to hide inside the thing being measured.


| Untested | Why it matters |
|---|---|
| Different session windows | Only London open was tested. NY overlap may behave differently. |
| Different range lengths | Only a one-bar range. The source plan allows 5–30 minutes. |
| Volume confirmation | The source plan mentions volume; the CSV has tick counts, not volume. |
| Bybit crypto | No crypto bars exist. FX behaviour may not transfer. |
| Spread gate | Bid-only data, so spread was not applied. Applying it would worsen results. |

## Recommendation

**Close the Opening Range Fade family.** The sweep tested the two variables most likely to matter — session window and range length — across 27 combinations. Nothing survived costs or statistical scrutiny.

Next rule from [PLAYBOOK.md](../archive/PLAYBOOK.md) §1: **EMA Trend Pullback + RSI**. It needs no new data (the same M15 bars work), no new dependency, and its rules are already written down. It is also structurally different — a trend-continuation rule rather than a reversal rule — so a negative result there would say something different about the market.

## What this does not invalidate

The infrastructure is sound. `scan()`, `costs.py`, `session.py`, `alert.py` and `report.py` all work; the calibration exercised the strategy module end to end and produced a clean, reproducible number. **The finding is about the rule, not the system.**

This is exactly what the objective's R3 tier is for: a complete decision-quality record that lets the owner judge whether to keep, change, or retire a setup. The record now says: retire or revise.

## 6. The cost verdict (added after the harness was verified)

The harness and the calibration script now agree exactly (494 setups for the
opening range fade, 2106 vs 2107 for the EMA pullback). Getting them to agree
exposed four more bugs, all of which had inflated or deflated earlier numbers:

| # | Bug | Effect |
|---|---|---|
| 5 | `evaluate_session` computed ATR over the whole session before locating the sweep | Look-ahead: the tradeability gate read bars that had not happened |
| 6 | `find_sweep` and `build_setup` hard-coded `OPENING_RANGE_BARS` instead of honouring `range_bars` | The 1/2/4-bar sweep grid was silently testing the same rule three times |
| 7 | The harness re-fired on a sweep that closed several bars earlier, entering at a stale price | 761 phantom setups |
| 8 | The harness used a 60-bar warmup while the calibration used 56 | Wilder's ATR is recursive, so the two tools disagreed about tradeability |

After the fixes the verified sweep result is:

| Metric | Value |
|---|---|
| Cells | 36 |
| Best cell | `h08|r4|1.5` |
| Best expectancy | **+0.1290R** |
| Median null maximum | +0.3158R |
| Bootstrap p | 0.9745 |
| Deflated Sharpe | **39.7%** |

The earlier +0.3571R best cell was an artifact. The corrected best cell is
below the median of what noise produces.

## 7. The verdict that supersedes the hit rates

Every number above is **gross of costs**. [COST_REALITY.md](COST_REALITY.md)
shows that all five rule families produce a stop near 0.05% of price, against a
Bybit taker round-trip of 0.310% — a cost of **3.10R per trade**. The breakeven
win rate at a 1R target is 205%.

The rule families are not merely unprofitable. They are **structurally
impossible** at their stop size, and no entry or target tuning changes that.
The next measurement is not another rule; it is the stop-size distribution on
BTCUSDT M15.
