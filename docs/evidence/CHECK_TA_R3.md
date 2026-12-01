# CHECK_TA_R3: third review of cards T-A1 / T-A2

Checker: temporary CHECKER (D12). Did not write the work. No git, no .env, no orders, no network.

**VERDICT: FAIL on criterion (3) only.** Checks 1, 2, 4 and 5 pass. The spec and pre-registration say open trades are "listed as open"; `--report` only counts them.

## 1. Pin: PASS
`.venv\Scripts\python -I` with `spec.load_pinned` and `spec.digest` on `specs/b1-btcusdt-h4-v1.json` gives d84db3b493d378985924d63b87a76ff0817ea4580f42d9e2796f65779b8d1dae. This equals `specs/b1-btcusdt-h4-v1.sha256` and the pin quoted at `docs/05-operations/CHECKER_PROMPT.md` line 47. `load_pinned` raised nothing.

## 2. D14 / D13 labelling: PASS
- Spec `cap_rule`, `forward_start_rule` and `freeze_utc_note` each read "PROPOSED (D14), not approved by the owner".
- Pre-registration section 5 (lines 42 and 47) and section 11 (line 108) carry the same label.
- D14 in `DECISIONS.md` is "PROPOSED by the Planner, not yet approved by the owner". The labels agree.
- The strict touch rule is worded owner-confirmed in the spec (B1-L variant, "OWNER-CONFIRMED") and in the pre-registration (line 22, and section 11 "owner-confirmed D13"). D13 in `DECISIONS.md` records "Owner chose Keep strict". The labels agree.

## 3. Open trade at data end: FAIL (wording overstates)
- **Counted, not marked to market: matches.** `summarise()` prints "N taken (X closed, Y open)". The B1-C mean uses only trades that have a B1-C OUTCOME. Open trades have no mark to market.
- **Listed as open: does not match.** Spec `rules.open_at_data_end` says "counted as open and listed as open". Pre-registration section 2 (line 32) says "counted and listed as open". `build_report` and `summarise` only print the open count. No open trade is listed (no seq, bar or side).
- This was optional item 2 in R2 and it is unchanged.
- **Fix, either one:** list open trades in `--report`, or reword the spec and pre-registration to "counted as open". The spec is hash-pinned, so rewording it needs a re-hash. The pre-registration says `freeze_utc` is re-stamped and the spec re-hashed at approval anyway, so the reword can be done then.

## 4. data_start_utc and BARS_START_MISMATCH: PASS
- The spec has `data_start_utc` = 2020-07-12T04:00:00Z, which is the first CSV row.
- A scratch copy of the CSV with its first data row removed starts at 2020-07-12T08:00:00Z. Running against it gave `BLOCKED BARS_START_MISMATCH`, exit 4, and one BLOCKED record written to the log.
- The real CSV passes that gate. At `--now 2026-12-01T08:01Z` it exits 0 with no log written, because no bar is after `freeze_utc` yet.

## 5. Regression: PASS
- **Equivalence.** I used a scratch spec and pin whose only change is `freeze_utc` set before the first bar. The scan matched `backtest()` (`scripts/backtest_trend.py`) trade by trade:
  - 149 reference trades and 149 taken trades, 149 closed, 0 open.
  - Entry bar and net R matched on all 149.
  - 638 signals logged, 489 skipped_in_position.
  - Mean net R is +0.2210 (+0.221).
- **Idempotency.** Three runs returned exit 0 each. The log size was 7,753,045 bytes after run 1 and stayed the same after runs 2 and 3, so the third run wrote nothing.
- **Stale feed.** The real spec with `--now 2026-12-02T05:00Z` gave `BLOCKED STALE_FEED`, exit 2. The newest bar is 2026-12-01T04:00Z and the scanner expected 2026-12-02T00:00Z.
- **Tests.** `python -m pytest tests -q` gave 1174 passed in 230s.
- **Docs.** `scripts/check_docs.py` gave exit 0, 0 broken links and 3 orphan documents: `docs/05-operations/B1_SIGNAL_SCAN.md`, `docs/evidence/CHECK_TA2_SIGNAL_LOG.md` and `docs/evidence/CHECK_TA_R2.md`. R2 listed the first two as orphans. `CHECK_TA_R2.md` is new. All three need an index link.

Scratch logs are under the session scratchpad. Only this file was created in the repo.
