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
| **B1** H4 trend following | days | 9.8-17.6% | **pass** (0.005-0.008R) | **pass** (127-149 trades, 5.1-6.4y) | **pass** on BTC, **fail** on ETH and SOL | **not adoptable** |
| **B2** H1 compression breakout | hours-days | 0.3-0.6% | marginal | not run | not run | **not started** |

## 2. Method A: retired

The pre-registered test (`specs/scalping-feasibility-v1.json`, hash
`efbdea4bc8ede6178e0f78b1206bfe4a0708d06b7d4eb0f3b071feed2125705e`) met its kill
criteria on every timeframe. See [SCALPING_CLOSURE.md](./SCALPING_CLOSURE.md).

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

## 3. Method B1: measured on 2020-onward data, and why it is still not adoptable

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
| V2 net expectancy | **pass** | **fail** | **fail** | BTC: lower bound +0.031R, DSR 98.4%. ETH: lower bound -0.012R is not above 0. SOL: DSR 89.8% below the 95% floor |
| V3 plateau | **undetermined** | not reached | not reached | one cell per symbol; there is no parameter neighbourhood to inspect |
| V4 walk-forward | not reached | not reached | not reached | the sequence stops at the first non-pass |
| V5 concentration | not reached | not reached | not reached | the sequence stops at the first non-pass |
| V6 drawdown | **not run** | **not run** | **not run** | needs a Monte Carlo and an owner tolerance (decision O5) |

The gate sequence stops at the first gate that is not a pass, so on all three
symbols V4 and V5 were never evaluated. That is deliberate: a verdict about a
candidate that has already been rejected is not information. It does mean,
though, that the walk-forward and concentration work described below was run
**separately** and is not part of any symbol's gate result.

V2 is now the binding gate, and it fails on two of three symbols. The failure is
narrow but real: ETHUSDT's 90% bootstrap lower bound is -0.012R, so the positive
mean is not distinguishable from zero at that confidence, and SOLUSDT's Deflated
Sharpe of 89.8% does not clear the 95% floor once the three-symbol search is
counted. BTCUSDT's +0.221R with a +0.031R lower bound is the strongest of the
three, and it is *undetermined* rather than passing only because a single trial
cannot be deflated against itself.

**A caveat on BTCUSDT's V2 pass.** The Deflated Sharpe is computed over the
three trials in `docs/trials.jsonl`, and those three trials are the *same
parameters on three different symbols*. That is a legitimate trial count in the
narrow sense that three tests were run, but it is a weak dispersion estimate:
three points, all from one rule, cannot characterise the spread of a search
space. The DSR is also fed per-trade R as a Sharpe proxy, which is proportional
for a fixed sample but is still a proxy.

So BTCUSDT's V2 pass should be read as "this result survives deflation against
the three tests actually recorded", not as "this rule is proven". The way to
make it a real pass is to run a parameter grid on BTCUSDT and record every
cell — which is exactly what V3 needs too. V2 and V3 are blocked on the same
missing artifact.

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
  and excludes the current cell. BTCUSDT's V3 is therefore **undetermined**,
  not the pass the earlier wiring produced.

## 4. What the plan says to do next

The plan's order of work is B1 first (days 20-45), then B2 (days 35-60), holding
out the most recent 20-30% of data and touching it once per candidate.

For B1 to become adoptable it needs, in this order:

1. ~~**More data.**~~ **Done.** BTCUSDT, ETHUSDT and SOLUSDT H1/H4 now run from
   2020/2021, and B1 was re-run unchanged on all three.
2. **A parameter grid, recorded cell by cell.** `ledger.py` is now wired into
   both research scripts and `docs/trials.jsonl` holds 19 distinct trials (1 B1
   cell, 18 scalping cells). B1 still has only one cell, so its own family has
   no dispersion to deflate against and V3 has no neighbourhood to inspect.
   Running the grid is the single change that unblocks both V2 and V3.
3. **A walk-forward with anchored windows** of at least 6 months or 40 trades.
   The current 30-day folds hold about 20 trades each, which is too few to say
   anything about a fold.
4. **A drawdown tolerance chosen before the result is seen** (decision O5).

Item 2 is now the highest-value next step, because it is the only one that
converts an *undetermined* gate into a decided one.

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

**Adopt none, today.** B1 now has a real sample and a positive net result on
three symbols. It passes V0, V1 and V2 on BTCUSDT and fails V2 on ETHUSDT and
SOLUSDT. It cannot be adopted on that record, for three separate reasons:

1. **Two of three symbols fail the deflation gate.** A rule that works on one
   symbol out of three is a rule about that symbol until proven otherwise.
2. **V3 has never been evaluated.** One parameter cell has no neighbourhood, so
   there is no evidence the result is a plateau rather than a lucky point.
3. **It is not sizeable on this account.** At 984.39 USDT equity and 0.5% risk,
   one BTCUSDT step risks 6.00 USDT against a 4.92 USDT budget, so the position
   floors to zero. See section 4a.

The distinction from Method A is the whole point of the gate sequence. Method A
was tested and failed on every timeframe, including the one where cost was not
the binding constraint. Method B1 was tested and passed the first three gates on
one symbol. Reporting those as the same outcome would be as wrong as reporting
B1 as a success.

## 6. What would change this memo

| Event | Effect |
|---|---|
| ~~3 years of data for BTCUSDT~~ | **done** — V1 passes on all three symbols |
| A B1 parameter grid in the ledger | V2 and V3 both become evaluable |
| B1 passing V1-V6 | adopt B1, then V7 forward demo |
| B1 failing V4 | retire B1 the way A was retired |
| B2 measured | add a row to the scorecard |

## 7. What this memo does not claim

- It does not claim B1 has an edge. It claims B1 has a positive net measurement
  on three symbols over a full cycle, passes the first three gates on one of
  them, and is not sizeable on the account it would trade.
- It does not claim scalping is impossible. It claims this rule family, on this
  venue, at this fee tier, at these stop sizes, has no edge — and that the
  evidence is in [SCALPING_REALITY.md](./SCALPING_REALITY.md).
- It does not authorise live trading. Gate G1.6 is an owner sign-off on the
  plumbing, and V8 is a separate owner decision.
