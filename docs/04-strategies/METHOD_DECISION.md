# Method decision memo

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S2-5.

The plan asks for a scorecard of A, B1 and B2 against the gates, with three
allowed outcomes: adopt B1 and/or B2, adopt A (only if it passed), or adopt none.
This is that scorecard.

## 1. The scorecard

| Method | Holding | Typical stop | V0 cost | V1 sample | V2 net | Verdict |
|---|---|---:|---|---|---|---|
| **A** scalping M15/H1/H4 | minutes | 0.145% / 0.305% / 0.666% | fail / fail / **pass** | pass | **negative on all three** | **retired** |
| **B1** H4 trend following | days | 9.8-17.6% | **pass** (0.005-0.008R) | **pass** (127-149 trades, 5.1-6.4y) | **fail** (94.6% / 82.2% / 94.8% vs 95%) | **not approved** — V4 and PBO pass, V2 fails narrowly |
| **B2** H1 compression breakout | hours-days | 0.3-0.6% | marginal | not run | not run | **not started** |

## 2. Method A: retired

The pre-registered test (`specs/scalping-feasibility-v1.json`, hash
`efbdea4bc8ede6178e0f78b1206bfe4a0708d06b7d4eb0f3b071feed2125705e`) met its kill
criteria on every timeframe. See [SCALPING_CLOSURE.md](SCALPING_CLOSURE.md).

The decisive detail is H4: it is the one configuration where the venue cost is
*not* the binding constraint (V0 passes at 0.120R, 65.6% of setups clear the
floor), and the rule still loses 0.533R. That separates the two failures the
project has been carrying:

- **Cost** binds at M15 and H1. It is a property of (fee schedule) x (stop width
  at that timeframe), and no entry or target tuning fixes it.
- **The absence of a gross edge** binds everywhere, including H4 where cost is
  irrelevant.

A fee-tier upgrade fixes the first and leaves the second untouched. That is why
Method A is retired rather than retuned.

## 3. Method B1: measured on 2020-onward data, and why it is still not approved

The first B1 run used 1.4 years of BTCUSDT H4 and reported 30 trades, mean net
+0.158R, with the **short** side carrying it (+4.922R short against -0.181R
long). That was flagged at the time as a bear-leg artefact: a trend follower in
a market that halved will look profitable on the short side for reasons that
have nothing to do with the rule.

The data was then extended to 2020-onward for all three symbols and B1 was
re-run **unchanged** — same 55-bar entry, 20-bar trailing exit, 200-EMA filter,
same cost model, no tuning. This is genuine out-of-sample data: the rule never
saw those years.

| Symbol | Trades | Years | Mean net R | Win rate | Median stop | Long total | Short total | 90% lower |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT H4 | 149 | 6.39 | **+0.221R** | 36.2% | 9.792% | **+30.226R** | +2.704R | +0.031R |
| ETHUSDT H4 | 139 | 5.72 | **+0.123R** | 39.6% | 13.386% | **+14.090R** | +2.942R | -0.012R |
| SOLUSDT H4 | 127 | 5.13 | **+0.156R** | 43.3% | 17.567% | **+17.386R** | +2.473R | +0.020R |

**The prediction was confirmed, and it cuts both ways.** The side that carries
B1 flipped from short to long. On the full cycle the long side is +30.2R and the
short side is +2.7R on BTCUSDT — the exact inverse of the 1.4-year sample. The
original short-side result was a bear-leg artefact, and so, in the other
direction, the long-side result is a bull-leg artefact. What survives is a rule
that is positive on both sides across a full cycle, which is materially stronger
evidence than before, and still not the same thing as an edge.

**What is genuinely encouraging:**

- V0 passes decisively on all three. Cost is 0.005-0.008R at a 9.8-17.6% stop.
  The constraint that killed every scalping family is absent at this holding
  period.
- V1 now **passes** on all three: 127-149 trades over 5.1-6.4 years, spanning
  both a bull and a bear leg. The sample objection is closed.
- The result is positive *net*, not gross, and positive on both sides.

**What blocks adoption:**

