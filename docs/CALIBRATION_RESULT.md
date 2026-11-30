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

## What was NOT tested

| Untested | Why it matters |
|---|---|
| Different session windows | Only London open was tested. NY overlap may behave differently. |
| Different range lengths | Only a one-bar range. The source plan allows 5–30 minutes. |
| Volume confirmation | The source plan mentions volume; the CSV has tick counts, not volume. |
| Bybit crypto | No crypto bars exist. FX behaviour may not transfer. |
| Spread gate | Bid-only data, so spread was not applied. Applying it would worsen results. |

## Recommendation

**Do not build the runner around this rule.** Options, in order of cost:

1. **Test the variants above** before abandoning the family. The session window and range length are the two most likely to matter, and both are cheap to sweep with the existing script.
2. **Test a different rule** from [PLAYBOOK.md](./PLAYBOOK.md) §1 — EMA Pullback + RSI is the next simplest and needs no new data.
3. **Accept that this family does not work on FX** and record it as a closed negative result, the way the MT5 research lane records `ORB_LDN_V1` and `ASR_MIN_V1` as `CLOSED FAIL A1`.

Option 1 is the cheapest next step: the script already loads the bars, and a session-window sweep is a loop over `SESSION_START_HOUR`.

## What this does not invalidate

The infrastructure is sound. `scan()`, `costs.py`, `session.py`, `alert.py` and `report.py` all work; the calibration exercised the strategy module end to end and produced a clean, reproducible number. **The finding is about the rule, not the system.**

This is exactly what the objective's R3 tier is for: a complete decision-quality record that lets the owner judge whether to keep, change, or retire a setup. The record now says: retire or revise.
