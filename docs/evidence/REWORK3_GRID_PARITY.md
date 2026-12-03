# Rework 3 evidence: grid parity (C-1 criterion 9)

Maker evidence for the narrow follow-up to Rework 3. This note records what was
run, what it checked, and what it did **not** check. It is not a Checker verdict
and does not constitute C-1 acceptance.

## What the defect was

`scripts/b1_grid.py` called `b1_walkforward._simulate` with its default scan
origin, `WARMUP_BARS = EMA_PERIOD + 10 = 210`. HEAD's grid called
`backtest_trend.backtest`, whose origin is `max(entry_lookback, ema_period) + 10`
(`backtest_trend.py:161`). The two agree for every EMA 200 cell — all nine of
them — and differ for the EMA 150 and 250 cells, so 48 of 81 cells produced
different trades (Checker C-1 round 2). The grid also entered on the final bar,
which the reference engine's `while index < len(bars) - 1` loop never does.

## What changed

| File | Change |
|---|---|
| `src/bybit_ai_exec/b1_walkforward.py` | `reference_scan_origin()`; `_simulate(scan_origin=..., final_bar_entry=...)`; both in the cache key |
| `scripts/b1_grid.py` | `simulate_cell()` passes the reference origin and `final_bar_entry=False` |
| `tests/test_grid_parity.py` | Trade-by-trade parity tests, cold and warm, plus mutation proofs |
| `scripts/rework3_grid_evidence.py` | Summary-level parity harness (this note's generator) |
| `scripts/rework3_mutation_check.py` | Mutation harness proving the tests catch each fault |

Walk-forward, PBO and the EdgeLab report keep the default origin and the
final-bar entry, so their behaviour is unchanged.

## Two different checks, deliberately

- **Trade-by-trade** — `tests/test_grid_parity.py` compares individual trades
  against `backtest_trend.backtest`: entry time, exit time, direction, R,
  `stop_frac`, `bars_held`, matched by entry time rather than list position.
- **Summary-level** — `scripts/rework3_grid_evidence.py` runs the real
  `b1_grid.main()` entry point and compares the per-cell **trade count and
  rounded mean R** it prints against `backtest_trend.summarise`. It also asserts
  the exit codes, the 27-cell shape, and the declared cache behaviour.

A summary match does not imply a trade match; the two checks are complementary.

## How to reproduce

```
.venv\Scripts\python.exe scripts\rework3_grid_evidence.py
.venv\Scripts\python.exe scripts\rework3_mutation_check.py
.venv\Scripts\python.exe -m pytest tests/test_grid_parity.py -q
.venv\Scripts\python.exe scripts\check_docs.py
```

All report, cache and ledger writes go to a temporary scratch directory. The
repository's `docs/evidence/trials.jsonl` is read for its hash and copied, never
written.

## Results

Recorded in the Maker handoff for this follow-up. The grid harness asserts, per
symbol: both `b1_grid.main()` calls return 0; each run reports exactly 27 cells;
cold cache is 0 hits / 27 misses; warm cache is 27 hits / 0 misses; and every
cell's summary equals the reference engine's. The mutation harness asserts that
the origin fault and the final-bar fault are each detected separately and that
the restored copy passes.

## Limitations

- No MetaEditor, compilation or Tester run: not authorized for this card.
- The harnesses are engineering checks, not edge evidence. They say nothing
  about whether the rule has an edge.
- This note is Maker evidence. An independent Checker must reproduce it before
  C-1 criterion 9 can be called closed.
