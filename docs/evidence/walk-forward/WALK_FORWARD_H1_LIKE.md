# Walk-forward result

Data: `BTCUSDT_60m_bars.csv`
Rule: **fade**
Splits: 60-day train, 30-day test, rolling

The rule's parameters are chosen on the train window and scored on the
test window, which the choice never saw. Costs are the maker
round-trip, charged on every trade.

| Fold | Train | Test | Params | Train R | Test R |
|---|---|---|---|---|---|
| test0 | 198 | 75 | | -0.633R | -0.611R |
| test1 | 171 | 90 | | -0.582R | -0.474R |
| test2 | 165 | 106 | | -0.536R | -0.393R |
| test3 | 197 | 101 | | -0.434R | -0.531R |
| test4 | 208 | 112 | | -0.470R | -0.835R |
| test5 | 214 | 106 | | -0.680R | -0.503R |
| test6 | 218 | 95 | | -0.673R | -0.734R |
| test7 | 164 | 80 | | -0.474R | -0.924R |
| test8 | 161 | 77 | | -0.715R | -1.010R |
| test9 | 188 | 113 | | -0.759R | -0.833R |
| test10 | 204 | 93 | | -0.715R | -0.841R |

## Summary

| Metric | Value |
|---|---|
| Folds | 11 |
| Folds with out-of-sample results | 11 |
| Mean out-of-sample R | -0.699R |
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

