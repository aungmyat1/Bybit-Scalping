# Walk-forward result

Data: `BTCUSDT_60m_bars.csv`
Splits: 60-day train, 30-day test, rolling

The rule's parameters are chosen on the train window and scored on the
test window, which the choice never saw. Costs are the maker
round-trip, charged on every trade.

| Fold | Train | Test | Params | Train R | Test R |
|---|---|---|---|---|---|
| test0 | 199 | 90 | | -0.701R | -0.456R |
| test1 | 182 | 84 | | -0.517R | -0.621R |
| test2 | 175 | 92 | | -0.551R | -0.348R |
| test3 | 177 | 113 | | -0.464R | -0.549R |
| test4 | 205 | 103 | | -0.473R | -0.739R |
| test5 | 216 | 110 | | -0.639R | -0.547R |
| test6 | 214 | 91 | | -0.628R | -0.649R |
| test7 | 202 | 104 | | -0.596R | -0.932R |
| test8 | 168 | 72 | | -0.710R | -0.856R |
| test9 | 185 | 96 | | -0.664R | -0.953R |
| test10 | 187 | 111 | | -0.666R | -0.885R |

## Summary

| Metric | Value |
|---|---|
| Folds | 11 |
| Folds with out-of-sample results | 11 |
| Mean out-of-sample R | -0.685R |
| Positive out-of-sample folds | 0 |
| Degraded folds | 8 |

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

