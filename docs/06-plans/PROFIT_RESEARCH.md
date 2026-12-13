# Profit research: FX and crypto, open source, and what AI actually adds

Status: research pass, 2026-12-01. Analysis only. Nothing here authorises live
trading, adopts a strategy, or claims an edge. Read with
[OBJECTIVE.md](../01-charter/OBJECTIVE.md) §7 (non-goals) in force.

## 1. The question, and the honest shape of the answer

The question was: how do professional retail traders and SMC traders actually
make money, what open-source systems exist, and how should AI help.

The answer splits into three claims that must not be merged:

| Claim | Evidence state |
|---|---|
| A trading *method* can be profitable | Not established for any method tested in this repo. Two families tested, both failed. |
| AI can improve *research throughput and discipline* | Supported by several 2025-2026 papers, including one that reports its own failures. |
| AI can *predict* price well enough to trade | Contradicted by the strongest recent evidence. |

The third row is the one that matters most, because it is the one the market
sells hardest.

## 2. What this repo has already measured

Before importing any outside method, note what the local record already says.
This is the only evidence in this document that was produced on this venue, at
this fee tier, on this account.

| Family | SMC concept it implements | Setups | Median stop | Cost in R (taker) | Result |
|---|---|---:|---:|---:|---|
| Opening Range Fade | session range + sweep | 494 | 0.048% | 3.10R | retired |
| Hourly Box Sweep | liquidity sweep / stop hunt | 2087 | 0.047% | 3.10R | no edge |
| Failed Daily Level | liquidity sweep at a level | 385 | 0.048% | 3.10R | no edge |
| EMA Pullback | trend continuation | 2108 | 0.087% | 3.10R | no edge |
| VWAP Bounce | mean reversion to a level | 701 | 0.053% | 3.10R | no edge |
| B1 H4 trend following | Donchian breakout + EMA filter | 149 | 9.79% | 0.008R | positive net, fails V2 |

Source: [COST_REALITY.md](../evidence/COST_REALITY.md), [METHOD_DECISION.md](../04-strategies/METHOD_DECISION.md).

The pattern is not "the rules were wrong". It is that **every short-timeframe
family places its stop just beyond a recent wick, and a recent wick on M15 is
about five basis points, while the round trip costs thirty-one.** The cost is
6x the risk unit. No entry refinement fixes a 6x cost.

B1 escapes this only because its stop is 9.8% of price, which makes cost
0.008R. That is the single most transferable finding in the repo: **holding
period, not signal quality, is what decides whether a venue's fee schedule
permits a strategy at all.**

## 3. SMC terminology against market microstructure

The user-supplied framework's translation table is correct in substance. What
it does not say is what the translation implies for cost, which is the part
that decides profitability.

| SMC term | Microstructure reality | Consequence for a retail trader |
|---|---|---|
| Liquidity sweep / stop hunt | A block needs counterparties; resting stops supply them | The event is real, but you are the liquidity being taken, not the taker |
| Fair Value Gap | A price band with no two-way trade — aggressive orders consumed all resting size | Real, but it is a *record of past aggression*, not a resting order |
| Order Block | The last counter-trend candle before a displacement | A descriptive label on a bar; no order sits there |
| Break of Structure | Dow-theory higher-high / lower-low confirmation | Identical to a Donchian breakout, which is what B1 already is |
| Change of Character | First lower-high after a higher-high sequence | Identical to a short-lookback Donchian flip |

Two implications follow, and both are testable rather than rhetorical:

1. **SMC is not a separate edge source; it is a vocabulary for price
   structure.** B1's 55-bar Donchian entry *is* a break of structure. The repo
   already trades the SMC concept that survives cost, and it does so at H4
   where the stop is wide enough to clear the fee.
2. **The SMC concepts that fail here fail for a cost reason, not a concept
   reason.** A sweep on M15 is a real event. It is simply not worth 3.1R to
   trade. The same sweep on H4, with a 10% stop, costs 0.008R — and that is
   exactly the configuration B1 tests.

So the productive reading of SMC for this project is: **keep the structure
vocabulary, move the timeframe until cost stops binding, then test.** That is
what B1 is. It is not a rejection of SMC; it is SMC at a holding period the fee
schedule permits.

### 3a. A correction to the supplied framework

