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
| **B1** H4 trend following | days | 7.737% | **pass** (0.010R) | **undetermined** (30 trades, 1.4y) | **+0.158R**, no DSR | **not adoptable yet** |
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

## 3. Method B1: the first positive measurement, and why it is not adoptable

B1 reproduces the plan's smoke baseline exactly: 30 trades, mean net +0.158R,
40% win rate, median stop 7.737% of price, median hold 52 bars. The plan's own
smoke run reported 30 trades with the short side carrying the result, and this
run finds the same thing (+4.922R short against -0.181R long).

**What is genuinely encouraging:**

- V0 passes decisively. Cost is 0.010R at a 7.7% stop. The constraint that
  killed every scalping family is simply not present at this holding period.
- The result is positive *net*, not gross. It survives the maker round-trip.

**What blocks adoption:**

| Gate | State | Why |
|---|---|---|
| V1 sample | **UNDETERMINED** | 30 trades over 1.4 years against a 100-trade, 3-year minimum |
| V2 net expectancy | **UNDETERMINED** | no Deflated Sharpe: no trial ledger for this candidate |
| V3 plateau | **not run** | the parameters are the plan's baseline, not a grid |
| V4 walk-forward | **not run** | needs anchored windows of 6+ months or 40+ trades |
| V5 concentration | **would fail** | one side carries the entire result |
| V6 drawdown | **not run** | needs a Monte Carlo and an owner tolerance (decision O5) |

V5 is the one that matters most. A result carried by one side over one falling
market is a result about that market, not about a rule. The plan's own warning
applies: thirty trades in one falling market cannot support any claim.

## 4. What the plan says to do next

The plan's order of work is B1 first (days 20-45), then B2 (days 35-60), holding
out the most recent 20-30% of data and touching it once per candidate.

For B1 to become adoptable it needs, in this order:

1. **More data.** Three years spanning a bull and a bear leg, for BTCUSDT and
   then ETHUSDT and SOLUSDT. The project has 1.4 years of one regime.
2. **A trial ledger.** Every grid cell recorded, so the Deflated Sharpe uses the
   true trial count. `ledger.py` exists and is unused by this candidate.
3. **A walk-forward with anchored windows** of at least 6 months or 40 trades.
4. **A drawdown tolerance chosen before the result is seen** (decision O5).

None of these is a code change. They are data and discipline.

## 5. The decision

**Adopt none, today.** Not because B1 failed — it has not been tested properly —
but because it has not been tested properly.

The distinction is the whole point of the gate sequence. Method A was tested and
failed. Method B1 was measured and is promising. Reporting those as the same
outcome would be as wrong as reporting B1 as a success.

## 6. What would change this memo

| Event | Effect |
|---|---|
| 3 years of data for BTCUSDT | V1 becomes evaluable; B1 can be tested properly |
| A trial ledger for B1 | V2 becomes evaluable |
| B1 passing V1-V6 | adopt B1, then V7 forward demo |
| B1 failing V2 or V4 | retire B1 the way A was retired |
| B2 measured | add a row to the scorecard |

## 7. What this memo does not claim

- It does not claim B1 has an edge. It claims B1 has a positive measurement that
  is too small and too one-sided to be evidence of one.
- It does not claim scalping is impossible. It claims this rule family, on this
  venue, at this fee tier, at these stop sizes, has no edge — and that the
  evidence is in [SCALPING_REALITY.md](./SCALPING_REALITY.md).
- It does not authorise live trading. Gate G1.6 is an owner sign-off on the
  plumbing, and V8 is a separate owner decision.
