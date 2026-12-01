# Walk-forward result

Data: `BTCUSDT_15m_bars.csv`
Rule: **fade**
Splits: 60-day train, 30-day test, rolling

The rule's parameters are chosen on the train window and scored on the
test window, which the choice never saw. Costs are the maker
round-trip, charged on every trade.

| Fold | Train | Test | Params | Train R | Test R |
|---|---|---|---|---|---|
| test0 | 745 | 382 | | -0.867R | -1.175R |
| test1 | 781 | 401 | | -0.988R | -0.777R |
| test2 | 783 | 376 | | -0.974R | -0.740R |
| test3 | 777 | 406 | | -0.763R | -0.903R |
| test4 | 782 | 393 | | -0.825R | -1.115R |
| test5 | 800 | 419 | | -1.008R | -0.929R |
| test6 | 814 | 398 | | -1.016R | -0.868R |
| test7 | 818 | 371 | | -0.901R | -1.300R |
| test8 | 769 | 396 | | -1.084R | -1.033R |
| test9 | 767 | 390 | | -1.162R | -1.108R |
| test10 | 786 | 381 | | -1.070R | -1.106R |

## Summary

| Metric | Value |
|---|---|
| Folds | 11 |
| Folds with out-of-sample results | 11 |
| Mean out-of-sample R | -1.005R |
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

