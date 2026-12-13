# Check T-P1: backtest_trend.py fast rewrite

Checker: temporary CHECKER (D10/D12), did not write the work. Nothing was run as a script; functions were called from `python -I`. No git writes, no network.

**Verdict: PASS** (all of P1-P5; one non-blocking weakness noted under P5).

## P1 Reference untouched: PASS
`git diff HEAD -- scripts/backtest_trend.py` removed lines are only `def backtest(` (renamed `_backtest_reference(`) and the docstring first line. The whole body of the reference (scan call, stop-before-channel order, force close, trade dict) is byte-identical to HEAD. Differences, complete list:
1. Rename `backtest` -> `_backtest_reference`.
2. Docstring: added "SLOW REFERENCE, kept for tests only..." paragraph before the original summary line (the original summary is retained).
Signature continuation lines are unchanged (not re-indented), harmless.

## P2 Identity on full series: PASS
Both functions run by me in parallel background processes, every field of every trade compared with `==` (exact Decimal, datetime, int, str), same order, and same field order and types.

| series | params | bars | fast | ref | identical | fast s | ref s |
|---|---|---|---|---|---|---|---|
| BTCUSDT | default | 13999 | 149 | 149 | yes | 0.25 | 200.6 |
| ETHUSDT | default | 12524 | 139 | 139 | yes | 0.23 | 167.9 |
| SOLUSDT | default | 11240 | 127 | 127 | yes | 0.18 | 133.0 |
| BTCUSDT | entry 40 exit 10 ema 150 | 13999 | 235 | 235 | yes | 0.25 | 221.9 |
| BTCUSDT | entry 70 exit 30 ema 250 | 13999 | 120 | 120 | yes | 0.24 | 184.4 |
| BTCUSDT | require_filter=False | 13999 | 158 | 158 | yes | 0.26 | 187.8 |

Counts 149 / 139 / 127 match expectation. Speedup roughly 800x.

## P3 Edge cases: PASS
Synthetic bars (entry 5, exit 3, ema 5, so first scan index 15), plus default params, fast vs reference compared by full equality (results or exception type/message):
- Trade open at end: both give 1 trade, closed at last close (bars_held 5); Sell variant also agrees.
- Bar that both stops out and closes beyond exit channel: both give r about -1.004, bars_held 1 (stop wins).
- Plain exit-channel close: agree (bars_held 7).
- First scan index: breakout at index 14 (before first scan) gives 0 trades in both; at index 15 gives 1 trade in both. Breakout on the last bar: 0 trades in both (never an entry).
- Empty list (default and small params): both return [] with no exception.
- Lengths 1, 5, 15, 16, 17, 200, 209, 210, 211, 212 (default params, warm-up 210): all agree (0 trades, no exception).
- Fuzz: 1200 runs (300 random series of 0-120 bars x 4 parameter sets incl. require_filter=False), 0 mismatches, 2849 trades compared.

## P4 Dependency direction: PASS
- `src/bybit_ai_exec/b1_walkforward.py` imports only itertools, dataclasses, decimal, `strategy.trend_following`, `walkforward`; it mentions `backtest_trend` only in comments/docstrings. No import of `backtest_trend` anywhere in `src/`.
- `backtest()` imports `_donchian_series, _ema_series` lazily inside the function, so there is no import-time cycle; module imports cleanly under `python -I`.
- `scripts/b1_grid.py` and `tests/test_b1_signal_scan.py` import `backtest` from `backtest_trend` (now the fast one), unaffected.
- `git diff HEAD` of the file: only the two hunks (reference rename/docstring, new fast `backtest`). `main()`, `summarise`, `half_year_folds`, report and ledger path are unchanged.

## P5 Tests and repo state: PASS (weakness noted)
- `python -m pytest tests -q`: **1182 passed in 169.54 s**.
- `scripts/check_docs.py`: 0 broken link(s), 0 orphan document(s).
- Mutation test on scratch copies only (repo files not edited), running the test file against each mutated fast `backtest`:
  - M1 swap stop and exit-channel check order (stop no longer wins): CAUGHT (BTC slice test fails).
  - M3 force-close open trade at `bars[-2].close`: CAUGHT (ETH slice test fails).
  - M2 first scan index +11 instead of +10: NOT caught by the slice/override tests (no breakout lands exactly on index 210 in the tested data). Weakness, not a blocker; the full-series check in P3/P2 covers the first-index rule here, and the test `test_full_btc_series_has_149_trades` (not run in the mutation filter) may or may not catch it. Suggest a synthetic first-index test.
- `git status --short`: ` M docs/06-plans/ROADMAP.md`, ` M scripts/backtest_trend.py`, `?? tests/test_backtest_trend_fast.py`. The ROADMAP change is one added row (T-P1-backtest-speed, planned). No change to specs, ledger or evidence files (this check file is the only addition by the checker).

Scratch artifacts: `C:\Users\aungp\AppData\Local\Temp\claude\b544cc8555925dc4\b36c1f89-c523-48e5-af8c-0da4aa26e2f4\scratchpad\p2.py`, `p3.py`, `mut\`.