The framework cites "90%+ of retail traders fail" from prop-firm payout
statistics. That figure is a marketing number from firms that profit from
resets, not a peer-reviewed measurement, and it should not be used as evidence.
The peer-reviewed figure already recorded in [REUSE.md](../archive/REUSE.md) is stronger
and narrower: Barber, Lee, Liu & Odean, `10.1016/j.finmar.2013.05.006` — fewer
than 1% of Taiwan day traders are persistently profitable **net of fees**. The
word "net" is the whole finding, and it is the same finding this repo
reproduced independently at 3.10R of cost per trade.

## 4. Open-source landscape (verified, with licences)

Every licence below was read from the repository's `LICENSE` file, not from a
badge. This matters because [RESEARCH_WORKFLOW.md](../03-methodology/RESEARCH_WORKFLOW.md)
forbids copying GPL code.

### 4a. Execution and infrastructure

| Project | Stars | Licence | What it is | Use here |
|---|---:|---|---|---|
| `freqtrade/freqtrade` | 57k | GPL-3.0 | Crypto bot, backtest, hyperopt, protections | **Read only.** `lookahead-analysis` is the concept worth copying |
| `hummingbot/hummingbot` | 21k | Apache-2.0 | Market making, connectors, per-endpoint rate limits | Portable with attribution |
| `ccxt/ccxt` | 45k | MIT | 100+ exchange unified API | Not needed; `transport.py` is signed V5 and narrower |
| `jesse-ai/jesse` | 8.9k | MIT | Backtest framework, session as persisted entity | Portable |
| `nkaz001/hftbacktest` | 5.2k | MIT | L2/L3 order-book backtest with queue position and latency | The only credible path to testing microstructure claims |
| `microsoft/qlib` | 51k | MIT | ML quant platform, RD-Agent loop | Portable; heavy |
| `AI4Finance-Foundation/FinRL` | 17k | MIT | RL for trading | Portable; RL is not the current bottleneck |
| `virattt/ai-hedge-fund` | 65k | MIT | Multi-agent LLM equity research | Reference for agent decomposition only |
| `TauricResearch/TradingAgents` | 124k | Apache-2.0 | Multi-agent LLM trading firm simulation | Reference; see §5 |
| `shiyu-coder/Kronos` | — | MIT | K-line foundation model, 12B records, 45 exchanges | Candidate feature source; see §5 |
| `henryzhangpku/autonomous-quant-researcher` | — | MIT | Bounded LLM research loop with one-shot holdout | **The closest match to this repo's philosophy** |
| `Starlien95/Awesome-TradingAI` | — | MIT | Backtest → paper → live benchmark harness | Reference for the three-stage protocol |

### 4b. What no open-source project provides

Consistent with the gap already recorded in [REUSE.md](../archive/REUSE.md): no project
records **"no trade" decisions with reason codes as a first-class auditable
artifact**. freqtrade's `ProtectionReturn` covers suppression, not candidate
rejection. This repo's `scan.py` / `DecisionRecord` still fills that gap, and
nothing found in this pass duplicates it.

## 5. What AI actually contributes — verified papers

Each row states what changes in this repo because of the finding. A source that
changes nothing is not listed.

| Paper | Finding | What it changes here |
|---|---|---|
| **FINSABER**, arXiv `2505.07078`, KDD 2026 | LLM timing strategies' reported advantages **deteriorate significantly** over 2 decades and 100+ symbols; they are over-conservative in bull markets and over-aggressive in bear markets | Confirms the decision not to put an LLM in the signal path. An LLM timing layer would be a new unvalidated family, not an upgrade |
| **Profit Mirage**, arXiv `2510.07920` | Backtested LLM returns "evaporate once the model's knowledge window ends" — information leakage, not skill | Any LLM-derived signal must be tested only on data after the model's cutoff. This is a hard constraint on any future AI card |
| **Hard to Fool**, arXiv `2611.06607` (MIT code) | A bounded loop where "the model proposes, and only trusted code decides". Most hypotheses fail and are reported. One survivor with Sharpe ≈3 in discovery and validation **fell to 0.26 on its single holdout use** | The strongest design template found. It is the same architecture as this repo's gates, and it supplies the missing piece: a holdout that can be opened **exactly once**, after a durable receipt |
| **Trading Agents or Market Crashers**, arXiv `2609.19705` | Across 15 academic schemes, **no paper describes a halt that skips LLM inference**, and the 7 code releases enforce **no stop-loss or position limit outside the LLM**. Three LLMs sell whole positions on a fake headline | Validates this repo's existing design: `guard.py`, `limits.py` and the `HALT` sentinel all sit outside any model. This is now a cited justification, not just a preference |
| **Can AI Make Money in Crypto**, arXiv `2609.34510` | Three-stage benchmark: backtest → exchange paper → real money, quantifying the backtest-to-realisation gap | Supplies the vocabulary for the gap between this repo's R1 (plumbing) and R3 (decision quality) |
| **Kronos**, arXiv `2508.02739` (MIT) | K-line foundation model; +93% RankIC over the leading TSFM, 9% lower volatility MAE | A candidate *feature* source, not a strategy. Would need its own pre-registration and gates |
| **Lopez-Lira & Tang**, arXiv `2304.07619` | GPT-4 scores predict the **initial market reaction** to news at ~90% portfolio-day hit rate, and the drift after it; returns **decline as LLM adoption rises** | The tradable part is the drift, not the reaction, and the edge is decaying. Not a basis for a retail system |
| **TradingAgents**, arXiv `2412.20138` (Apache-2.0) | Multi-agent analyst/debate/risk-team framework; reports better cumulative return, Sharpe and drawdown than baselines | Equity/fundamental, not crypto intraday. Reference for agent decomposition only |
| **Kim, Muhn & Nikolaev**, arXiv `2407.17866` | **Withdrawn** — a co-author found inconsistencies while replicating | Recorded as a rejection. A widely-cited "LLM beats analysts" result that did not survive replication |

