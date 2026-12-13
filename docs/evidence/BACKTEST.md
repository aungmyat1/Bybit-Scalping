# Backtest verdict

The system is finished and operationally signed off (see
[READINESS.md](../05-operations/READINESS.md)). This document answers the other question:
**does the rule make money out of sample?**

The answer is no, on every timeframe tested. That is a result, not a failure of
the work: the point of a walk-forward is to find this out before capital is at
risk, and it found out.

## Method

`scripts/walk_forward.py` implements rolling walk-forward:

- 60-day train window, 30-day test window, stepping 30 days.
- The rule's parameters are chosen on the train window only.
- The chosen parameters are scored on the test window, which the choice never
  saw.
- The holdout digest is pinned before scoring, so the out-of-sample claim is
  checkable afterwards.
- Costs are the maker round-trip (0.080% of notional), charged on every trade.
- A bar that touches both the stop and the target is resolved to the stop.

The rule is the hourly-box sweep with a rolling previous-N-bar high/low, which
needs no session anchor and therefore works on 24/7 crypto. The opening-range
fade cannot be tested this way at all: it needs a session open, and crypto has
none.

## Results

| Timeframe | Folds | Mean out-of-sample R | Positive folds | Verdict |
|---|---|---|---|---|
| M15 | 11 | **-1.005R** | 0 of 11 | negative |
| H1 | 11 | **-0.685R** | 0 of 11 | negative |
| H4 | 14 | **-0.492R** | 1 of 14 | negative |

Full per-fold tables: [WALK_FORWARD_M15.md](walk-forward/WALK_FORWARD_M15.md),
[WALK_FORWARD_H1.md](walk-forward/WALK_FORWARD_H1.md),
[WALK_FORWARD.md](walk-forward/WALK_FORWARD.md).

The gradient is the finding. Expectancy improves monotonically as the timeframe
rises, and it is still negative at H4. That is the same direction as the
independent stop-size measurement in
[STOP_DISTRIBUTION.md](STOP_DISTRIBUTION.md), where the share of candidate
stops clearing the maker cost floor went 7.2% (M15) to 26.4% (H1) to 69.6% (H4).

Two independent measurements, two different methods, the same conclusion: **the
cost of trading is the binding constraint, and it binds hardest on the
timeframes the objective calls scalping.**

## What this does not prove

- **It does not prove the box rule is worthless.** It proves this parameter
  grid, on these timeframes, over this period, has no edge after the maker
  round-trip. A different grid is a different hypothesis.
- **It does not test the sweep-to-continuation family.** Every rule built in
  this project fades the sweep. The research says a swept level predicts
  *continuation* in 65 of 66 folds across three independent detectors. That
  family is untested, not refuted, and it is the strongest remaining lead.
- **It does not test the management rules.** The backtest scores a fixed
  target. The 50% partial at 1:1 and the fee-buffered breakeven are implemented
  and tested in `management.py`, but they are not part of this measurement, so
  their effect on expectancy is unquantified.

## What it does establish

No rule family in this project has positive net expectancy on real BTCUSDT bars
out of sample. The infrastructure is sound - 535 tests, a pinned spec, a closed
fault vocabulary, a single ticket path, a reconciliation path - but the strategy
layer has no measured edge to carry.

That is the honest state. A system that is safe to operate and has no edge is a
different thing from a system that is broken, and the two must not be confused
in either direction: the operational sign-off does not make the rule profitable,
and the negative backtest does not make the system unsafe.

## The sign test: fade vs flip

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

If the sign were wrong, the flip would be strongly positive. It is not. The edge
is not inverted - **there is no edge in either direction.** The research lead is
refuted for this rule family on this data.

The `continuation` result being much worse is explained entirely by its tighter
stop: a smaller stop means a larger cost-in-R, which is the cost failure again,
not a statement about direction.

## The reversal-zone rule set

The course method (zone -> structure shift -> confirmation candle, 2R target)
was implemented as `strategy/reversal_zone.py` and measured. It fires, but every
candidate is killed by the cost gate:

```
STOP_TOO_TIGHT: stop 0.048% of price, needs 0.533% for cost to stay under 0.15R
STOP_TOO_TIGHT: stop 0.035% of price, needs 0.533% for cost to stay under 0.15R
```

A zone-based stop on M15 is 0.035-0.048% of price, an order of magnitude below
the 0.533% floor. The method is designed for ES/NQ futures where the round-trip
cost is 0.006% of notional; on BTCUSDT perps at VIP0 the same stop distance
costs 13x more. The rule is not wrong, the venue is.

## What to do next

The two leads that were open have both been tested and both failed. What remains
is not a strategy question:

1. **Do not tune the grid.** The reality check already showed the best in-sample
   cell was indistinguishable from the median null (p=0.87). More grid points
   would produce a better-looking curve and no more edge.
2. **Do not chase the fee tier.** PRO3 maker is 0.000%, which removes the cost
   failure entirely - and the gross expectancy is still negative at every
   timeframe. A fee upgrade fixes the second constraint and not the first.
3. **The management rules remain unmeasured.** The partial and the fee-buffered
   breakeven are implemented and unit-tested but not in the backtest. Measuring
   them would tell you whether they help, but they cannot turn a negative gross
   edge positive.
4. **If the objective stays "scalping", it cannot be met on this venue.** See
   [SCALPING_REALITY.md](../archive/SCALPING_REALITY.md) for the arithmetic and the
   independent replication.
