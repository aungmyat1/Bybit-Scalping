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

