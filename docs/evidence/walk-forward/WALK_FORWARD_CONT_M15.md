# Walk-forward result

Data: `BTCUSDT_15m_bars.csv`
Rule: **continuation**
Splits: 60-day train, 30-day test, rolling

The rule's parameters are chosen on the train window and scored on the
test window, which the choice never saw. Costs are the maker
round-trip, charged on every trade.

| Fold | Train | Test | Params | Train R | Test R |
|---|---|---|---|---|---|
| test0 | 1346 | 658 | | -1.768R | -2.545R |
| test1 | 1359 | 660 | | -2.189R | -1.711R |
| test2 | 1319 | 676 | | -2.129R | -1.541R |
| test3 | 1336 | 647 | | -1.627R | -2.031R |
| test4 | 1324 | 658 | | -1.785R | -2.323R |
| test5 | 1305 | 686 | | -2.178R | -2.028R |
| test6 | 1345 | 699 | | -2.172R | -1.927R |
| test7 | 1387 | 670 | | -1.977R | -2.970R |
| test8 | 1370 | 665 | | -2.437R | -2.433R |
| test9 | 1335 | 672 | | -2.706R | -2.546R |
| test10 | 1337 | 641 | | -2.490R | -2.322R |

## Summary

| Metric | Value |
|---|---|
| Folds | 11 |
| Folds with out-of-sample results | 11 |
| Mean out-of-sample R | -2.216R |
| Positive out-of-sample folds | 0 |
| Degraded folds | 4 |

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