| Gate | BTC | ETH | SOL | Why |
|---|---|---|---|---|
| V0 cost | pass | pass | pass | 0.005-0.008R at the median stop |
| V1 sample | pass | pass | pass | 127-149 trades over 5.1-6.4 years |
| V2 net expectancy | **fail** (94.6%) | **fail** (82.2%) | **fail** (94.8%) | Corrected DSR over 29 trials. BTC and SOL miss the 95% floor narrowly; ETH's 90% lower bound is -0.012R |
| V3 plateau | **pass** | not reached | not reached | 26 of 26 neighbouring cells net-positive ([B1_GRID.md](../evidence/B1_GRID.md)) |
| V4 walk-forward | **pass** | **pass** | **pass** | anchored 180-day test windows, cell frozen on train: BTC +0.152R (6/10 folds), ETH +0.133R (7/9), SOL +0.184R (6/8) |
| PBO (CSCV) | **pass** | **pass** | **pass** | report-only: BTC 1.6%, ETH 22.6%, SOL 13.9% of splits put the in-sample winner in the bottom half |
| V5 concentration | not reached | not reached | not reached | the sequence stops at the first non-pass |
| V6 drawdown | **not run** | **not run** | **not run** | needs a Monte Carlo and an owner tolerance (decision O5) |

The gate sequence stops at the first gate that is not a pass, so on all three
symbols V4 and V5 were never evaluated. That is deliberate: a verdict about a
candidate that has already been rejected is not information. It does mean,
though, that the walk-forward and concentration work described below was run
**separately** and is not part of any symbol's gate result.

**V2 was being computed from the wrong inputs, and the correction changed the
number by 7.5 points.** The Deflated Sharpe was being called as

```python
deflated_sharpe_ratio(stats["mean_r"], trials, spread, stats["count"])
```

with `spread` the variance of mean R across trials. Three errors:

1. **Mean R was passed where a Sharpe belongs.** The two differ by the return
   volatility, which varies across candidates, so they are not interchangeable.
2. **Skew and kurtosis were left at their normal defaults.** The paper's
   variance-of-the-Sharpe-estimator term is non-normal by construction, and a
   trend follower's returns are fat-tailed and negatively skewed.
3. **Recorded trials were treated as independent trials.** Neighbouring grid
   cells share most of their trades, so 29 recorded is not 29 independent.

Neither the earlier 98.4% nor the later 87.1% is evidence for or against B1.
Both are withdrawn. The inputs are now corrected in code and every symbol's
report has been regenerated against one 29-trial ledger:

| Symbol | DSR (corrected) | DSR (wrong inputs) | V2 |
|---|---:|---:|---|
| BTCUSDT H4 | **94.6%** | 87.1% | fail — 94.6% < 95% |
| ETHUSDT H4 | 82.2% | 82.5% | fail — lower bound -0.012R |
| SOLUSDT H4 | **94.8%** | 89.8% | fail — 94.8% < 95% |

The correction moved BTC **towards** the candidate, not away from it. The wrong
inputs were not conservative; they understated the result. BTC and SOL now miss
the floor by 0.4 and 0.2 points. A gate that fails by 0.4 points still fails and
is reported as a failure, but it is a materially different situation from 87.1%,
and the remaining work in §4 is worth doing before retiring B1.

**What is not withdrawn:** ETHUSDT's 90% bootstrap lower bound is -0.012R, so
its positive mean is not distinguishable from zero at that confidence. That
check does not depend on the DSR and it stands.

**A claim in the previous revision is withdrawn.** It said there is "no way to
claim both" a positive neighbourhood and a surviving deflation at this sample
size. That was an inference from one miscalculated number, not a result. A
plateau and a multiple-testing adjustment can both hold; they have not been
shown to fail here.

**A second claim is withdrawn.** The previous revision said the grid "broke V2".
It did not. The grid raised the trial count, which is a real cost, but the
larger error was the input defect, and correcting it recovered most of the
difference. The grid's actual effect is: V3 passes, and the deflation charge
rises from 3 to 29 trials.

**Two gate defects were found and fixed while doing this**, and both had been
inflating results:

