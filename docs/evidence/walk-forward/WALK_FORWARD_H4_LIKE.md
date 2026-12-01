# Walk-forward result

Data: `BTCUSDT_240m_bars.csv`
Rule: **fade**
Splits: 60-day train, 30-day test, rolling

The rule's parameters are chosen on the train window and scored on the
test window, which the choice never saw. Costs are the maker
round-trip, charged on every trade.

| Fold | Train | Test | Params | Train R | Test R |
|---|---|---|---|---|---|
| test0 | 42 | 25 | | -0.151R | +0.210R |
| test1 | 46 | 16 | | +0.190R | -0.542R |
| test2 | 41 | 23 | | -0.071R | -0.621R |
| test3 | 40 | 27 | | -0.520R | -0.528R |
| test4 | 52 | 22 | | -0.542R | -0.927R |
| test5 | 48 | 34 | | -0.622R | -0.695R |
| test6 | 53 | 18 | | -0.773R | -0.655R |
| test7 | 48 | 22 | | -0.628R | -0.580R |
| test8 | 40 | 17 | | -0.614R | -0.519R |
| test9 | 39 | 19 | | -0.595R | -0.593R |
| test10 | 54 | 24 | | -0.406R | -0.591R |

## Summary

| Metric | Value |
|---|---|
| Folds | 11 |
| Folds with out-of-sample results | 11 |
| Mean out-of-sample R | -0.549R |
| Positive out-of-sample folds | 1 |
| Degraded folds | 6 |

**Verdict: out-of-sample negative.**

## What this means

The rule was given every advantage the in-sample calibration could not
give it: the parameters were re-chosen on each train window, the test
window was never seen by that choice, and the holdout digest was pinned
before scoring.

1 of 11 folds were positive
out of sample.

Two things this does **not** prove:

- It does not prove the rule family is worthless. It proves this
  parameter grid, on this timeframe, over this period, has no edge after
  the maker round-trip. A different grid is a different hypothesis.
- It does not measure the management rules. The partial and the
  fee-buffered breakeven are implemented and unit-tested but not scored
  here, so their effect on expectancy is unknown.

See [SCALPING_REALITY.md](../../archive/SCALPING_REALITY.md) for the cost arithmetic
and the sign test that together explain why every family measured so far
is negative.

