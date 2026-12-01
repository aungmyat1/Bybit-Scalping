# Checker re-review R2: cards T-A1 and T-A2

Checker: temporary Checker (D12), not the Maker. Method: files read and code run. Scratch logs and scripts are in the session scratchpad, not in var/ or docs/. No git, no .env, no orders, no network.

**Verdict: FAIL on one criterion, R3 (labelling of the D14 items). R1, R2, R4 and R5 pass.** Every earlier failed point is fixed. The remaining defect is small and is a wording fix.

## R1 Hash: PASS
`spec.digest` / `load_pinned` (run with `.venv\Scripts\python -I`) give 296106a5aae87eb597c4ddc1a02fcb292f01d697d0110b1bc22733874de9f809. The `.sha256` file holds the same value. A copy of the spec with "55" changed to "56" is refused with `SPEC_REFUSED`, exit 4.

## R2 Spec fidelity: PASS
- `min_history_bars`: 202 is `max(55,200)+2` in `trend_following.scan` (line 143). 210 is `max(entry, ema)+10` in `backtest_trend.py` and is the scanner's `WARMUP_BARS`. Both statements are correct, and the invented 257 is gone.
- `ema_history`: the backtest passes `bars[:index+1]` from the first CSV row, and the scanner uses all bars from the first row. The statement is correct.
- `project_added_fields` covers the B1-L fill rule, the skipped flag, the shared signal set and the cap rule. All four are truthful and no other addition was found.
- `skipped_in_position` is pinned in the spec text. The rule matches the backtest (see R4 for the test).
- The strict B1-L touch text matches the scanner's `_fill_status` (`low < price < high`) and the `touch_only` logic.
- Minor, not a failure: the spec says an open trade is "marked at the last close". The scanner leaves it open, with no outcome, and the report counts it as open. The pre-registration section 3 also says open trades are listed with their mark-to-market R, and the report does not list them.
- Minor, not a failure: the scanner does not check that the bars file starts at 2020-07-12T04:00Z, which `rules.ema_history` requires.

## R3 Pre-registration: FAIL (labelling only)
- The stopping-rule departure from the audit amendment is stated openly in section 5 and is owner-reviewable. OK.
- Sampling figures match CHECK_TA1_B1_SPEC.md: sd 1.5375R; lower bound above 0 in about 6%, 11% and 18% of resamples at n=10, 20 and 40; false-retire about 3% at +0.221R, 8% at +0.15R and 26% at 0R; -0.10R retired 40% and continued 25%; median lower bound -0.128R. OK.
- D13 is correctly worded as owner-confirmed in the pre-registration section 2, the spec B1-L text and DECISIONS.md.
- D14 is labelled PROPOSED only in DECISIONS.md. The spec (`cap_rule`, `forward_start_rule`, `freeze_utc_note`) and the pre-registration (sections 5 and 11) call the freeze re-stamp and the 12-month cap extension "Project decision, owner may reverse before first forward signal". That is the same wording used for the owner-confirmed D13 rule, and neither document says "proposed" or names D14.
  - The freeze note does say PROVISIONAL.
  - The cap extension has no proposed label.
  - Mitigation: the whole pre-registration is headed PROPOSED, and section 11 requires owner approval.
  - The spec is the frozen artifact, and the reader cannot tell D13 (confirmed) from D14 (proposed) there.
  - Fix: label `cap_rule` and the freeze re-stamp "PROPOSED (D14), not yet owner-approved" in the pre-registration and in the spec. The spec is re-hashed at approval anyway.
- No place lets a threshold change after a forward result. Section 9 and the spec `no_tuning_clause` make any change a new spec. OK.

## R4 Scanner behaviour: PASS
- Full-history run on the real BTC bars, with a scratch spec whose freeze is before the first bar (a copy with a project-computed pin): 13999 heartbeats, 638 signals, 1276 outcomes.
  - `--report`: B1-C 149 trades, mean net R +0.221. 489 signals are skipped_in_position, and the report shows no flag/derived disagreement warning.
  - Trade-by-trade comparison with `scripts/backtest_trend.backtest()`: 149 of 149 identical, on entry time and R to 1e-12.
  - B1-L: 145 FILLED, 4 MISSED. All 4 are touch_only. Per signal with misses as 0R: +0.207. With touch-only misses as fills: +0.221.
- Idempotency: the second and third runs append 0 records and the file size is unchanged.
- Synthetic bars, long and mirrored short, checked against `backtest()`:
  - A trade is exited on bar 236. A signal on that same exit bar is logged with skipped_in_position=true.
  - The next bar's signal is taken and is not skipped. The backtest also takes it.
  - Further signals while a trade is open are skipped.
  - Strict touch, both sides: low < price < high gives FILLED; low == price (or high == price for the short) gives MISSED with touch_only=true; price not reached gives MISSED with touch_only=false.
- `--verify-anchor`: exit 0 for a valid anchor, 5 for a wrong hash, 5 for a seq beyond the log, 3 for a tampered chain (break at or before the anchor).
- Stale feed with the real spec and `--now 2026-12-02T05:00Z`: exit 2, `BLOCKED STALE_FEED` (newest bar 2026-12-01T04:00Z, expected 2026-12-02T00:00Z). A rerun does not log the block again.

## R5 Regression: PASS
- Tamper attacks all detected:
  - edit: break at seq 11
  - edit with recomputed own hash: break at seq 12
  - delete: break at seq 11
  - reorder: break at seq 11
  - forged insert: break at seq 12
  - A scan on a broken chain exits 3 and writes nothing (file size unchanged).
- `python -m pytest tests -q`: 1173 passed in 147s.
- `scripts/check_docs.py`: 0 broken links, 2 orphan documents (docs/05-operations/B1_SIGNAL_SCAN.md and docs/evidence/CHECK_TA2_SIGNAL_LOG.md; new files not yet linked from an index).
- Imports: the scanner and the log import only signal_log, b1_walkforward, bars, costs, spec and trend_following. bars.py contains an unused urllib fetcher, and none of these modules imports an order, execution or credential path.

## Required to reach PASS
1. Label the freeze re-stamp and the cap extension as PROPOSED (D14), not owner-approved, in the spec text and in B1_FORWARD_PREREGISTRATION.md. Then re-hash the spec and update the pin.
2. Optional: list open trades with mark-to-market R in `--report`, or soften the spec and pre-registration text. Link the two orphan docs from an index.
