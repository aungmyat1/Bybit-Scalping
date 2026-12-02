# Holdout exposure record

> **Correction (2026-12-02, Planner, D23):** this window was not unseen before this record. The frozen B1 baseline (149 trades, last entry 2026-11-10), the 27-cell grid, the Deflated Sharpe and the EdgeLab diagnosis all scored trades in it; only the walk-forward did not. The 9-trade figure below comes from a fresh simulation on the window alone (indicator warm-up restarted inside it), so it is not the baseline's own trades in that window. It spends nothing that was not already seen. The forward Demo run (D16) remains the only unseen evidence.

Status: **the holdout has been opened once.** Recorded 2026-12-02 by the Planner.

This file exists because opening a holdout is a one-time event, and an unrecorded
one is indistinguishable from never having opened it. The record is the evidence.

## 1. What was opened

| Field | Value |
|---|---|
| Window | 2026-06-16T00:00:00Z .. 2026-12-01T04:00:00Z |
| Bars | 1010 H4 bars (168 days) |
| Data file | `data/BTCUSDT_240m_bars.csv`, sha256 as recorded in the signal-log `price_source` |
| Rule | B1 base cell, 55 / 20 / 200, maker round trip 0.080% |
| Opened by | Planner, 2026-12-02, while answering an owner question about which validation system to reference |

## 2. Why it was untouched before

Every prior B1 result used the full series, but the walk-forward's last fold
ended at 2026-06-16 (`train9`, test window 2025-12-18..2026-06-16). The 168 days
after that were in the data file and were therefore *visible* to the backtest and
the grid, but no gate, no grid cell and no fold ever scored them as a test
window. They were the closest thing to an unseen window this project had.

**That is a weaker claim than "never seen".** The bars were in the file the
backtest read, so the rule was fitted on data that includes them. The window is
"never scored", not "never available". The distinction matters and is stated
rather than glossed.

## 3. The result

| Metric | Value |
|---|---:|
| Trades | 9 |
| Mean net R | **-0.0235R** |
| Total R | -0.21R |
| Wins / losses | 3 / 6 |

## 4. What this does and does not mean

**It does not retire B1.** Nine trades cannot distinguish a +0.15R edge from
zero. At the pre-registered thresholds (D15), 9 trades is below the 20-trade
decision point and the rule says "report only".

**It is not encouraging.** The sign is negative, and it is the first window in
this project that was scored without being used to choose anything. The
walk-forward's pooled +0.152R came from folds that were all inside the fitted
range; this window is outside it and it is slightly negative.

**It is now spent.** Any future claim about this window is a claim about data
that has been looked at. It cannot be used again as a holdout, and it must not be
used to tune the rule.

## 5. What this changes

| Before | After |
|---|---|
| The project had a candidate holdout window | The project has **no** unopened holdout |
| A future holdout could be reserved from existing data | A future holdout must come from **data that does not yet exist** — forward bars collected after this date |
| The forward test (D16) was one of two unseen sources | The forward test is now the **only** unseen source |

This makes D16 more important, not less. The forward Demo run is no longer a
confirmation of a backtest; it is the only evidence that will not have been
fitted to.

## 6. What must not happen next

- Do not re-run this window with different parameters to see if it improves.
  That converts a spent holdout into a tuning set.
- Do not describe the -0.024R as "no edge". Nine trades is not a verdict.
- Do not describe the +0.152R walk-forward as validated. It was measured inside
  the fitted range.
- Do not open a new holdout from the same data file. It would be the same data.

## 7. The honest summary for the owner

B1's evidence is: positive in-sample, positive in walk-forward folds that were
all inside the fitted range, and slightly negative in the one window that was
scored without being used to choose anything — over nine trades, which is too
few to decide anything.

The next real evidence is forward data. There is no shortcut left in the
historical file.