### 5a. The synthesis

The evidence supports one role for AI and rejects another:

- **Supported:** AI as a *research and discipline layer* — proposing
  hypotheses, writing the harness, enforcing pre-registration, refusing
  duplicates, keeping the ledger, and reporting its own failures. This is what
  `Hard to Fool` does and what this repo's gates already do.
- **Rejected:** AI as a *price predictor* in the signal path. FINSABER and
  Profit Mirage are the two strongest recent results, and both are negative.

That is also the architecture this repo already chose, independently, before
these papers were read. The papers do not change the design; they supply the
citation for it.

## 6. A defect found while doing this pass, and its correction

The research pass required re-reading the gate results, and the re-read found
that **the memo's V2 verdict for BTCUSDT was stale and contradicted by the
repo's own generated artifact.**

| Artifact | Said | State |
|---|---|---|
| `docs/04-strategies/METHOD_DECISION.md` §3 | "V2 **pass** on BTC, DSR 98.4% over 3 trials" | **stale** |
| `docs/04-strategies/METHOD_DECISION.md` §3 | "one cell per symbol; there is no parameter neighbourhood" | **stale** — 27 cells exist |
| `docs/04-strategies/METHOD_DECISION.md` §4 | "19 distinct trials (1 B1 cell, 18 scalping cells)" | **stale** — 47 distinct |
| `docs/evidence/BACKTEST_TREND.md` | "DSR 98.4% over 3 trials" | **stale** |
| `docs/evidence/BACKTEST_TREND_BTC_FULL.md` | "V2 **fail**, DSR 87.1% over 29 trials" | **right verdict, wrong inputs** — see 6a |

Re-running `scripts/backtest_trend.py --no-ledger` against the ledger reproduced
a V2 failure at DSR 87.1% over 29 trials.

### 6a. But the 87.1% was not a valid DSR either

The first correction was itself wrong, and the reason matters more than the
number. `scripts/backtest_trend.py` was calling

```python
deflated_sharpe_ratio(stats["mean_r"], trials, spread, stats["count"])
```

with `spread = dispersion(ledger.expectancies(...))`. Three separate errors:

1. **Mean R was passed where a Sharpe belongs.** The Deflated Sharpe deflates a
   Sharpe ratio. Mean R and Sharpe differ by the return volatility, which varies
   across candidates, so the two are not interchangeable. The dispersion was
   likewise the variance of mean R, not of Sharpe.
2. **Skew and kurtosis were left at their normal defaults.** The paper's
   variance-of-the-Sharpe-estimator term is non-normal by construction; a trend
   follower's returns are fat-tailed and negatively skewed, so the defaults
   understate the estimator variance.
3. **The trial count conflated recorded with independent.** 29 recorded trials
   are not 29 independent tests: neighbouring grid cells share most of their
   trades, so the effective number of independent trials is lower. The DSR as
   implemented charges for the full count, which is conservative, but the
   distinction must be stated rather than implied.

So the honest status of the earlier numbers is: **98.4% was computed from an
incomplete ledger, and 87.1% was computed from the wrong inputs.** Neither is
evidence for or against B1.

### 6a-1. What the corrected calculation actually gives

With Sharpe, its across-trial variance, and the candidate's own skew and
kurtosis, all three symbols regenerated against the same 29-trial ledger:

