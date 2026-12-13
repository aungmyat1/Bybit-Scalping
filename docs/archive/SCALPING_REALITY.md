> **Superseded 2026-12-02.** Kept for history; do not follow it as current. This was the scalping viability analysis; verdict is in the closure memo. Current document: [CLOSED_SCALPING.md](../04-strategies/CLOSED_SCALPING.md).

# What scalping actually is, and whether it is viable here

This document answers the question the objective left implicit: **what does
"scalping" mean, and is it structurally possible on BTCUSDT perps at VIP0?**

The answer is no, for two independent reasons. This is the evidence.

## 1. There is no formal definition of scalping

Searched for a regulator, exchange or prop-firm definition. None exists.

| Source | Defines | Holding time | Frequency |
|---|---|---|---|
| Investopedia | "scalping" | seconds to minutes, up to hours | 10 to a few hundred trades/day |
| FINRA Rule 4210 (PDT) | **day trading**, not scalping | intraday | 4+ round trips / 5 days |
| Topstep Combine | day trading program | flat by 3:10 PM CT | no minimum count |

FINRA's PDT rule is the only regulatory definition and it defines *day trading*.
Any claim that "professionals scalp at X trades/day" is practitioner folklore.

## 2. There is no professional "cost <= X R" standard

The project's 0.15R cost cap is **its own construction**, not an industry norm.
No prop firm publishes a cost-to-risk rule; Topstep publishes profit target,
maximum loss limit, consistency (55% of target) and position limits, and nothing
about cost ratios.

What can be benchmarked is the cost-in-R that scalpers in cheap instruments
actually operate at:

| Instrument | Round-trip cost (% notional) | Typical scalp stop | Cost in R |
|---|---|---|---|
| NQ futures | ~0.002-0.003% | 4-8 pts | **0.02-0.05R** |
| ES futures | ~0.006% | 4-8 pts | **0.04-0.09R** |
| EURUSD raw spread | ~0.008% | ~10 pips | **~0.09R** |
| **BTCUSDT perp VIP0 maker** | **0.080%** | **0.172% (M15 median)** | **0.465R** |

Sources: ES multiplier $50 / tick $12.50 (CME via Wikipedia); Tradovate all-in
commission $2.17-2.87/side; IC Markets Raw Spread 0.1 pip + $3.50/side; Bybit
VIP0 maker 0.020% / taker 0.055%.

**Bybit VIP0 is 10-13x more expensive than ES or EURUSD raw.** Not marginally -
structurally. The gap is in the fee, not the spread; Bybit's BTCUSDT book is
tight.

So the project's 0.15R cap is *looser* than the environment professional scalpers
actually enjoy. It is a defensible ceiling. It is simply a ceiling this
instrument cannot meet at M15.

## 3. The arithmetic at the project's own measured numbers

Median M15 stop = 0.172% of price. Maker round-trip = 0.080% of notional.

$$\text{cost in R} = \frac{0.080\%}{0.172\%} = 0.465R$$

Break-even win rate at a 2R target:

$$p \cdot 2 - (1-p) - 0.465 = 0 \;\Rightarrow\; 3p = 1.465 \;\Rightarrow\; p = 48.8\%$$

At 1R: $2p = 1.465 \Rightarrow p = 73.3\%$.

A 45-50% hit rate at 2R is a normal gross profile. It becomes unviable only
because the venue takes nearly half the R.

## 4. The decisive finding: two independent failures

The walk-forward reports **-1.005R mean out-of-sample on M15, 0 of 11 folds
positive**, with the maker round-trip charged on every trade. Back out the cost:

$$\text{gross} \approx -1.005R + 0.465R = -0.54R$$

**Even at zero fees, the tested M15 rule loses ~0.54R per trade.**

So the M15 failure is two failures stacked:

1. **Cost failure** - 0.465R of every trade is fee, 3-6x the 0.04-0.09R band
   that ES/FX scalpers operate in.
2. **Edge failure** - the rule has negative gross expectancy. Fees are not the
   only problem, and removing them does not rescue it.

