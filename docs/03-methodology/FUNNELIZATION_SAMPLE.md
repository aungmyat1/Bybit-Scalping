# Strategy funnelization: reference sample

Status: **reference example only.** The counts are illustrative, not measured
results from this project or from ag-edgelab. The owner supplied the sample on
2026-12-03, from an external review of the ag-edgelab funnel model.

The SMC sweep family stays closed in this project (D33). This page records the
*method*, not a strategy to run.

## What funnelization means here

Funnelization describes **one strategy** as an ordered sequence of measurable
decision rules in three layers:
1. market condition (the opportunity window)
2. rules
3. engine

Each opportunity either stops at a rule with a reason, or becomes a trade. The
funnel shows which rules do the work.

Funnelization is a **diagnostic**. It is not edge verification. Verification
is a separate procedure that runs on a frozen strategy; see
[GATES.md](GATES.md) and [EDGE_STATUS.md](EDGE_STATUS.md).

## Sample: SMC liquidity-sweep strategy (illustrative counts)

```mermaid
flowchart TD
  A["MARKET OPPORTUNITIES<br/>1,000"] --> B["SESSION + BIAS<br/>550"]
  B --> C["LIQUIDITY SWEEP<br/>210"]
  C --> D["DISPLACEMENT<br/>95"]
  D --> E["RETEST + RISK<br/>55"]
  E --> F["EXECUTED TRADES<br/>40"]
```

| Stage | Layer | Candidates in | Passed | Pass rate |
|---|---|---:|---:|---:|
| Session + bias | Market condition | 1,000 | 550 | 55% |
| Liquidity sweep | Rules (trigger) | 550 | 210 | 38% |
| Displacement | Rules (trigger) | 210 | 95 | 45% |
| Retest + risk | Rules (risk / geometry) | 95 | 55 | 58% |
| Executed trades | Engine (fill) | 55 | 40 | 73% |

**Final candidate retention: 4%** (40 of 1,000).

> Out of 1,000 opportunities, only 40 become trades. The purpose is not
> necessarily to increase that 4%. It is to discover whether those 40 trades
> are economically better than the opportunities rejected.

## Reading the sample

- **Selective does not mean profitable.** A funnel can reject 99% of
  opportunities and still lose money. The question for each stage is whether
  passed candidates beat rejected ones on net R, and what the stage does to
  **total** net R, not only to R per trade (selectivity cost, D33).
- **Rejected candidates have no trade.** Comparing passed with rejected
  candidates needs a stand-in outcome defined before the run, for example a
  fixed-horizon R with the same stop geometry, plus the furthest price moved for
  and against (MFE / MAE). Without it, the comparison is not valid.
- **Order matters.** Each stage is measured only on candidates that survived
  the stages before it.
- **Every rule variant counts as a trial.** It is recorded in the trial ledger.

## Sample 2: crypto trend continuation (owner-supplied, 2026-12-03)

This is an external review's sample: BTCUSDT perpetual, H1 trend, M15 structure,
**M5 entry**. All numbers in it are hypothetical. Its arithmetic is consistent:

- Every retention figure matches its stage's input and pass counts.
- The economics example works out: a 46% win rate, 1.8R wins, 1R losses and
  0.15R cost give +0.138R per trade, or +23.7R over 172 trades.

| Stage | Layer | Input | Pass | Retention |
|---|---|---:|---:|---:|
| S1 Trend context (H1 > EMA 50, slope up) | Market condition | 10,000 | 4,600 | 46.0% |
| S2 Pullback into breakout/retest zone | Market condition (location) | 4,600 | 1,800 | 39.1% |
| S3 Structure break after pullback | Rules (trigger) | 1,800 | 760 | 42.2% |
| S4 Closed-bar confirmation | Rules (confirmation) | 760 | 420 | 55.3% |
| S5 Relative volume ≥ 1.2 | Rules (confirmation) | 420 | 260 | 61.9% |
| S6 Entry availability | Engine | 260 | 235 | 90.4% |
| S7 Stop/target geometry (net R:R ≥ 1.5) | Rules (risk) | 235 | 180 | 76.6% |
| S8 Execution eligibility | Engine | 180 | 172 | 95.6% |
| S9 Outcome resolved | Audit | 172 | 172 | 100% |

### What the sample teaches

- **Judge a confirmation rule on total R, not only R per trade.** In the
  sample's RVOL experiment, keeping the filter gives 172 trades × 0.18R = 31.0R.
  Removing it gives 260 × 0.09R = 23.4R. The parent wins on both measures here.
  The sample is right that the decision also needs drawdown, costs, funding and
  uncertainty.
- **Censored outcomes.** Trades still open at the end of the horizon are
  reported separately.
- **Stand-in outcomes.** Rejected setups get a pre-defined stand-in outcome and
  are never called trades.

### Why the sample does not fit this project as written

1. **An M5 entry with a swing-low stop fails the cost screen.** This project
   measured M15 cost at 0.552R against a V0 limit of 0.15R. A stop must be at
   least about 0.53% of price on the maker path
   ([CLOSED_SCALPING.md](../04-strategies/CLOSED_SCALPING.md)). M5 pullback
   stops are smaller still.
2. **The cost check must come first.** A cost-floor stage (stop distance at or
   above the cost floor) belongs early in the funnel, not after confirmation.
3. **Removing a filter is a rule-removal experiment.** The child "no RVOL
   filter" needs owner authority; it is not authorized now (D31).
4. **No bid/ask or order-book history exists here.** Friction comes from
   `costs-v1`, not from timestamped quotes.

The adapted version is the candidate
[B3_TREND_CONTINUATION.md](../04-strategies/B3_TREND_CONTINUATION.md).
