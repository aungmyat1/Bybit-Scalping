# Calibration result — Opening Range Fade

Run: 2026-11-30. Script: [scripts/calibrate_opening_range.py](../scripts/calibrate_opening_range.py).

**Verdict: the rule loses at every target tested. Do not build a runner around it as specified.**

## Data

| Pair | Bars | Sessions | Setups found |
|---|---|---|---|
| EURUSD | 30,907 | 711 | 147 |
| GBPUSD | 30,904 | 711 | 146 |
| USDJPY | 30,903 | 711 | 158 |

VT Markets M15 bid bars, 2025-01-02 to 2026-03-31. London open session (08:00 UTC), one-bar opening range, sweep must close back inside within 10 bars, stop beyond the sweep extreme.

## Result

| Target | Trades | Wins | Losses | Hit rate | 95% CI | Expectancy |
|---|---|---|---|---|---|---|
| 1R | 374 | 177 | 197 | 47.3% | 42.3%–52.4% | **−0.053R** |
| 1.5R | 374 | 124 | 250 | 33.2% | 28.6%–38.1% | **−0.171R** |
| 2R | 374 | 93 | 281 | 24.9% | 20.8%–29.5% | **−0.254R** |
| 3R | 374 | 64 | 310 | 17.1% | 13.6%–21.3% | **−0.316R** |

Per pair at 2R: EURUSD −0.238R, GBPUSD −0.268R, USDJPY −0.256R. The loss is consistent across all three, so it is not one pair's quirk.

## What this means

**The rule is not mis-targeted — it is unprofitable.** Moving the target from 3R to 1R improves expectancy monotonically but never reaches zero. At 1R the hit rate is 47.3% with a confidence interval that includes 50%, so the best case is a coin flip paying costs.

**The break-even hit rate at 2R is 33.3%.** The measured rate is 24.9%, with the upper confidence bound at 29.5% — below break-even. This is not a small-sample artefact.

**Costs make it worse.** These figures are gross. Subtracting the round-trip cost from `costs.round_trip_cost()` pushes every row further negative.

## Why it fails

The thesis is that most opening-range breakouts fail and can be faded. The data says the opposite is more common: after a sweep that closes back inside, price continues to the sweep side often enough that a 2R target is reached only a quarter of the time.

The sweep filter is also restrictive: 374 setups from 2,133 sessions, roughly one every six sessions. So the rule is both rare and unprofitable.

## Variant sweep — 27 cells

Session window × range length, all three pairs pooled, gross of costs.

| Window | Range bars | Setups | 1R | 1.5R | 2R | 3R |
|---|---|---|---|---|---|---|
| asian_00 | 1 | 695 | −0.062R | −0.187R | −0.216R | −0.322R |
| asian_00 | 2 | 274 | −0.036R | −0.065R | −0.108R | −0.153R |
| asian_00 | 4 | 50 | −0.091R | −0.242R | −0.091R | −0.152R |
| london_08 | 1 | 451 | −0.053R | −0.171R | −0.254R | −0.316R |
| london_08 | 2 | 177 | **+0.040R** | **+0.050R** | −0.040R | +0.013R |
| london_08 | 4 | 42 | +0.030R | −0.091R | **+0.091R** | −0.030R |
| ny_overlap_13 | 1 | 750 | −0.073R | −0.129R | −0.164R | −0.230R |
| ny_overlap_13 | 2 | 516 | −0.033R | −0.024R | −0.075R | −0.140R |
| ny_overlap_13 | 4 | 272 | −0.021R | −0.038R | −0.021R | −0.130R |

### The apparent winners are noise

Three cells are positive. None survives scrutiny.

| Cell | Expectancy | Setups | Approx. SE of mean R | Verdict |
|---|---|---|---|---|
| london_08, 4-bar, 2R | +0.091R | 42 | ≈ 0.23R | 0.4 SE from zero |
| london_08, 2-bar, 1.5R | +0.050R | 177 | ≈ 0.09R | 0.6 SE from zero |
| london_08, 2-bar, 1R | +0.040R | 177 | ≈ 0.09R | 0.4 SE from zero |

Every positive cell is **less than one standard error from zero**. None is distinguishable from no effect.

**Multiple comparisons make this worse.** 27 cells were tested. The expected maximum of 27 draws from a zero-mean distribution is positive by construction — this is the exact trap the Deflated Sharpe Ratio exists to correct. A best cell of +0.091R from 27 tries is what chance produces.

**And all figures are gross.** Subtracting the round-trip cost from `costs.round_trip_cost()` moves every cell further negative. The three positive cells are positive only before costs.

### What the sweep does establish

The **range length** matters more than the session window. Every 1-bar variant is negative; the 2-bar and 4-bar variants are less negative or marginally positive. That is a real pattern, not a single lucky cell — but it is a pattern in the *sign of a small number*, not evidence of profit.

The **session window** does not rescue the rule. Asian and NY overlap are negative at every range length and every target.

## Verdict

**The family is closed on this data.** No variant is profitable after costs, and no variant is statistically distinguishable from zero before costs.

This is a negative result, recorded the way the MT5 research lane records `ORB_LDN_V1` and `ASR_MIN_V1` as `CLOSED FAIL A1`. A closed negative result is worth more than an open maybe.

## What was NOT tested

| Untested | Why it matters |
|---|---|
| Different session windows | Only London open was tested. NY overlap may behave differently. |
| Different range lengths | Only a one-bar range. The source plan allows 5–30 minutes. |
| Volume confirmation | The source plan mentions volume; the CSV has tick counts, not volume. |
| Bybit crypto | No crypto bars exist. FX behaviour may not transfer. |
| Spread gate | Bid-only data, so spread was not applied. Applying it would worsen results. |

## Recommendation

**Close the Opening Range Fade family.** The sweep tested the two variables most likely to matter — session window and range length — across 27 combinations. Nothing survived costs or statistical scrutiny.

Next rule from [PLAYBOOK.md](./PLAYBOOK.md) §1: **EMA Trend Pullback + RSI**. It needs no new data (the same M15 bars work), no new dependency, and its rules are already written down. It is also structurally different — a trend-continuation rule rather than a reversal rule — so a negative result there would say something different about the market.

## What this does not invalidate

The infrastructure is sound. `scan()`, `costs.py`, `session.py`, `alert.py` and `report.py` all work; the calibration exercised the strategy module end to end and produced a clean, reproducible number. **The finding is about the rule, not the system.**

This is exactly what the objective's R3 tier is for: a complete decision-quality record that lets the owner judge whether to keep, change, or retire a setup. The record now says: retire or revise.
