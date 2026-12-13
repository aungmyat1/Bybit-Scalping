# Check of card T-A1: B1 frozen spec and forward pre-registration

Checker: temporary Checker (D12), did not write the work. Date: 2026-12-02. Offline, no git, no .env, no orders, no network.
Subject: `specs/b1-btcusdt-h4-v1.json`, `specs/b1-btcusdt-h4-v1.sha256`, `docs/06-plans/B1_FORWARD_PREREGISTRATION.md`.

## Verdict: FAIL on A2 (two named items) and A3 (one amendment partly satisfied); A1, A4, A5, A6 PASS with advisory notes

All failures are documentation fixes. The pin, the core rule transcription and the arithmetic are sound. Because the spec is hash-pinned, fixing A2 means a new spec file (v2 or a re-pin before any forward signal), which the Maker should do before owner approval.

## A1 Hash: PASS

- `.venv\Scripts\python -I` with `spec.load_pinned('specs/b1-btcusdt-h4-v1.json')` returned sha256 `7ca1542fd17382dc0b2edcea4866e9506f45b8a94f56c8eae23588620a15016e`, equal to the `.sha256` file; no exception raised.
- `spec.check_viability_floor(spec, '0.0008')` returns True.

## A2 Rule fidelity: FAIL (2 items)

Confirmed against `scripts/backtest_trend.py` and `trend_following.py`:

- Donchian 55 entry over the prior 55 bars, signal bar excluded (`donchian` slices `[-lookback-1:-1]`): correct.
- Long needs close > upper and close > EMA(200); short mirrors. Filter on: correct. EMA seeded with first value, alpha = 2/201: correct.
- Stop is the opposite 55-bar boundary, fixed at entry. Long stop touch is `low <= stop` and short is `high >= stop`, exit at the stop price: correct.
- Stop is checked before the 20-bar channel, so a bar that does both resolves to the stop: correct. Exit channel is `donchian(bars[:i+1], 20)`, excluding the evaluation bar, with close < low (long) or close > high (short), exit at the bar close: correct.
- Entry at the signal bar close, one position at a time, next signal eligible from exit bar + 1, open position at data end marked at the last close: correct.
- R definition and maker-both-sides 0.080% (costs-v1; `round_trip_cost` returned 0.0008 when I ran it): correct. Cost is charged flat regardless of exit type (stop exits are not modelled as taker). That is faithful to the backtest.
- Baseline reproduced: 149 trades, mean +0.2210R, long +30.23R, short +2.70R, bootstrap lower bound +0.0311R. These match the spec and the doc.
- B1-C and B1-L are separate variants. The doc's section 2 names them "separate trial" and says B1-L is "never reported as B1". The audit amendment (D4) is satisfied on separation. Spec variant names differ from the audit's suggested `b1-h4-close-entry` and `b1-h4-limit-entry`. This is cosmetic.

Failures and defects:

1. FAIL, missing label. Neither the spec nor the doc says in plain words that B1-L's fill rule (valid next bar only, fill if low <= price or high >= price, otherwise MISSED) and the `SKIPPED_IN_POSITION` rule are project-added, with no counterpart in `backtest_trend.py` or the B1 source. `SKIPPED_IN_POSITION` appears only in the doc (section 6, B1-L). It is absent from the spec's B1-L definition, so the pinned artifact does not carry it. A pinned spec and the doc should agree.
2. FAIL, invented figure. `rules.min_history_bars: 257` is not in the code. `scan` needs `max(55, 200) + 2 = 202` bars, and the backtest starts at index 210. 257 equals 55 + 200 + 2, which is not a rule anywhere. Either cite where 257 comes from or use the code's number. Related and unspecified: `ema()` seeds from whatever history is passed, so a forward scanner that passes a different history length than the backtest (all bars since 2020) gets a slightly different EMA. The spec should fix how much history the forward scan passes. This is advisory.

Minor: the backtest loop stops at `len(bars) - 1`, so a signal on the very last bar is never taken. This is irrelevant forward.

