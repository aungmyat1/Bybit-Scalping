# Walk-forward result

Data: `BTCUSDT_240m_bars.csv`
Splits: 60-day train, 30-day test, rolling

The rule's parameters are chosen on the train window and scored on the
test window, which the choice never saw. Costs are the maker
round-trip, charged on every trade.

| Fold | Train | Test | Params | Train R | Test R |
|---|---|---|---|---|---|
| test0 | 41 | 22 | | -0.441R | -0.494R |
| test1 | 49 | 26 | | -0.557R | -0.285R |
| test2 | 48 | 26 | | -0.381R | -0.074R |
| test3 | 52 | 23 | | -0.180R | +0.197R |
| test4 | 49 | 17 | | +0.053R | -0.588R |
| test5 | 40 | 21 | | -0.045R | -0.432R |
| test6 | 40 | 27 | | -0.452R | -0.578R |
| test7 | 48 | 24 | | -0.514R | -0.819R |
| test8 | 49 | 33 | | -0.629R | -0.833R |
| test9 | 54 | 20 | | -0.777R | -0.560R |
| test10 | 49 | 20 | | -0.647R | -0.587R |
| test11 | 41 | 18 | | -0.586R | -0.382R |
| test12 | 39 | 16 | | -0.587R | -0.682R |
| test13 | 56 | 23 | | -0.489R | -0.774R |

## Summary

| Metric | Value |
|---|---|
| Folds | 14 |
| Folds with out-of-sample results | 14 |
| Mean out-of-sample R | -0.492R |
| Positive out-of-sample folds | 1 |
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

