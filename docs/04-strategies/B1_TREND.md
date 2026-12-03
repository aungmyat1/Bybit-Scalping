# B1: H4 trend following

Status: candidate. Positive historical net expectancy; V4 and PBO pass, V2 fails narrowly; not approved. Demo-only.
Source of truth: `src/bybit_ai_exec/strategy/trend_following.py`, `scripts/backtest_trend.py`, and the generated reports in [../evidence/](../evidence/); the verdict is [METHOD_DECISION.md](METHOD_DECISION.md).
Independent review status: C-1 **FAIL** on grid parity (criterion 9); Rework 3 is Maker evidence only, awaiting the Checker recheck. See §5.

All numbers below are copied from the files named in each table. Nothing here is
a forecast or a claim of edge. B1's planned 8 child slots are a **plan under D35**,
not a reservation: see [TREND_FAMILY_COMPARISON.md](TREND_FAMILY_COMPARISON.md) §4.

## 1. Rules

| Item | Rule | Source |
|---|---|---|
| Timeframe | H4 bars, closed bars only | `backtest_trend.py` (data `*_240m_bars.csv`) |
| Entry signal | Last closed bar closes above the prior 55-bar high (long) or below the prior 55-bar low (short); the range excludes the signal bar | `trend_following.scan`, `donchian` |
| Trend filter | Close above the 200-period EMA for longs, below for shorts. EMA is seeded with the first value | `trend_following.ema`, `scan` |
| Entry price | The signal bar's close | `scan` returns `entry=close`; `backtest` uses it |
| Stop | The opposite side of the 55-bar channel (low for long, high for short) | `scan` |
| Exit | Trailing: close beyond the prior 20-bar channel in the opposite direction ends the trade at that close. A touch of the stop ends it at the stop. A bar that does both resolves to the stop | `backtest`, `exit_signal` |
| Target | None; there is no fixed reward-to-risk | `TrendSetup` docstring |
| Positions | One at a time per symbol | `backtest` |
| Open trade at end of data | Closed at the last close, not dropped | `backtest` |
| Cost | Maker round trip charged once per trade: 0.080% of notional (maker fee and limit slippage, both sides) | `costs.round_trip_cost(entry_is_maker=True, exit_is_maker=True)` |
| Parameters | Entry 55, exit 20, EMA 200; frozen base cell, not tuned | D3 in [DECISIONS.md](../01-charter/DECISIONS.md) |

Risk sizing is owner-managed and is not part of this card.

## 2. Measured results (full history, rule unchanged)

Sources: [BACKTEST_TREND_BTC_FULL.md](../evidence/BACKTEST_TREND_BTC_FULL.md),
[BACKTEST_TREND_ETH_FULL.md](../evidence/BACKTEST_TREND_ETH_FULL.md),
[BACKTEST_TREND_SOL_FULL.md](../evidence/BACKTEST_TREND_SOL_FULL.md),
and the table in [METHOD_DECISION.md](METHOD_DECISION.md) section 3.

| Symbol | Bars | Trades | Years | Mean net R | Win rate | Median stop | Median hold | Long total | Short total | 90% lower bound |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT H4 | 13999 | 149 | 6.39 | +0.221R | 36.2% | 9.792% | 40 bars | +30.226R | +2.704R | +0.031R |
| ETHUSDT H4 | 12524 | 139 | 5.72 | +0.123R | 39.6% | 13.386% | 41 bars | +14.090R | +2.942R | -0.012R |
| SOLUSDT H4 | 11240 | 127 | 5.13 | +0.156R | 43.3% | 17.567% | 40 bars | +17.386R | +2.473R | +0.020R |

## 3. Gate verdicts

Thresholds: `gates.py`; a sequence stops at the first non-pass. See
[GATES.md](../03-methodology/GATES.md).

| Gate | BTC | ETH | SOL | Detail (from the reports and METHOD_DECISION.md) |
|---|---|---|---|---|
| V0 cost | pass | pass | pass | 0.008R / 0.006R / 0.005R at the median stop, limit 0.15R |
| V1 sample | pass | pass | pass | 149 / 139 / 127 trades over 6.39 / 5.72 / 5.13 years |
| V2 net expectancy | fail | fail | fail | Deflated Sharpe over 29 trials: BTC 94.6%, SOL 94.8% (both below 95%); ETH fails on its 90% bootstrap lower bound of -0.012R (DSR 82.2%) |
| V3 plateau | pass | not reached | not reached | BTC: 26 of 26 neighbouring cells net-positive ([B1_GRID.md](../evidence/B1_GRID.md)) |
| V4 walk-forward | **pass** | **pass** | **pass** | Anchored 180-day test windows, cell frozen on train: BTC +0.152R (6/10 folds), ETH +0.132R (7/9), SOL +0.193R (6/8). See [walk-forward evidence](../evidence/walk-forward/) |
| PBO (CSCV) | **pass** | **pass** | **pass** | Report-only. Share of splits where the in-sample winner lands in the bottom half out of sample: BTC 1.6%, ETH 23.8%, SOL 13.9% |
| V5 concentration | not reached | not reached | not reached | Sequence stops earlier |
| V6 drawdown | not run | not run | not run | Needs Monte Carlo and an owner tolerance |
| V7 forward demo | not run | not run | not run | |

Note on how V3 is reported: the per-symbol report in `BACKTEST_TREND_BTC_FULL.md`
stops at V2 (fail), so V3 does not appear there; the V3 pass comes from the grid in
`B1_GRID.md` and `METHOD_DECISION.md`.

