# B1 forward pre-registration (BTCUSDT H4)

Status: **PROPOSED, not in force.** Written 2026-12-02 by the temporary Maker (D12) for card T-A1, before any forward signal and before any forward result. It binds nothing until the owner approves it. The numeric thresholds in section 6 are the owner's to change **before approval is recorded**; after approval and the first forward signal they are frozen. Revised after Checker review ([CHECK_TA1_B1_SPEC.md](../evidence/CHECK_TA1_B1_SPEC.md), FAIL on fidelity labelling, history length, stopping-rule wording, sampling figures, freeze time and cap extension); the revision is not yet re-checked.
Demo only; live is not authorized. Risk management is owner-managed and is not part of this document. Nothing here is a profit claim or a forecast.

Spec: [b1-btcusdt-h4-v1.json](../../specs/b1-btcusdt-h4-v1.json), pinned by `specs/b1-btcusdt-h4-v1.sha256`.
Rules: [B1_TREND.md](../04-strategies/B1_TREND.md). Gates: [GATES.md](../03-methodology/GATES.md). Plan: [PROFIT_FIRST_PLAN.md](PROFIT_FIRST_PLAN.md), audit amendments in [PROFIT_PATH_PLAN.md](PROFIT_PATH_PLAN.md).

## 1. What this is, and is not

- Freezing the spec and writing these rules is **not a new backtest trial**. Nothing is appended to `docs/evidence/trials.jsonl`. Forward results are prospective evidence, not ledger trials.
- Backtest numbers below are the retrospective baseline (data, code and cost snapshot unchanged): BTCUSDT, 149 trades, +0.221R mean net R, 90% lower bound +0.031R ([BACKTEST_TREND_BTC_FULL.md](../evidence/BACKTEST_TREND_BTC_FULL.md)); walk-forward +0.152R, 6 of 10 folds positive; the last four test windows (2024-06 to 2026-06) are -0.006R over 61 trades ([WALK_FORWARD_B1_BTCUSDT.md](../evidence/walk-forward/WALK_FORWARD_B1_BTCUSDT.md)). V2 (deflated Sharpe 94.6% vs 95%) fails narrowly.
- Edge status in the spec: `INSUFFICIENT_EVIDENCE` / `DEV_SCREENED` (vocabulary in [EDGE_STATUS.md](../03-methodology/EDGE_STATUS.md)), edge claim NOT_VERIFIED. Nothing in this document can change that by itself; V7 and any move beyond Demo are separate owner decisions.

## 2. Two variants, two trials (D4)

| Name | Order semantics | Role |
|---|---|---|
| **B1-C** | Entry at the signal bar close, maker fees both sides, assumed filled, exactly as backtested | Reference. Paper comparison with the 149-trade / +0.221R baseline. Primary decision variant |
| **B1-L** | LIMIT at the signal bar close price, valid for the next closed H4 bar only; FILLED only if that bar trades strictly through the price (low < price < high, long and short); a bar that merely touches the price is MISSED. Maker entry; stop and exit rules unchanged | Execution variant. Separate trial. Never reported as "B1" |

**Project-added, not from the backtest.** The B1-L fill rule (including the strict touch rule) and the `SKIPPED_IN_POSITION` flag have no counterpart in `scripts/backtest_trend.py` or the B1 source. They are listed in the spec's `project_added_fields`, and the skip rule is pinned in the spec (`rules.skipped_in_position`). Project decision, owner-confirmed (the owner may still reverse it before the first forward signal): the strict touch rule (a touch is MISSED, with `hypothetical_net_r` recorded). Every B1-L OUTCOME carries `touch_only` (true when the bar touched the limit price exactly without trading through it); `--report` prints the touch-only miss count and the B1-L result if those were fills, as analysis only.

The two are evaluated and reported separately. Neither's results are blended into the other, and B1-L cannot be used to rescue B1-C or the reverse.

## 3. Primary endpoint

**Mean net R per closed trade**, per variant, using the backtest's R definition: signed move divided by stop distance, minus round-trip cost divided by stop-distance fraction, with the costs-v1 maker round trip of 0.080% for the B1-C reference.

- B1-C: sample is every closed paper trade (every eligible signal, entered at the close, one position at a time).
- B1-L: reported two ways, both pre-specified. (a) Mean net R per **filled** trade. (b) **Per-signal** net R, where each MISSED signal counts as 0R and one signal. The per-signal figure is the B1-L primary endpoint, because dropping missed fills would flatter it.
- Trades still open at a checkpoint are not counted as closed; they are counted and listed as open; the scanner and report do not mark them to market, and they are not in the closed-trade mean.

## 4. Statistics

