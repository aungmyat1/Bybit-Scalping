VERDICT: PASS WITH NOTE (C1-C5 pass; one coverage gap noted under C3)

# Checker report: T-P2-first-index-test

Checker: temporary stand-in (D10/D12), did not write the work. Read-only git use. Date 2026-12-02.
Subject: uncommitted diff to `tests/test_backtest_trend_fast.py` (+61/-1; the only removed line is the `stop_distribution` import, extended to import `Bar`).

## C1 Code unchanged: PASS
`git diff --name-only -- scripts src` prints nothing. Only the test file among code files is modified (the other modified files are docs from other sessions, not touched).

## C2 Test isolation and derivation: PASS
- `_history(k)`: flat 100 bars (low 90, then low 99 for the last 20 bars), one breakout bar at k (close 110 > channel high 101 and far above the EMA ~100, so the trend filter holds), then bars at 98 that cannot break any channel. Only one trade is possible, and only if index k is examined. Changing the first index changes the outcome (shown by C3).
- Expected values are derived by hand from the rule: first index = max(entry_lookback, ema_period)+10 written as literals 210/160/260; stop distance 110-90=20, exit at 98 on the 20-bar Donchian exit (99), r = (98-110)/20 - RT/(20/110). Not copied from implementation output.
- Fast and `_backtest_reference` are compared for full-record equality in every case.

## C3 Independent mutations: PASS, with gap
Applied to both `backtest` and `_backtest_reference` (line 79 and 161 of a scratch copy of `scripts/backtest_trend.py`). Scratch runs could not find `data/*.csv`, so the 5 original data tests fail in every scratch run including control; only the 9 new tests count here.

| Mutation (index =) | New tests failing (of 9) |
|---|---|
| control `max(lb,ema)+10` | 0 |
| `max(lb,ema)+9` (-1) | 3 (offset -1, all settings) |
| `max(lb,ema)+11` (+1) | 3 (offset 0, all settings) |
| `max(lb,ema)+21` (+11) | 6 (offsets 0 and +1) |
| `entry_lookback+10` | 3 (offset -1) |
| `ema_period+10` | **0 (survives)** |

Gap: every case has ema_period >= entry_lookback, so dropping `max()` in favour of `ema_period` alone is not caught. A case with entry_lookback > ema_period (e.g. 120/50 -> 130) would close it. Not blocking for the card as worded (claimed settings are tested correctly), but the test does not prove the `max`.

## C4 Original tests intact: PASS
Diff contains only additions after the original tests plus the import change; the 5 originals (BTC/ETH/SOL 2000-candle slice equality, overrides/no-filter, 149 trades +0.221R) are byte-unchanged and pass in the real tree.

## C5 Test runs: PASS
- `.venv\Scripts\python -m pytest tests/test_backtest_trend_fast.py -q`: 14 passed.
- `.venv\Scripts\python -m pytest tests -q`: 1191 passed.

## Round 2 (after the 120/50 -> 130 case was added)
VERDICT: PASS (the gap is closed)
- Code files: `git diff --name-only -- scripts src` is still empty.
- Fresh scratch copies, first-index tests only (12 = 4 settings x 3 offsets): control 0 failed; -1: 4 failed; +1: 4 failed; +11: 8 failed; `entry_lookback+10`: 3 failed; `ema_period+10`: 1 failed (it was 0 in round 1).
- `.venv\Scripts\python -m pytest tests/test_backtest_trend_fast.py -q`: 17 passed. `pytest tests -q`: 1194 passed.
