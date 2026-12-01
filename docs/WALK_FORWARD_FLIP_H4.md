# Walk-forward result

Data: `BTCUSDT_240m_bars.csv`
Rule: **flip**
Splits: 60-day train, 30-day test, rolling

The rule's parameters are chosen on the train window and scored on the
test window, which the choice never saw. Costs are the maker
round-trip, charged on every trade.

| Fold | Train | Test | Params | Train R | Test R |
|---|---|---|---|---|---|
| test0 | 41 | 22 | | -0.823R | -0.085R |
| test1 | 49 | 26 | | -0.510R | -0.570R |
| test2 | 48 | 26 | | -0.348R | -0.447R |
| test3 | 52 | 23 | | -0.509R | -0.679R |
| test4 | 49 | 17 | | -0.556R | -0.399R |
| test5 | 32 | 20 | | -0.401R | -0.415R |
| test6 | 38 | 25 | | -0.279R | -0.713R |
| test7 | 48 | 24 | | -0.403R | -0.658R |
| test8 | 51 | 28 | | -0.580R | -0.338R |
| test9 | 54 | 20 | | -0.362R | -0.560R |
| test10 | 51 | 23 | | -0.256R | -0.601R |
| test11 | 53 | 27 | | -0.488R | -0.170R |
| test12 | 51 | 25 | | -0.340R | -0.591R |
| test13 | 53 | 24 | | -0.345R | -0.536R |

## Summary

| Metric | Value |
|---|---|
| Folds | 14 |
| Folds with out-of-sample results | 14 |
| Mean out-of-sample R | -0.483R |
| Positive out-of-sample folds | 0 |
| Degraded folds | 10 |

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

