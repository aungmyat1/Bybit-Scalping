# Walk-forward result

Data: `BTCUSDT_240m_bars.csv`
Rule: **continuation**
Splits: 60-day train, 30-day test, rolling

The rule's parameters are chosen on the train window and scored on the
test window, which the choice never saw. Costs are the maker
round-trip, charged on every trade.

| Fold | Train | Test | Params | Train R | Test R |
|---|---|---|---|---|---|
| test0 | 88 | 46 | | -1.054R | -0.743R |
| test1 | 83 | 40 | | -0.830R | -0.827R |
| test2 | 81 | 34 | | -0.651R | -0.790R |
| test3 | 74 | 36 | | -0.810R | -0.728R |
| test4 | 71 | 38 | | -0.804R | -0.473R |
| test5 | 75 | 40 | | -0.639R | -0.758R |
| test6 | 78 | 36 | | -0.619R | -0.754R |
| test7 | 77 | 38 | | -0.762R | -1.096R |
| test8 | 75 | 36 | | -0.946R | -0.249R |
| test9 | 75 | 37 | | -0.699R | -1.122R |
| test10 | 74 | 44 | | -0.703R | -1.120R |
| test11 | 81 | 30 | | -1.121R | -1.102R |
| test12 | 82 | 47 | | -1.104R | -0.832R |
| test13 | 81 | 44 | | -0.954R | -1.222R |

## Summary

| Metric | Value |
|---|---|
| Folds | 14 |
| Folds with out-of-sample results | 14 |
| Mean out-of-sample R | -0.844R |
| Positive out-of-sample folds | 0 |
| Degraded folds | 7 |

**Verdict: out-of-sample negative.**

## What this means

The rule was given every advantage the in-sample calibration could not
give it: the parameters were re-chosen on each train window, the test
window was never seen by that choice, and the holdout digest was pinned
before scoring. It still lost money out of sample in 13 of 14 folds.

This is the same conclusion the in-sample calibration reached, now
confirmed on data the parameters were not fitted to. The failure is not
an artefact of overfitting a single window — it survives re-fitting.

Two things this does **not** prove:

- It does not prove the box rule is worthless. It proves this parameter
  grid, on this timeframe, over this period, has no edge after the maker
  round-trip. A different grid is a different hypothesis.
- It does not test the sweep-to-continuation family. Every rule built
  here fades the sweep; the research says a swept level predicts
  continuation in 65 of 66 folds. That family is untested, not refuted.

What it does establish: **no rule family in this project has positive
net expectancy on real BTCUSDT bars.** The infrastructure is sound —
474 tests, a pinned spec, a closed fault vocabulary, a single ticket
path — but the strategy layer has no measured edge to carry.