## A3 Pre-registration quality: FAIL (one amendment partly satisfied)

| Audit amendment (PROFIT_PATH_PLAN.md) | Status | Evidence |
|---|---|---|
| Freeze order semantics, close-entry baseline vs LIMIT variant, report missed-fill rate | Satisfied, except for the A2 labelling gap | Section 2; B1-L reports fill rate and MISSED outcomes (section 6) |
| Primary endpoint: mean net R per closed trade | Satisfied | Section 3; B1-L per-signal with MISSED as 0R is a sound choice |
| Horizon, calendar and trade count | Satisfied | 10 / 20 / 40 trades, 24-month cap |
| 90% bootstrap, fixed seed | Satisfied | Seed 7, 2000 draws, 5th percentile index `int(0.05 * (len - 1))`, identical to `bootstrap_lower` (GATES.md was not separately compared) |
| Decision thresholds with numbers | Satisfied | Section 6 |
| Unfilled and expired signal handling | Satisfied | MISSED counted at 0R, with hypothetical B1-C outcome |
| Interim checkpoints descriptive only, no stopping rule | Partly | n = 10 is descriptive, but n = 20 carries RETIRE; see conflict below |
| Log every eligible signal; signal vs owner-executed reported separately | Satisfied | Section 7 |
| Cost protocol stratified (order type, entry/exit, spread, slippage, fee, funding, cancels, units, Demo-estimate label) | Satisfied | Section 8 |
| Keep original baseline; revised costs/execution as separate rows with named cause | Satisfied | Section 8 |
| Pooled trial labelled retrospective; only forward data is unseen | Satisfied | Sections 1 and 9 |
| Scan every closed H4 bar | Satisfied | Spec `scan_cadence` and doc section 5 |
| Timeline honesty (about 10 months for 20 trades) | Satisfied | Section 5 (about 10 months at n = 20, about 21 at n = 40) |
| Append-only hash-chained log as the sole source | Satisfied | Section 7; the journal is excluded |
| No mid-test changes | Satisfied | Section 9 and spec `no_tuning_clause` |
| Owner approval; PROPOSED status | Satisfied | Header and section 11 |

The Maker's claimed conflict (no stopping rule vs decisions at 10 and 20 trades) is real and only partly resolved. The doc's resolution is that n = 10 is descriptive and n = 20 is the first decision point. The amendment's literal text is "interim checkpoints are descriptive only, with no stopping rule". An n = 20 RETIRE is an early stopping rule relative to n = 40. It is defensible, because the same audit names 20 trades as the horizon and the doc pre-registers the rule with numbers. I judge it acceptable only if the doc says so explicitly, and it does not. The doc never mentions the conflict. Required fix: add a sentence saying n = 20 is the pre-registered primary decision point, not an interim look, that the early-retire rule is a deliberate one-sided stop (only toward retire), and that the owner approves that departure from the amendment's wording. As written, an owner reading the amendment table would find a contradiction.

## A4 Statistics: PASS (advisory)

My own runs, `-I`, fixed seeds, the project's `backtest()` on `data/BTCUSDT_240m_bars.csv`:

