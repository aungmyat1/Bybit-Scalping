# Walk-forward result

Data: `BTCUSDT_240m_bars.csv`
Rule: **fade**
Splits: 180-day train, 180-day test, rolling

The rule's parameters are chosen on the train window and scored on the
test window, which the choice never saw. Costs are the maker
round-trip, charged on every trade.

| Fold | Train | Test | Params | Train R | Test R |
|---|---|---|---|---|---|
| test0 | 130 | 171 | | -0.170R | -0.354R |
| test1 | 303 | 148 | | -0.260R | -0.565R |
| test2 | 453 | 156 | | -0.361R | -0.469R |
| test3 | 609 | 167 | | -0.394R | -0.649R |
| test4 | 778 | 144 | | -0.450R | -0.325R |
| test5 | 924 | 133 | | -0.433R | -0.359R |
| test6 | 1057 | 151 | | -0.428R | -0.331R |
| test7 | 1210 | 172 | | -0.419R | -0.625R |
| test8 | 1383 | 158 | | -0.443R | -0.579R |
| test9 | 1541 | 152 | | -0.457R | -0.437R |
| test10 | 1693 | 148 | | -0.457R | -0.507R |

## Summary

| Metric | Value |
|---|---|
| Folds | 11 |
| Folds with out-of-sample results | 11 |
| Mean out-of-sample R | -0.473R |
| Positive out-of-sample folds | 0 |
| Degraded folds | 7 |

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