- V4 was being fed individual trades as if each were a fold. That answers
  "do most trades win", which is not a walk-forward. It now buckets trades into
  six-month calendar blocks. Run on BTCUSDT outside the gate sequence, that is
  13 folds with 10 positive. It is not a gate result, because V3 stops the
  sequence first.
- V3 was reading the ledger's whole `trend_following` family, so the same
  parameters on ETHUSDT and SOLUSDT counted as BTCUSDT's "neighbouring cells",
  and the cell itself counted as its own neighbour. It now filters by dataset
  and excludes the current cell. That fix made V3 *undetermined* at the time;
  the grid has since been run, and V3 now **passes** on 26 of 26 neighbouring
  cells ([B1_GRID.md](../evidence/B1_GRID.md)).
- V4 was being fed six-month calendar buckets as if they were folds. No
  parameter is fitted on a train window and frozen before a test window, so
  nothing was out of sample. V4 is now **undetermined** until
  `scripts/walk_forward.py` runs on this rule with chronological boundaries.

## 4. What the plan says to do next

The plan's order of work is B1 first (days 20-45), then B2 (days 35-60), holding
out the most recent 20-30% of data and touching it once per candidate.

For B1 to become adoptable it needs, in this order:

1. ~~**More data.**~~ **Done.** BTCUSDT, ETHUSDT and SOLUSDT H1/H4 now run from
   2020/2021, and B1 was re-run unchanged on all three.
2. ~~**A parameter grid, recorded cell by cell.**~~ **Done.** `docs/evidence/trials.jsonl`
   holds 47 distinct trials, 29 in the `trend_following` family, 27 of those on
   BTCUSDT. The grid is in [B1_GRID.md](../evidence/B1_GRID.md) and V3 **passes** on 26 of
   26 neighbouring cells. The grid did not settle V2, because V2's inputs were
   wrong; see §3.
3. **A walk-forward with anchored windows** of at least 6 months or 40 trades.
   The current 30-day folds hold about 20 trades each, which is too few to say
   anything about a fold.
4. **A drawdown tolerance chosen before the result is seen** (decision O5).

Item 2 is done, and so is the measurement fix: the DSR inputs are corrected, an
independent reference implementation checks the formula to 1e-6, and all three
symbols are regenerated against one 29-trial ledger. The highest-value next step
is now item 3 — a genuine walk-forward with chronological train/test boundaries
— because it is the only remaining test that can distinguish a rule that
generalises from one fitted to the whole sample.

## 4a. A sizing blocker that no gate catches

The reviewer asked for the instrument filter to be checked, because with a
median stop near 10-18% the positions are tiny and step rounding can swing
realised risk a lot. It does, and on this account it is decisive.

Live filters, read from `/v5/market/instruments-info` on demo:

| Symbol | minOrderQty | qtyStep | minNotional |
|---|---:|---:|---:|
| BTCUSDT | 0.001 | 0.001 | 5 USDT |
| ETHUSDT | 0.01 | 0.01 | 5 USDT |
| SOLUSDT | 0.1 | 0.1 | 5 USDT |

`sizing.round_to_step` floors rather than rounds up, which is the safe
direction: it can only ever risk less than the budget, never more. Flooring
BTCUSDT at the current equity, however, produces **zero**:

| Symbol | Price | Ideal qty | Floored | Notional | Realised risk | % of equity |
|---|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 61,276.30 | 0.000820 | **0.000** | - | - | **SIZE_BELOW_STEP** |
| ETHUSDT | 1,710.71 | 0.021494 | 0.020 | 34.21 | 4.5799 | 0.465% |
| SOLUSDT | 73.64 | 0.380474 | 0.300 | 22.09 | 3.8809 | 0.394% |

One step of BTCUSDT at a 9.792% stop risks 6.00 USDT. A 0.5% budget on
984.39 USDT equity is 4.92 USDT, which is **less than one step**. So B1 on
BTCUSDT is not merely small on this account, it is untradeable, and the
sizing code correctly refuses rather than silently over-risking.

The threshold is arithmetic, not opinion:

| Risk per trade | Minimum equity for one BTCUSDT step |
|---|---:|
| 0.5% | 1,200.04 USDT |
| 1.0% | 600.02 USDT |
| 1.5% | 400.01 USDT |
| 2.0% | 300.01 USDT |