### Grid (BTCUSDT, 27 cells)

Entry 40/55/70, exit 10/20/30, EMA 150/200/250. Mean net R ranges from +0.085R
(70/10/150) to +0.323R (40/20/250); the base cell 55/20/200 is +0.221R on 149 trades.
All 26 neighbours are net-positive. The grid raised the deflation charge from 3 to 29
trials ([METHOD_DECISION.md](METHOD_DECISION.md)).

### Sizing blocker (independent of the statistics)

From METHOD_DECISION.md section 4a: on the recorded account state, one BTCUSDT
quantity step at a 9.792% stop risked more than the budget, so the position sized
to zero (`SIZE_BELOW_STEP`). ETHUSDT and SOLUSDT sized to a non-zero quantity. This
depends on equity and the owner's risk setting and is recorded here only as a
constraint, not as a recommendation.

## 4. Known weaknesses

| Weakness | Detail |
|---|---|
| Side asymmetry | BTC long +30.226R against short +2.704R; ETH +14.090R / +2.942R; SOL +17.386R / +2.473R. The memo notes the earlier 1.4-year sample showed the opposite (short-led) and was called a bear-leg artefact; the long dominance may reflect bull-market exposure in the sample, not the rule |
| Low win rate | 36.2% on BTC; the result depends on a few large winners and the trailing exit |
| Baseline vs LIMIT-entry | The backtest enters at the signal bar's close and charges maker fees both ways. A LIMIT-first ticket is a different strategy and a different trial (D4 in [DECISIONS.md](../01-charter/DECISIONS.md); [PROFIT_PATH_PLAN.md](../06-plans/PROFIT_PATH_PLAN.md)). Fill risk and missed fills are not in these numbers |
| Stop fills | A stop touch is filled at the stop price in the backtest, with no slippage |
| Cost model | 0.080% is the maker-both-sides assumption; measured Demo costs are tracked separately (Track B in [PROFIT_FIRST_PLAN.md](../06-plans/PROFIT_FIRST_PLAN.md)). Funding paid or received during multi-day holds is not in the backtest |
| V2 margin | BTC and SOL miss the 95% floor by 0.4 and 0.2 points; the memo says that margin is inside the method's own uncertainty, and it is still a fail |
| V4 passes at the fold-count boundary | BTC has 6 of 10 positive folds against a 60% floor; one more losing fold would fail it |
| Out-of-sample edge is front-loaded (BTC) | In the walk-forward, the first six test windows (2021-07 to 2024-06) give +0.303R over 64 trades; the last four (2024-06 to 2026-06) give -0.006R over 61 trades. Computed from the fold table in [WALK_FORWARD_B1_BTCUSDT.md](../evidence/walk-forward/WALK_FORWARD_B1_BTCUSDT.md). The pooled +0.152R hides a recent flat period; only forward Demo can say whether it is decay or noise |
| PBO is within-grid only | The 27 cells are neighbours of one rule, so they are highly correlated and PBO is low by construction. It does not test the choice of B1 among all rules ever tried; that is what the trial ledger and V2 are for |
| Single cycle | One 5-6 year history per symbol |
| Wide stops | Median stop 9.8% to 17.6% of price, so per-trade dollar risk depends heavily on quantity rounding |

## 5. Code notes

- The module docstring in `trend_following.py` quotes the plan's smoke baseline
  ("next-bar-open fills, 0.31% round-trip"). The code and the backtest use the
  signal bar close and the 0.080% maker round trip. The docstring describes the
  plan, not the implementation.
- **D3 records the corrected figure, not the withdrawn one.** D3 states a corrected
  DSR over 29 trials: BTC 94.6%, ETH 82.2%, SOL 94.8%, floor 95%, and explicitly
  withdraws the earlier 98.4% and 87.1% as computed from wrong inputs
  ([DECISIONS.md](../01-charter/DECISIONS.md) D3). An earlier version of this card
  said D3 still records 87.1%; that was wrong. `METHOD_DECISION.md` and the BTC
  report agree with D3 at 94.6%.
- **Status of independent verification.** The B1 grid/report rework (Rework 3) has
  Maker evidence only: [REWORK3_GRID_PARITY.md](../evidence/REWORK3_GRID_PARITY.md).
  The independent Checker round C-1 recorded **FAIL** on criterion 9 — the grid
  changed trades in 48 of 81 full-history cells against the HEAD engine, because
  the grid's scan origin differed from `backtest_trend.backtest`
  ([CHECK_C-1.md](../evidence/CHECK_C-1.md)). Rework 3 addresses that; the Checker
  recheck happens under the prerequisite order in
  [TREND_FAMILY_COMPARISON.md](TREND_FAMILY_COMPARISON.md) §10. Nothing in this card
  should be read as C-1 acceptance, and passing unit tests are not a Checker verdict.
- The numbers in §2 and §3 above are quoted from the generated reports and were not
  recomputed for this card.

## 6. What would change the status

| Event | Effect |
|---|---|
| ~~Walk-forward with chronological train/test boundaries (V4)~~ | **Done** — V4 passes on all three symbols; see `docs/WALK_FORWARD_B1_*.md` |
| V2 passing under a documented, corrected DSR | Allows V3 to V6 in sequence |
| V6 with an owner-set tolerance | Needed before adoption |
| Forward Demo run (V7) | Needed before any move beyond Demo, which is a separate owner decision |

Last verified against code: 2026-12-02
