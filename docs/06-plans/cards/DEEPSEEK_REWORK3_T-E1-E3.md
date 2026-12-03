# DeepSeek prompt: rework 3 for T-E1/T-E3 (C-1 criterion 9)

Written for DeepSeek as Maker. Paste as-is. Evidence: `docs/evidence/CHECK_C-1.md`
(rounds 1 and 2).

Read `AGENTS.md` first. Demo only; no orders, no `.env`, no MT5. Do not commit.

**Problem.** `scripts/b1_grid.py:123` calls `W._simulate(records=True)`, whose scan origin
is `WARMUP_BARS = 210` (`b1_walkforward.py:375`). HEAD's grid used
`backtest_trend.backtest`, whose origin is `max(entry_lookback, ema_period) + 10`
(`backtest_trend.py:161`). Trades differ from HEAD in 48 of 81 cells (BTC 12, ETH 18,
SOL 18). Example: BTC 40/10/150 has 235 trades at HEAD with first entry 2020-08-10, and
234 now with first entry 2020-08-17.

**Required.**
- Grid output equals HEAD trade for trade in all 81 cells: entry time, exit time,
  direction and R, matched by time, not by list position.
- Keep the run cache. Either call `backtest_trend.backtest` behind the cache, or pass
  HEAD's scan origin explicitly to the grid path only.
- Do not change walk-forward behaviour, `WARMUP_BARS`, frozen rules, `specs/`, gates or
  existing `trials.jsonl` rows. Keep the AM-1 search accounting that already passed.
- Add `tests/test_grid_parity.py`: per-cell trade parity against HEAD's engine for all
  three symbols, cold and warm cache, plus one test that fails if the grid scan origin
  changes.

**Report.** Files changed, the full `.venv\Scripts\python -m pytest tests -q` summary
and `python scripts/check_docs.py` output, as they are. Then Codex runs C-1 round 3 on
criterion 9 only.