This matters for how the project is read. A fee-tier upgrade fixes (1) and
leaves (2) untouched.

## 5. What each remedy actually buys

| Remedy | Cost-in-R at M15 | Makes M15 viable? |
|---|---|---|
| Higher fee tier (PRO3 maker 0.000%) | **0** | No - gross is still -0.54R. Needs enormous volume. |
| Different instrument (ES ~0.006%) | **~0.035R** | Fixes cost. Inherits ES's own edge problem. |
| Longer hold / wider stop (H4 0.955%) | **0.084R** | Fixes cost - inside the professional band. H4 gross is still ~-0.41R. |

Viability requires **(c) plus an actual edge**, or **(b) plus an actual edge**.
It does not require (a), and (a) alone is provably insufficient.

## 6. The sign test: fade vs flip

The research lead said a swept level predicts *continuation*, not reversal, in
65 of 66 folds across three detectors. That was tested directly.

`continuation` cannot serve as the control: its stop sits at the box edge rather
than beyond the wick, so its cost-in-R is mechanically larger and a worse result
would prove nothing about the sign. The decisive control is `flip`, which takes
the fade's exact setup - same entry, same stop distance, same target distance -
and inverts only the side.

| Timeframe | fade | flip | continuation |
|---|---|---|---|
| M15 | -1.005R | **-1.043R** | -2.216R |
| H1 | -0.685R | **-0.689R** | -1.337R |
| H4 | -0.492R | **-0.483R** | -0.844R |

**The flip is the same as the fade, to within 0.04R on every timeframe.**

That is the decisive result. If the sign were wrong, the flip would be strongly
positive. It is not. The edge is not inverted - **there is no edge in either
direction.** The research lead is refuted for this rule family on this data.

The `continuation` result being much worse is explained entirely by its tighter
stop: a smaller stop means a larger cost-in-R, which is the cost failure again,
not a statement about direction.

## 7. The reversal-zone rule set

The course method (zone -> structure shift -> confirmation candle, 2R target)
was implemented as `strategy/reversal_zone.py` and measured. It fires, but every
candidate is killed by the cost gate:

```
3  STOP_TOO_TIGHT: stop 0.048% of price, needs 0.533% for cost to stay under 0.15R
3  STOP_TOO_TIGHT: stop 0.035% of price, needs 0.533% for cost to stay under 0.15R
```

A zone-based stop on M15 is **0.035-0.048% of price** - an order of magnitude
below the 0.533% floor. The method is designed for ES/NQ futures where the
round-trip cost is 0.006% of notional; on BTCUSDT perps at VIP0 the same stop
distance costs 13x more.

This is the cost failure in its purest form: the rule is not wrong, the venue is.

## 8. Independent replication

`libaceta/tradingbot` ran 10 scalping strategies x BTCUSDT/ETHUSDT x 5m/15m over
90 days of Bybit data with `FEE_RATE = 0.00055` taker per side (0.110% round
trip). Its own conclusion:

> "Promising strategies (Sharpe>1.5, PF>1.3, WR>45%): **0**" out of 80 backtests.
> "**Fee drag is significant for scalping.** At 0.11% round-trip, strategies with
> low R:R ratios are disadvantaged."

Its best cell (HeikinAshi, ETHUSDT 15m) shows WR 48.2%, PF 1.207, and the author
still scores it as not promising. Every 5m variant is catastrophic (-97% to
-100% equity).

This is an independent replication of the project's finding, on the same venue,
with the same fee schedule, by a different author with different strategies.

## 9. What the academic record says

- Chague, De-Losso & Giovannetti (2019), every individual who began day trading
  Brazilian equity futures 2013-2015 and persisted 300+ days: **97% lost money**,
  0.4% earned more than a bank teller, no evidence of learning.
- Barber, Lee, Liu & Odean (Taiwan): **80% of day traders lost money** over 6
  months.
- Dalvi, Deuskar, Glosten & Jagannathan (NBER w31127): individual day traders
  lose **3.2bp per trade = 73% of the half-spread**.
- Novy-Marx & Velikov (NBER w20721): after transaction costs, "few [high-turnover
  strategies] generate statistically significant net spreads".

