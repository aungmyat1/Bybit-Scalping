# Walk-forward result

Data: `BTCUSDT_60m_bars.csv`
Rule: **continuation**
Splits: 60-day train, 30-day test, rolling

The rule's parameters are chosen on the train window and scored on the
test window, which the choice never saw. Costs are the maker
round-trip, charged on every trade.

| Fold | Train | Test | Params | Train R | Test R |
|---|---|---|---|---|---|
| test0 | 299 | 125 | | -1.049R | -1.382R |
| test1 | 290 | 161 | | -1.140R | -1.383R |
| test2 | 287 | 167 | | -1.386R | -0.958R |
| test3 | 329 | 145 | | -1.167R | -1.202R |
| test4 | 314 | 145 | | -1.063R | -1.243R |
| test5 | 290 | 151 | | -1.222R | -1.323R |
| test6 | 297 | 161 | | -1.285R | -1.266R |
| test7 | 314 | 141 | | -1.292R | -1.428R |
| test8 | 305 | 149 | | -1.345R | -1.561R |
| test9 | 292 | 144 | | -1.497R | -1.527R |
| test10 | 293 | 144 | | -1.545R | -1.432R |

## Summary

| Metric | Value |
|---|---|
| Folds | 11 |
| Folds with out-of-sample results | 11 |
| Mean out-of-sample R | -1.337R |
| Positive out-of-sample folds | 0 |
| Degraded folds | 8 |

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

