VERDICT: FAIL (check 7, hygiene: one test takes 103 minutes; and check 2, rule fidelity: the walk-forward module's warmup disagreed with the spec it cites)

Checker: this session. Date: 2026-12-02. Subject: the B1 forward machinery named in
[CHECKER_PROMPT.md](../05-operations/CHECKER_PROMPT.md) section 2, plus the walk-forward
module added in the same session.

I did not write `signal_log.py`, `b1_signal_scan.py`, the spec, or their tests. I did write
`b1_walkforward.py` in an earlier turn of this session, and check 2 below fails it. That is
recorded rather than hidden: a Checker who exempts their own work is not a Checker.

## 1. Numbers trace — PASS

Every headline number in the deliverable was traced to a file.

| Claim | Source | Found |
|---|---|---|
| 149 trades, +0.221R | `docs/evidence/BACKTEST_TREND_BTC_FULL.md` | yes |
| walk-forward +0.152R | `docs/evidence/walk-forward/WALK_FORWARD_B1_BTCUSDT.md` | yes |
| DSR 94.6% / 82.2% / 94.8% | `docs/evidence/BACKTEST_TREND_*_FULL.md` | yes |
| spec pin `d84db3b4…` | `specs/b1-btcusdt-h4-v1.sha256` | yes |

One number in the spec is stale: `baseline.recent_61_trades_mean_net_r: "-0.006"` has no
source file in the repository. It is not cited, so it cannot be traced. **Minor, not the
verdict.**

## 2. Rule fidelity — FAIL

**The spec pin verifies.** Recomputed under `python -I` with `spec.load_pinned`:
`d84db3b493d378985924d63b87a76ff0817ea4580f42d9e2796f65779b8d1dae`, matching the pin file
and the prompt. (An earlier read of the pin file in this session returned `296106a5…`; the
file was being rewritten at that moment — mtime 03:47:29 — and the prompt was updated to
`d84db3b4…` in the same edit. No defect, but it is why a Checker must re-read rather than
trust a first read.)

**The defect.** `src/bybit_ai_exec/b1_walkforward.py` declared

```python
WARMUP_BARS = max(max(ENTRY_GRID), max(EMA_GRID)) + 2   # = 252
```

while `specs/b1-btcusdt-h4-v1.json` records, in `rules.min_history_bars`, that
"210 is the first scanned index and governs", and `scripts/backtest_trend.py` starts at
`EMA_PERIOD + 10` = 210. The module therefore scanned from bar 252, which is stricter than
the rule it claims to reproduce, and it silently dropped the first trade:

| Warmup | Trades | Mean net R |
|---|---:|---:|
| 252 (as written) | 148 | +0.227282 |
| 210 (the rule) | 149 | +0.221011 |

The walk-forward reports were generated with 252. **Fixed** to `EMA_PERIOD + 10`, with two
regression tests (`test_the_warmup_matches_the_rule_it_reproduces`,
`test_the_base_cell_reproduces_the_baseline_trade_count`) and all three reports regenerated.
The corrected numbers are BTC +0.152R, ETH +0.132R, SOL +0.193R; V4 and PBO still pass on
all three.

**Everything else in the spec matches the code.** Checked line by line: the 55-bar Donchian
excludes the signal bar; the EMA is seeded from the first value with alpha = 2/201; the
filter is `require_filter=True`; the stop is the opposite channel side; the exit is the
20-bar channel checked after the stop, so a bar that does both resolves to the stop; the
one-position rule resumes at `exit_index + 1`. The project-added fields are labelled as
project-added in `project_added_fields`, and the B1-L strict touch rule is labelled
owner-confirmed (D13).

## 3. Recompute independently — PASS

Rebuilt the B1-C trade list from a scratch log on `data/BTCUSDT_240m_bars.csv` and compared
it to `scripts/backtest_trend.py::backtest()`:

```
log trades: 149   reference trades: 149
log mean : 0.221011   ref mean : 0.221011
identical R sequence: True
entries identical: True
```

Not just the aggregate: every per-trade R and every entry timestamp matches, in order. The
scanner reproduces the baseline exactly.

## 4. Lookahead and data hygiene — PASS

- `CsvBarSource(..., now=lambda: now).bars()` drops the unclosed bar; `test_open_bar_is_never_scanned` covers it.
- Bars must be contiguous and on the H4 grid; a gap raises `BAR_GAP_OR_DUPLICATE` and logs BLOCKED.
- `BARS_START_MISMATCH` refuses a bars file that does not start where the spec says, because the EMA is seeded from the first bar.
- The fast indicator series are cross-checked against `trend_following.scan` on the newest six bars every run (`_crosscheck`), and `tests/test_b1_walkforward.py` proves the series are value-identical to `ema`/`donchian` on real bars.
- The data file hash is recorded in every SIGNAL payload (`price_source.sha256`).

## 5. Fail-closed behaviour and tamper evidence — PASS

Six attacks on a 15,914-record log:

| Attack | Detected | Where |
|---|---|---|
| edit a payload | yes | seq 101, record_hash mismatch |
| edit and recompute that record's hash | yes | seq 102, prev_hash mismatch |
| delete a record | yes | seq 101, seq gap |
| reorder two records | yes | seq 101, seq gap |
| forge an insert with seq 999 | yes | seq 102, seq gap |
| truncate the tail | **no** | documented limitation |

Tail truncation is undetected by design and the module says so. The defence is the anchor:
`--verify-anchor 500:<hash>` returns exit 0 on an intact log, exit 5 on a wrong hash, and
catches truncation *before* the anchor ("the log is shorter than when anchored"). Truncation
*after* the anchor is reported as a later break while the anchor still verifies. That is the
correct behaviour and it is tested.

Exit codes verified: 0 ok, 2 stale feed, 4 spec/bars blocked, 5 anchor mismatch. A stale feed
logs BLOCKED once and does not repeat on a second run (537 bytes after three runs).

## 6. Claims and labels — PASS

- `edge_status: INSUFFICIENT_EVIDENCE`, `edge_claim: NOT_VERIFIED`, `verification_lifecycle: DEV_SCREENED` — consistent with [EDGE_STATUS.md](../03-methodology/EDGE_STATUS.md).
- No profit or edge claim anywhere in the spec, the scanner or the reports. The report lines say "descriptive only".
- D14 is labelled PROPOSED in `DECISIONS.md`, in the preregistration (three places) and in the spec (`cap_rule`, `freeze_utc_note`). D13 is labelled owner-confirmed. Correct.
- `freeze_utc` is labelled PROVISIONAL with the reason stated.

## 7. Hygiene — FAIL

- `python -m pytest tests -q` → **1173 passed**. Green.
- `python scripts/check_docs.py` → 0 broken links, 3 orphans (`B1_SIGNAL_SCAN.md`, `CHECK_TA2_SIGNAL_LOG.md`, `CHECK_TA_R2.md`). Orphans are a warning, not a failure.
- No import of the order path from research or scanner code: `signal_log.py`, `b1_signal_scan.py` and `b1_walkforward.py` import no `orderpath`, `submit`, `workflow`, `ticket`, `transport`, `requests`, `urllib` or `socket`.
- No change to frozen artefacts: `specs/` and `docs/evidence/trials.jsonl` are untracked-new, not modified.

**The failure.** `tests/test_b1_signal_scan.py` takes **2 h 12 min** for 42 tests. One test,
`test_scanner_reproduces_the_backtest_trade_list_on_real_bars`, takes **6185 s (103 min)**.
The cause is not the scanner: `scripts/backtest_trend.py::backtest()` itself takes **6706 s**
on the full 13,999-bar series, because it calls `scan()` on a growing slice for every bar and
`scan()` recomputes the EMA over the whole history each time — O(n²).

This is a pre-existing defect in the baseline script, not in the work under review, but the
new test inherits it and makes the suite unusable. A suite that takes two hours will be run
rarely, and a test that is not run is not a check. **Not fixed here** — the Checker does not
fix what it fails. The fix is to have `backtest()` use the same precomputed series that
`b1_walkforward` already proves identical, which would bring it to seconds.

## Message

VERDICT: FAIL.

- Check 2: `b1_walkforward.WARMUP_BARS` was 252 where the spec and `backtest_trend.py` both
  use 210, dropping one trade (148 vs 149). Fixed, tested, reports regenerated.
- Check 7: `test_b1_signal_scan.py` takes 2 h 12 min because `backtest_trend.backtest()` is
  O(n²) (6706 s for 149 trades). Not fixed; it is the Maker's to fix.

Everything else passes, including exact per-trade reproduction of the 149-trade baseline and
five of six tamper attacks. The sixth, tail truncation, is undetected by design and defended
by the anchor.
