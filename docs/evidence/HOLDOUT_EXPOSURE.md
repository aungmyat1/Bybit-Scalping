# Holdout exposure record

Status: **corrected 2026-12-02.** Originally written by the Planner, then corrected
by the Planner after the claim in it was checked and found wrong. The correction is
[DECISIONS.md](../01-charter/DECISIONS.md) D23.

## 0. The correction, first

**The original version of this file claimed that the window 2026-06-16 to
2026-12-01 had never been scored, and that scoring it spent a holdout. That was
wrong.**

The window was already inside B1's numbers:

| Artifact | Included trades in the window? |
|---|---|
| Frozen 149-trade baseline | **Yes** - 10 trades entered on or after 2026-06-16, the last on 2026-11-10 |
| 27-cell parameter grid | **Yes** |
| Deflated Sharpe | **Yes** |
| EdgeLab diagnosis | **Yes** |
| Walk-forward | No - its last fold ended 2026-06-16 |

So **nothing unseen was spent**, because the project never had a historical
holdout. The forward Demo run after D16 readiness was already the only unseen
evidence, and it still is.

The 9-trade, -0.0235R figure below came from a fresh simulation on the window
alone, with the indicator warm-up restarted inside it. That is a different
measurement from the baseline's own 10 trades in the same window (+0.0117R mean).
Neither is new evidence: both are on data that had already been read.

## 1. What was actually done

| Field | Value |
|---|---|
| Window | 2026-06-16T00:00:00Z .. 2026-12-01T04:00:00Z |
| Bars | 1010 H4 bars (168 days) |
| Data file | `data/BTCUSDT_240m_bars.csv` |
| Rule | B1 base cell, 55 / 20 / 200, maker round trip 0.080% |
| Done by | Planner, 2026-12-02, while answering an owner question about validation systems |

A fresh simulation was run on the window in isolation. It is recorded here
because it was run, not because it is evidence.

## 2. Why the original claim was wrong

The reasoning error was this: the walk-forward's last fold ended on 2026-06-16,
so the days after it looked untouched. But the walk-forward is one of five
artifacts that read the data. The baseline backtest, the grid, the deflation and
the diagnosis all read the whole file, and all of them scored trades in that
window.

"Not scored by the walk-forward" is not "not scored". The original file even
said the bars were visible to the backtest, and then treated the window as a
holdout anyway. That is the contradiction.

## 3. The two measurements, for the record

| Measurement | Trades | Mean net R | What it is |
|---|---:|---:|---|
| Baseline's own trades in the window | 10 | +0.0117R | Part of the 149-trade baseline; already counted |
| Fresh simulation on the window alone | 9 | -0.0235R | Warm-up restarted inside the window; a different measurement |

The difference is the warm-up. The baseline's EMA carries history from 2020; the
isolated run seeds it at 2026-06-16. That changes which bars qualify, so the two
trade lists differ. Neither number is a holdout result.

## 4. What this does and does not mean

**It does not retire B1.** Nine trades, or ten, cannot distinguish a +0.15R edge
from zero.

**It is not evidence either way.** Both measurements are on data that was
already in the fitted range.

**Nothing was spent.** The project's position is unchanged: no historical
holdout exists, and the forward Demo run is the only unseen source.

## 5. What this changes

| Before the correction | After the correction |
|---|---|
| The project had a candidate holdout window | It never did; the window was inside the baseline |
| A holdout was spent | Nothing was spent |
| The forward test became the only unseen source | It already was |

The practical consequence is the same as the original file claimed, but for a
different reason: **the forward Demo run is the only unseen evidence.** It was
always true. The original file reached the right conclusion from a wrong premise.

## 6. What must not happen next

- Do not treat either number in section 3 as a holdout result.
- Do not carve a holdout from the existing data file. Every bar in it has been
  read by at least one artifact.
- Do not describe the +0.152R walk-forward as validated. It was measured inside
  the fitted range.
- Do not repeat the original error: "not scored by one artifact" is not
  "not scored".

## 7. The honest summary for the owner

B1's evidence is: positive in-sample, positive in walk-forward folds that were
all inside the fitted range, and `INSUFFICIENT_EVIDENCE` under EdgeLab's rules
(149 trades against a 200-trade minimum, one symbol, 7 trades in 2020).

There is no historical holdout and there never was. The next real evidence is
forward data.