- 90% bootstrap interval on the mean: 2000 resamples with replacement, `random.Random(7)`, as in `bootstrap_lower` in `scripts/backtest_trend.py` (5th percentile = `means[int(0.05 * (len - 1))]`; 95th percentile symmetric). Fewer than 2 trades: not computed.
- Same seed and draw count at every checkpoint. No other interval, test or seed is substituted after seeing data.
- What the sample can show (illustration, not a promise; figures are the Checker's independent estimates in [CHECK_TA1_B1_SPEC.md](../evidence/CHECK_TA1_B1_SPEC.md) section A4): the baseline per-trade standard deviation is 1.5375R (149 trades, range -1.01R to +10.57R). At n = 20 the standard error of the mean is therefore about 0.34R. Resampling the baseline trades, the share of resamples whose 90% lower bound exceeds 0 is about 6% at n = 10, about 11% at n = 20 and about 18% at n = 40, even though the population mean is +0.221R. So a lower bound above 0 at 20 trades is rare even if the baseline were true, and a lower bound below 0 is **not** evidence of no edge.

## 5. Horizon and checkpoints

- Forward start: first H4 bar whose open is after `freeze_utc` in the spec. Scan every closed H4 bar (six per day, UTC opens 00, 04, 08, 12, 16, 20). The `freeze_utc` now in the spec (2026-12-01T20:40:03Z) is the time the file was hashed; it predates this document and any approval, so it is **provisional**. PROPOSED (D14), not approved by the owner: owner approval of the thresholds in this document re-stamps `freeze_utc` to the approval time and re-hashes the spec. Signals on bars that opened at or before the final `freeze_utc` are not forward evidence.
- Checkpoints on **closed B1-C paper trades**: n = 10, n = 20, and (one extension only) n = 40.
- Calendar cap: **24 months** from forward start. At about 23 BTC trades a year, n = 20 is roughly 10 months and n = 40 roughly 21 months; both are estimates. If the cap arrives first, the rules in section 6 apply to whatever n exists, with the n-below-20 rule below.
- n = 10 is **descriptive only**: report the statistics, take no decision and no stopping action.
- **Deliberate departure from the audit amendment.** The audit amendment in PROFIT_PATH_PLAN.md says interim checkpoints are descriptive only, with no stopping rule. This document does not follow that wording at n = 20: n = 20 is the pre-registered primary decision point (the audit's own horizon), not an interim look, and the early RETIRE rule there is a one-sided stop (it can only stop toward retire; no result at n = 20 can confirm an edge). Reasoning: a clearly bad forward result (mean <= -0.25R) is worth stopping on, and the rule cannot be used to declare success. This departure is owner-reviewable; approving this document approves it.
- Fewer than 20 closed trades at the 24-month cap: outcome INCONCLUSIVE. PROPOSED (D14), not approved by the owner: the owner may extend ONCE, by up to 12 months, and the extension must be recorded in [DECISIONS.md](../01-charter/DECISIONS.md) BEFORE the owner reads any outcome; no other extension. No retirement on fewer than 20 trades.

## 6. Decision rules (PROPOSED thresholds)

All thresholds are on B1-C mean net R at the checkpoint and its 90% interval. They are proposals; the owner may change any number before approval is recorded. They are asymmetric on purpose: with this noise, the data can rule out a clearly bad strategy far more reliably than it can confirm a good one.

| Checkpoint | Condition | Decision |
|---|---|---|
| n = 10 | any | Descriptive report only |
| n = 20 | mean <= **-0.25R** | **RETIRE** B1-C (and B1-L, which shares the signals) |
| n = 20 | **-0.25R** < mean < **+0.10R** | **EXTEND** to n = 40 or the cap, once |
| n = 20 | mean >= **+0.10R** | **CONTINUE** to n = 40 or the cap; no status change |
| n = 40, or cap with n >= 20 | mean >= **+0.10R** and 90% lower bound >= **-0.15R** | **OWNER REVIEW**: forward result is consistent with the baseline; V7 and anything beyond Demo remain separate owner decisions |
| n = 40, or cap with n >= 20 | otherwise | **RETIRE** |

Reasoning for the numbers, using the baseline's 1.54R standard deviation:

- Retire at <= -0.25R: if the true mean were the baseline +0.221R, an n = 20 mean at or below -0.25R is about 1.4 standard errors below it. The Checker's resampling (baseline trades re-centred to a true mean, 20,000 draws) gives: a true +0.221R is retired about 3% of the time, a true +0.15R about 8%; a true 0R is retired about 26% of the time; a true -0.10R is retired about 40% of the time and **continued about 25% of the time** (mean >= +0.10R). So the rule often fails to retire a strategy that is merely flat or mildly negative. That is accepted: a middle result goes to extension, where n = 40 applies a tighter test.
- Continue at >= +0.10R: about half the baseline, which allows for the walk-forward (+0.152R) and the recent flat stretch (-0.006R over 61 trades) without demanding the full +0.221R. A forward result like the recent -0.006R lands in the extension band and then fails the n = 40 test, which is the intended behaviour.
- Lower bound >= -0.15R at n = 40: resampling the baseline at n = 40 gives a median lower bound of about -0.13R (Checker: -0.128R), so this requires a result at least as good as a typical baseline draw. It is deliberately not "lower bound above 0", which would be reached rarely even if the baseline were true.
- No threshold is derived from the forward data; none changes after the first forward signal.

What the rule **can** show: a clearly negative forward result (retire), and a result broadly consistent with the baseline. What it **cannot** show: that B1 has an edge. A pass is not verification, not V7, and not authority to leave Demo. A regime change (the long side dominated the baseline: +30.2R long vs +2.7R short) is not separable from noise at this n.

### B1-L

B1-L is judged against the same thresholds applied to its per-signal mean at the same signal count, and additionally reports fill rate and the hypothetical outcome of every MISSED signal. B1-L is never promoted ahead of B1-C. Project-added skip rule (pinned in the spec as `rules.skipped_in_position`): every signal is logged; a signal is flagged `skipped_in_position` when an earlier B1-C paper trade has not exited on a bar strictly before the signal bar (a signal on the exit bar itself is skipped, as in `backtest_trend.py`). A skipped signal is not a trade in either variant; B1-L uses the same non-skipped signal set as B1-C. The scanner writes the flag in the SIGNAL record and `--report` re-derives it from the log.

## 7. Signal handling and logging

- **Every eligible signal is logged**, whether or not a trade is taken, including skipped, expired, MISSED and blocked-by-data cases. Nothing is dropped or deleted. Corrections are new rows.
- B1-L MISSED signals count as missed signals in the per-signal endpoint and are reported with their hypothetical B1-C outcome.
- Signal performance (every logged signal) is reported separately from owner-executed performance (tickets the owner confirmed on Demo). The AI never places or confirms.
- The **append-only, hash-chained signal log** (D5; card T-A2) is the sole source of forward evidence. A result not reproducible from the log is not evidence. The journal's `trades` table, which is updated in place, is not a source for these statistics.
- If bar data are missing or unverifiable the bar is BLOCKED and logged. A BLOCKED bar that would have been a signal is counted and reported; if it cannot be reconstructed afterwards from the verified data it stays flagged as unknown, not assumed.

## 8. Fill and cost measurement

- Measured Demo fills are stratified by variant, side, **entry vs exit**, and order type (maker/taker). For each stratum record: count, fee rate, spread at submission, slippage versus the reference price, funding paid or received during the hold, and cancelled/unfilled counts. Units: percent of notional, and R.
- Demo costs are Demo estimates, not live costs. They are reported as such.
- **The baseline stays separate.** The +0.221R / 149-trade baseline (original data, code, cost snapshot) is never overwritten. Results under revised costs (measured fees, funding) or revised execution (B1-L) are separate rows with the cause named.
- The checkpoint decisions in section 6 use the B1-C reference cost (costs-v1, 0.080%). Measured-cost versions are reported alongside, and do not replace the decision statistic unless the owner approves a rule change as a new pre-registration.

## 9. No mid-test changes

Any change to the spec rules, variant definitions, symbol, cost version, thresholds, seed, draw count or checkpoint definitions is a **new spec and a new trial**, and restarts the forward clock for that spec. The old spec's record stays as it was. ETHUSDT and SOLUSDT are separate future specs, each evaluated on its own data. Data already seen (backtest, walk-forward, grid) cannot be forward evidence.

## 10. What each outcome would mean

| Outcome | What it would mean | What it would not mean |
|---|---|---|
| RETIRE at n = 20 (mean <= -0.25R) | Forward result is clearly worse than the baseline; stop spending on B1-C | That no edge ever existed; 20 trades is a small sample |
| EXTEND (middle band) | Result is compatible with both the baseline and zero; more data needed | Weak support; it is a deferral |
| CONTINUE (mean >= +0.10R at n = 20) | Not contradicted by forward data so far | Edge confirmed; lower bound will usually still be below 0 |
| OWNER REVIEW at n = 40 / cap | Forward mean and interval are broadly consistent with the baseline | V7 pass, verification, or any authority to trade live |
| RETIRE at n = 40 / cap | Forward data do not support the baseline level | Proof of absence of edge |
| INCONCLUSIVE (cap, n < 20) | Too few signals; no inference possible | Anything about edge |
| B1-L per-signal R well below B1-C | LIMIT-at-close execution loses value through misses | That B1-C is achievable live; B1-C assumes fills |

## 11. Owner approval

Required before the first forward signal (and before `freeze_utc` is re-stamped): the owner approves, or changes, the thresholds in section 6, the horizon in section 5 and the primary endpoint in section 3. Until that approval is recorded in [DECISIONS.md](../01-charter/DECISIONS.md) this document is **PROPOSED, not in force**, and forward signals logged before approval do not count as forward evidence under this registration. The re-stamp of `freeze_utc` on approval and the one-time cap extension (section 5) are PROPOSED (D14), not approved by the owner (D14); the strict B1-L touch rule is the owner-confirmed D13. Approving it does not approve live trading, any order, or any strategy.
