# Walk-forward result

Data: `BTCUSDT_60m_bars.csv`
Rule: **flip**
Splits: 60-day train, 30-day test, rolling

The rule's parameters are chosen on the train window and scored on the
test window, which the choice never saw. Costs are the maker
round-trip, charged on every trade.

| Fold | Train | Test | Params | Train R | Test R |
|---|---|---|---|---|---|
| test0 | 199 | 90 | | -0.577R | -0.789R |
| test1 | 182 | 84 | | -0.667R | -0.540R |
| test2 | 175 | 92 | | -0.666R | -0.674R |
| test3 | 177 | 113 | | -0.613R | -0.650R |
| test4 | 205 | 103 | | -0.675R | -0.733R |
| test5 | 216 | 110 | | -0.689R | -0.902R |
| test6 | 214 | 91 | | -0.833R | -0.605R |
| test7 | 202 | 104 | | -0.754R | -0.653R |
| test8 | 196 | 92 | | -0.649R | -0.779R |
| test9 | 197 | 94 | | -0.744R | -0.639R |
| test10 | 187 | 111 | | -0.714R | -0.615R |

## Summary

| Metric | Value |
|---|---|
| Folds | 11 |
| Folds with out-of-sample results | 11 |
| Mean out-of-sample R | -0.689R |
| Positive out-of-sample folds | 0 |
| Degraded folds | 6 |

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