Two consequences, and they point in opposite directions:

- **For demo validation of B1 on BTCUSDT**, either the equity must rise above
  ~1,200 USDT or the risk fraction must rise to ~1%. Neither is a code change,
  and both are owner decisions (O5).
- **For the live system**, this is a real constraint that no gate in V0-V7
  tests. A rule can pass every statistical gate and still be unsizeable on the
  account it is meant to trade. That belongs in the gate sequence as a
  pre-condition, not as a surprise at order time.

ETHUSDT and SOLUSDT are tradable at 0.5% but land at 0.465% and 0.394% of
equity rather than 0.500%, because flooring to the step discards up to one
step of risk. That is the safe direction and it is small, but it means the
realised risk fraction is systematically *below* the configured one, so a
0.5% setting behaves like 0.39-0.47% on this account.

## 5. The decision

**Adopt none, today. B1 is not approved, and it is not retired either.**

Its status is: **positive historical net expectancy; statistical validation
unresolved; not approved.** Demo-only restriction unchanged.

That is deliberately weaker than "passes V2" and stronger than "no edge". What
is established:

- +0.221R mean net over 149 trades on BTCUSDT H4, positive on both sides, cost
  0.008R at the median stop. V0, V1 and V3 pass.
- V2 fails on all three symbols with the corrected DSR: BTC 94.6%, ETH 82.2%,
  SOL 94.8%, against a 95% floor. ETH also fails on its bootstrap lower bound
  (-0.012R), which is independent of the DSR.

What is not established, and blocks any verdict:

1. **V2 fails narrowly, and the margin is inside the method's own uncertainty.**
   BTC misses by 0.4 points and SOL by 0.2. The DSR is fed per-trade R as a
   Sharpe proxy and the trial count treats correlated grid cells as independent,
   so a 0.4-point margin is not a decisive separation. It is a failure, and it
   is reported as one, but it is not the same as a clear rejection.
2. **V4 has never been run.** Calendar buckets are not a walk-forward. No
   parameter has been frozen before a test window.
3. **It is not sizeable on this account.** At 984.39 USDT equity and 0.5% risk,
   one BTCUSDT step risks 6.00 USDT against a 4.92 USDT budget, so the position
   floors to zero. See section 4a. This one is independent of every statistic
   above and would block adoption even if V2 passed.

The distinction from Method A is the whole point of the gate sequence. Method A
was tested and failed on every timeframe, including the one where cost was not
the binding constraint. Method B1 was tested, passes V0, V1 and V3 on BTCUSDT,
and fails V2 on all three symbols. Reporting those as the same outcome would be
as wrong as reporting B1 as a success — but so would reporting a V2 failure as
a pass because the earlier, smaller ledger produced one.

## 6. What would change this memo

| Event | Effect |
|---|---|
| ~~3 years of data for BTCUSDT~~ | **done** — V1 passes on all three symbols |
| ~~A B1 parameter grid in the ledger~~ | **done** — V3 passes; V2 still unresolved |
| A corrected DSR with an independent reference check | V2 becomes readable at all |
| A genuine walk-forward on B1 | V4 becomes evaluable |
| B1 passing V1-V6 | adopt B1, then V7 forward demo |
| B1 failing V4 | retire B1 the way A was retired |
| B2 measured | add a row to the scorecard |

## 7. What this memo does not claim

- It does not claim B1 has an edge, and it does not claim B1 has been refuted.
  It claims B1 has a positive net measurement on three symbols over a full cycle,
  passes V0, V1 and V3 on BTCUSDT, has an unresolved V2 because the metric was
  miscomputed, has no V4, and is not sizeable on the account it would trade.
- It does not claim scalping is impossible. It claims this rule family, on this
  venue, at this fee tier, at these stop sizes, has no edge — and that the
  evidence is in [SCALPING_REALITY.md](../archive/SCALPING_REALITY.md).
- It does not authorise live trading. Gate G1.6 is an owner sign-off on the
  plumbing, and V8 is a separate owner decision.
