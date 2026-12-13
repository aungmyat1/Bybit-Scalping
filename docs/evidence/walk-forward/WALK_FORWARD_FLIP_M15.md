# Walk-forward result

Data: `BTCUSDT_15m_bars.csv`
Rule: **flip**
Splits: 60-day train, 30-day test, rolling

The rule's parameters are chosen on the train window and scored on the
test window, which the choice never saw. Costs are the maker
round-trip, charged on every trade.

| Fold | Train | Test | Params | Train R | Test R |
|---|---|---|---|---|---|
| test0 | 745 | 382 | | -0.871R | -1.260R |
| test1 | 781 | 401 | | -1.046R | -0.866R |
| test2 | 783 | 376 | | -1.058R | -0.818R |
| test3 | 777 | 406 | | -0.842R | -0.948R |
| test4 | 782 | 393 | | -0.886R | -1.089R |
| test5 | 800 | 419 | | -1.018R | -0.934R |
| test6 | 814 | 398 | | -1.010R | -0.903R |
| test7 | 818 | 371 | | -0.920R | -1.368R |
| test8 | 769 | 396 | | -1.127R | -1.003R |
| test9 | 767 | 390 | | -1.179R | -1.161R |
| test10 | 786 | 381 | | -1.081R | -1.119R |

## Summary

| Metric | Value |
|---|---|
| Folds | 11 |
| Folds with out-of-sample results | 11 |
| Mean out-of-sample R | -1.043R |
| Positive out-of-sample folds | 0 |
| Degraded folds | 5 |

**Verdict: out-of-sample negative.**

## What this means

The rule was given every advantage the in-sample calibration could not
give it: the parameters were re-chosen on each train window, the test
window was never seen by that choice, and the holdout digest was pinned
before scoring.

0 of 11 folds were positive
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

