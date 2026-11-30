# Backtest verdict

The system is finished and operationally signed off (see
[READINESS.md](./READINESS.md)). This document answers the other question:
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

Full per-fold tables: [WALK_FORWARD_M15.md](./WALK_FORWARD_M15.md),
[WALK_FORWARD_H1.md](./WALK_FORWARD_H1.md),
[WALK_FORWARD.md](./WALK_FORWARD.md).

The gradient is the finding. Expectancy improves monotonically as the timeframe
rises, and it is still negative at H4. That is the same direction as the
independent stop-size measurement in
[STOP_DISTRIBUTION.md](./STOP_DISTRIBUTION.md), where the share of candidate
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

## What to do next

In order of expected value:

1. **Test sweep-to-continuation.** The sign is probably inverted. Three
   detectors agree across 65 of 66 folds. This is one rule family and one
   harness run, and it is the only lead with independent evidence behind it.
2. **Test the management rules in the backtest.** The partial and the
   fee-buffered breakeven are implemented but unmeasured. If they do not improve
   expectancy, that is worth knowing before they are relied on.
3. **Reconsider the timeframe.** H4 is the only timeframe where the maker path
   is open for most candidates. If the objective stays "scalping", the cost
   arithmetic says it cannot work on Bybit at VIP 0 fees.
4. **Do not tune the grid.** The reality check already showed the best in-sample
   cell was indistinguishable from the median null (p=0.87). More grid points
   would produce a better-looking curve and no more edge.