| Symbol | Trades | Mean net R | DSR (corrected) | DSR (wrong inputs) | V2 |
|---|---:|---:|---:|---:|---|
| BTCUSDT H4 | 149 | +0.221R | **94.6%** | 87.1% | fail (94.6% < 95%) |
| ETHUSDT H4 | 139 | +0.123R | 82.2% | 82.5% | fail (lower bound -0.012R) |
| SOLUSDT H4 | 127 | +0.156R | **94.8%** | 89.8% | fail (94.8% < 95%) |

Two things follow, and both matter:

- **The correction moved BTC by 7.5 points, in the direction that favours the
  candidate.** The wrong inputs were not conservative; they understated the
  result. That is the opposite of what a sloppy calculation usually does, and it
  is why the correction had to be made before any verdict was recorded.
- **BTC and SOL now sit just under the 95% floor** — 94.6% and 94.8%. A gate
  that fails by 0.4 points is a gate that fails, and it must be reported as a
  failure. But it is a materially different situation from 87.1%, and calling
  both "V2 fail" without the number would hide that.

The verdict does not change: **V2 fails on all three symbols.** What changes is
that the failure is now a real measurement rather than an artefact of a
miscalculation, and it is narrow enough that the remaining work in §7 is worth
doing before retiring B1.

### 6b. What was corrected

| Change | File | Why |
|---|---|---|
| `Trial.sharpe_r` recorded per trial | `ledger.py` | The DSR needs Sharpes; mean R cannot substitute |
| `Ledger.sharpes()` | `ledger.py` | Dispersion across trials, skipping trials with no Sharpe rather than approximating |
| `trial_sharpe_variance()` | `report.py` | The across-trial `Var(SR_n)` the paper specifies, distinct from the within-trial proxy |
| `trade_moments()` | `report.py` | Returns Sharpe, skew and kurtosis from one series, so they cannot be paired across series |
| DSR call uses Sharpe + own moments | `backtest_trend.py` | Fixes errors 1 and 2 |
| V4 no longer fed calendar buckets | `backtest_trend.py` | See 6c |
| Sharpe recorded by the grid and the feasibility run | `b1_grid.py`, `scalping_feasibility.py` | So the ledger can support a real deflation |

### 6c. Calendar buckets were being reported as a walk-forward

`v4_walk_forward(stats["mean_r"], half_year_folds(trades))` grouped trades into
six-month blocks and passed the block totals as "folds". That is not a
walk-forward: no parameter is fitted on a train window and frozen before a test
window, so nothing is out of sample. It answers "were most half-years
profitable", which is a different and much weaker question.

V4 is now left **undetermined** in this script, with the reason stated, until
`scripts/walk_forward.py` runs on this rule with chronological train/test
boundaries. `walkforward.py` already implements `anchored_splits` and
`verify_no_leakage`; what is missing is a B1 adapter, not a mechanism.

### 6d. V2 and V3 are not inherently incompatible

The earlier text claimed there is "no way to claim both at this sample size".
That was an inference from one calculation, not a result. A positive parameter
neighbourhood and survival of a multiple-testing adjustment can both hold; they
did not hold here because the deflation was computed from the wrong inputs. The
claim is withdrawn.

### 6e. A smaller grid cannot reset the research history

Shrinking the grid to five cells to obtain a pass would not be a smaller search.
The 27 cells were run and their results are known, so any later five-cell
"pre-registration" is informed by them. The ledger is append-only precisely so
that this cannot be laundered. If a narrower hypothesis is registered, it must
be registered as a **new candidate on genuinely untouched data**, with the
existing 27 cells still counted against it.

### 6f. Two reproducibility defects, one fixed

1. **`docs/evidence/trials.jsonl` was gitignored.** `.gitignore` line 6 is `*.jsonl`, so
   the ledger the DSR depends on was not version controlled. Fixed: the file is
   now explicitly un-ignored and tracked. A DSR computed from an uncommitted
   file cannot be reproduced from the repository, which contradicts OBJECTIVE
   §8 item 3.
2. **`docs/evidence/B1_GRID.md` was untracked.** The V3 evidence is now tracked too.

### 6g. A concentration the gate does not catch

V5 passes on the base cell (+0.046R after removing the best three trades), and
both sides are positive, so the side check passes too. But the split is:

| Side | Trades | Total R | Mean R |
|---|---:|---:|---:|
| Long | 79 | +30.226R | +0.383R |
| Short | 70 | +2.704R | +0.039R |

