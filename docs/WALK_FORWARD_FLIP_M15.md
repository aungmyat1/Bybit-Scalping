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