## 10. Where the evidence is absent

- **No regulator or exchange defines scalping.** FINRA defines day trading.
- **No prop firm publishes a cost-to-risk rule.**
- **No reliable public dataset of professional scalper win rates.** The academic
  record covers *retail* day traders and is uniformly negative.
- **The project's slippage assumptions (0.100% market / 0.020% limit) are
  assumptions, not measurements** - `docs/COST_REALITY.md` ?8 says so. The
  0.080% maker round-trip therefore contains 0.040% of *assumed* slippage on top
  of 0.040% of verified fee. If real limit slippage is lower, maker cost is
  closer to 0.040% and M15 cost-in-R falls to ~0.23R - still 3x the professional
  band, still not viable, but the number is softer than it looks.

## 10a. The like-for-like re-run (D6)

The three timeframe files covered different windows: M15 406 days, H1 417, H4
500. Comparing them was comparing different markets, so the comparison was
re-run on the window all three share, 2025-10-20 to 2026-11-30.

`scripts/verify_data.py` reports the defect and the common window; the
walk-forward takes `--restrict-to` to apply it.

| Timeframe | Mean OOS R (full file) | Mean OOS R (common window) | Positive folds |
|---|---|---|---|
| M15 | -1.005R | **-1.005R** | 0 of 11 |
| H1 | -0.685R | **-0.699R** | 0 of 11 |
| H4 | -0.492R | **-0.549R** | 1 of 11 |

**The restriction changes nothing that matters.** H4 gets slightly worse, not
better, and no timeframe becomes positive. The earlier ordering (H4 least
negative) survives, but the gap between H4 and H1 narrows from 0.19R to 0.15R,
so even the *relative* claim was partly an artefact of the different windows.

This is the useful outcome of fixing a data defect: the conclusion was not
fragile, but the number attached to it was.

## 10b. The pre-registered feasibility test

The plan asked for one pre-registered test on like-for-like dates, with the grid
and the kill criteria committed before the run. That test is
`specs/scalping-feasibility-v1.json`, hash
`efbdea4bc8ede6178e0f78b1206bfe4a0708d06b7d4eb0f3b071feed2125705e`, and its
result is [SCALPING_CLOSURE.md](../04-strategies/SCALPING_CLOSURE.md).

| Timeframe | Setups | Median stop | Clear the maker floor | Best cell | Net R |
|---|---:|---:|---:|---|---:|
| M15 | 5279 | 0.145% | 2.8% | box 2 / 2R | -1.063R |
| H1 | 1344 | 0.305% | 18.4% | box 2 / 2R | -0.719R |
| H4 | 331 | 0.666% | 65.6% | box 2 / 2R | -0.533R |

The plan's condition for keeping scalping open was *at least 50% of setups clear
the maker floor **and** the net result passes V2*. Neither half holds at M15 or
H1. At H4 the first half holds ? 65.6% clear the floor, and V0 passes at 0.120R
? and the net result is still -0.533R.

**That is the cleanest statement of the two independent failures the project
has.** H4 is the one configuration where the venue cost is not the binding
constraint, and the rule still loses. Cost is a real constraint at M15 and H1;
the absence of a gross edge is a real constraint everywhere.

## 11. Conclusion

**Scalping BTCUSDT perps at VIP0 is not structurally viable, and fees are only
half the reason.**

- Cost is 0.465R at M15 - fatal on its own.
- The tested rules are negative *gross* at every timeframe - also fatal.
- Fee rebates fix the first and not the second.
- H4 fixes the cost (0.084R) and still shows ~-0.41R gross.
- The sign is not inverted: fade and flip are identical to within 0.04R.

**The binding constraint is the absence of a gross edge, with venue cost as a
second, independent constraint at M15.**

The objective's definition of done requires R3 - a decision-quality record from
executed tickets. That record cannot be produced honestly, because no tested
setup has positive expectancy to execute. The system is a sound, auditable,
fail-closed decision-support tool with no measured edge to carry. That is a
legitimate and useful outcome; it is not the objective's definition of done.
