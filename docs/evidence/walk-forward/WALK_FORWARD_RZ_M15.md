# Walk-forward result

Data: `BTCUSDT_15m_bars.csv`
Rule: **reversal_zone**
Splits: 60-day train, 30-day test, rolling

The rule's parameters are chosen on the train window and scored on the
test window, which the choice never saw. Costs are the maker
round-trip, charged on every trade.

| Fold | Train | Test | Params | Train R | Test R |
|---|---|---|---|---|---|
| test0 | 0 | 0 | | n/a | n/a |
| test1 | 0 | 0 | | n/a | n/a |
| test2 | 0 | 0 | | n/a | n/a |
| test3 | 0 | 0 | | n/a | n/a |
| test4 | 0 | 0 | | n/a | n/a |
| test5 | 0 | 0 | | n/a | n/a |
| test6 | 0 | 0 | | n/a | n/a |
| test7 | 0 | 0 | | n/a | n/a |
| test8 | 0 | 0 | | n/a | n/a |
| test9 | 0 | 0 | | n/a | n/a |
| test10 | 0 | 0 | | n/a | n/a |

## Summary

| Metric | Value |
|---|---|
| Folds | 11 |
| Folds with out-of-sample results | 0 |
| Mean out-of-sample R | n/a |
| Positive out-of-sample folds | 0 |
| Degraded folds | 0 |

**Verdict: no out-of-sample results.**

## What this means

The rule was given every advantage the in-sample calibration could not
give it: the parameters were re-chosen on each train window, the test
window was never seen by that choice, and the holdout digest was pinned
before scoring.

0 of 0 folds were positive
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