- Baseline: 149 trades, mean +0.2210R, sd 1.5375R (reported 1.54R: confirmed), range -1.014R to +10.572R (confirmed). Bootstrap lower bound (seed 7, 2000) +0.0311R (confirmed).
- Share of n-trade resamples of the 149 trades whose 90% bootstrap lower bound exceeds 0 (outer 1500 resamples, inner 400 draws, seed 12345):
  - n = 10: 6.1% (doc: about 6%, agrees).
  - n = 20: **10.9%** (doc: about 15%; my estimate is lower. The qualitative claim "rare" stands, and the doc's number is slightly generous).
  - n = 40: 17.7% (doc: about 20%).
  - Median lower bound at n = 40: -0.128R (doc: about -0.13R, agrees).
- Decision rule at n = 20, drawing from the 149 trades re-centred to a given true mean (20,000 draws):

| True mean | RETIRE (<= -0.25) | EXTEND | CONTINUE (>= +0.10) |
|---|---|---|---|
| +0.221R | 3.2% | 40.3% | 56.5% |
| +0.15R | 7.8% | 43.8% | 48.5% |
| 0R | 26.3% | 40.8% | 32.9% |
| -0.10R | 40.1% | 34.7% | 25.2% |

- A true +0.15R edge is retired at n = 20 about 8% of the time. A true -0.10R edge is **continued** at n = 20 about 25% of the time, and is retired about 40% of the time.
- Reaching owner review at n = 40 (mean >= +0.10 and lower bound >= -0.15), fresh sample of 40: 56% if true +0.221R, 35% if +0.15R, 10% if 0R, 4% if -0.10R. These ignore overlap with the first 20 trades and are approximate.

Consistency: the thresholds are internally consistent (the bands are contiguous, the cap rule covers n >= 20, and fewer than 20 at the cap is INCONCLUSIVE). The design is lopsided toward retiring clearly bad results (low false-retire rate) and gives weak power to confirm a real +0.15R edge (about a 35% chance of reaching review even if that edge is true). The doc says so. The doc's "roughly 8% false-retire chance at the baseline" is 3.2% in my resampling, which is conservative. Its "about 23% at true 0" is 26% for me. These are differences of estimation method, not errors in the conclusion.

## A5 Claims: PASS with ambiguities to fix

- No profit, edge or forecast claim appears. The spec carries `INSUFFICIENT_EVIDENCE` / `NOT_VERIFIED` / `DEV_SCREENED`, which matches the B1 row in `docs/03-methodology/EDGE_STATUS.md` (V0, V1, V3, V4, PBO pass; V2 narrowly fails; V5-V7 not run). Section 10 states what outcomes do not mean.
- Ambiguity 1, `freeze_utc` vs approval. `freeze_utc` is `2026-12-01T20:40:03Z`, which is before the document was written (2026-12-02) and before any approval. The spec's `forward_start_rule` says the first H4 bar opening after `freeze_utc` can generate a forward signal. Doc section 11 says signals logged before approval do not count. These two disagree about which bars count, and "24 months from forward start" depends on the answer. The forward start should be the first H4 open after the owner's recorded approval time. Fix before approval.
- Ambiguity 2, post-result owner discretion. Threshold changes are barred after the first forward signal (header, section 9, `no_tuning_clause`). Two places still leave the owner free after seeing results: (a) "the owner may extend by a new written approval" at the cap with n < 20 (an extension of the horizon, undefined in length); (b) "OWNER REVIEW" at n = 40 has no stated criteria beyond the numbers. Neither alters a threshold, but (a) lets the horizon move after seeing data. Suggest capping that extension (for example, one extension to a fixed trade count, stated now).
- Minor: the header says the numbers are the owner's to change before the first forward signal, which contradicts "approval recorded" being the gate. It should read "before approval is recorded".

## A6 Hygiene: see result below

- `python -m pytest tests -q` and `scripts/check_docs.py`: pytest: 1160 passed in 170 s. check_docs: 0 broken links, 3 orphan documents (`docs/05-operations/B1_SIGNAL_SCAN.md`, `docs/06-plans/B1_FORWARD_PREREGISTRATION.md`, and this file); the pre-registration needs an index entry. PASS on both stated criteria.

## Required before owner approval

1. Add the project-added label for the B1-L fill rule and for `SKIPPED_IN_POSITION`, in the spec and the doc (new pin).
2. Fix or justify `min_history_bars` 257 (code needs 202) and state the history length the forward scan passes to `ema()`.
3. State the n = 20 early-retire as a deliberate, owner-approved departure from "no stopping rule at interim checkpoints".
4. Reconcile `freeze_utc` with the approval rule; fix the "about 15%" figure to about 11%.
5. Bound the cap extension.