The long side carries **91.8%** of total R at **10x** the mean. V5's side test
only fails when a side is ≤ 0, so a 10x asymmetry passes. This is the same
bull-leg concentration the memo already flagged in §3, and it is now visible in
the base cell rather than only across samples. It is a reason to treat the
result as regime-dependent, not a reason to change the gate.

## 7. What to do next, in dependency order

The order below is the owner's, and it is correct: fix the measurement before
deciding anything from it.

1. **Preserve and commit the complete trial ledger.** Done — `docs/evidence/trials.jsonl`
   is un-ignored and tracked, and `docs/evidence/B1_GRID.md` with it. Every candidate
   ever examined stays recorded; the ledger is append-only and nothing is
   deleted to make a later result look cleaner.
2. **Correct the DSR inputs and add an independent reference test.** Done for
   the inputs (§6b). The reference test is the remaining half: an independent
   implementation of the Deflated Sharpe, checked against this one on a fixed
   input, so a formula error cannot hide behind a plausible-looking percentage.
3. **Regenerate every symbol's report against one consistent research history.**
   Partly done. The reports now read the same ledger, but the ETH and SOL lines
   were written before `sharpe_r` existed, so their DSRs are still computed from
   the old inputs. They must be re-run, not re-read.
4. **Freeze B1's rules and validation protocol before touching untouched data.**
   Not done. This is the step that makes any later result meaningful, and it
   must happen before the holdout is opened, not after.
5. **Decide continue-or-retire from the corrected evidence.** Not yet decidable.
   The current numbers do not support either verdict.

### 7a. On shrinking the grid

Do not shrink the grid to five cells to obtain a pass. The 27 cells were run and
their results are known, so a later five-cell registration is informed by them
and is not a smaller search. If a narrower hypothesis is wanted, it must be a
**new candidate on genuinely untouched data**, with the existing 27 cells still
counted against it. See §6e.

### 7b. On the trial count

"29 recorded trials" and "29 independent trials" are different numbers.
Neighbouring grid cells share most of their trades, so the effective independent
count is lower. The current implementation charges for the full recorded count,
which is the conservative direction, but the adjustment is undocumented and
should be stated as a method rather than left implicit.

### 7c. What is not in question

- **Do not add an LLM to the signal path.** FINSABER and Profit Mirage are both
  negative, and `Trading Agents or Market Crashers` shows the failure mode is a
  missing hard limit outside the model — which this repo already has.
- **If AI is to be added, add it where the evidence supports it:** as the
  research loop. The `Hard to Fool` pattern (declarative proposals, trusted code
  decides, one-shot holdout with a durable receipt) is the only design found
  that reports its own failures honestly. `preregistration.py` already has the
  shape; what it lacks is the one-shot holdout receipt.
- **B2 (H1 compression breakout) remains the only untested candidate.** It is
  marginal on cost by construction (0.3-0.6% stop), so it should be
  pre-registered with a small grid and a cost stress before it is run.

## 7d. Current status of B1

**Positive historical net expectancy; statistical validation unresolved; not
approved.** Demo-only restriction unchanged.

That sentence is the whole verdict. It is deliberately weaker than "passes V2"
and stronger than "no edge". The historical measurement is real: +0.221R mean
net over 149 trades on BTCUSDT H4, positive on both sides, cost 0.008R at the
median stop.

With the corrected DSR, V2 fails on all three symbols — BTC 94.6%, ETH 82.2%,
SOL 94.8%, against a 95% floor. That is a failure and it is reported as one. But
BTC misses by 0.4 points and SOL by 0.2, and the method's own inputs are still
proxies: per-trade R stands in for a Sharpe, and correlated grid cells are
counted as independent trials. A 0.4-point margin is not a decisive separation,
so the honest word is "unresolved" rather than "refuted".

What would settle it: a genuine walk-forward with chronological train/test
boundaries, and a holdout that has not been opened. Neither exists yet.

## 8. What this document does not claim

- It does not claim any method is profitable. No method tested here is.
- It does not claim SMC is invalid. It claims the SMC families tested here fail
  on **cost at short timeframes**, and that the same concepts at H4 are what B1
  already tests.
- It does not claim AI cannot help. It claims AI's demonstrated contribution is
  research discipline, not prediction, and cites the negative results.
- It does not claim the 90% retail-failure figure. That is a prop-firm
  marketing number; the peer-reviewed figure is <1% persistently profitable net
  of fees.
- It does not authorise live trading, and it does not adopt B1.
