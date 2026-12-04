# Rework 3 Maker handoff: grid parity (C-1 criterion 9)

Maker handoff for the existing Rework 3 repair, prepared under the C-1 rework
scope (D26/D27, D31 C-1) as directed by
[AUDIT_M-EDGE-SOP-OPT-01.md](./AUDIT_M-EDGE-SOP-OPT-01.md) "Next mission: C-1
round 3". This is **Maker evidence**, not a Checker verdict. It does not
constitute C-1 acceptance, and it authorizes no further work.

**Prepared:** 2026-12-03. **Scope:** this file only. No new evaluation was run
for this handoff, no source file was changed, and no commit was made.

**Headline finding:** the harnesses that the previous version of this note cited
as passing have **no recorded execution anywhere in the repository**. Every
parity result below is therefore marked `NOT VERIFIED` until an independent
Checker reproduces it. The previous wording "Results: recorded in the Maker
handoff for this follow-up" pointed at a handoff that does not exist.

## Repair revision and changed files

**Revision: `9276d2dcb190c686d7c6877485348691f737a054`** ("Add evidence and
mutation checks for Rework 3 grid parity", 2026-12-03 21:05:53 +0630).

| File | Role |
|---|---|
| `src/bybit_ai_exec/b1_walkforward.py` | `reference_scan_origin()`; `_simulate(scan_origin=, final_bar_entry=)`; both added to the cache key |
| `scripts/b1_grid.py` | `simulate_cell()` passes the reference origin and `final_bar_entry=False` |
| `tests/test_grid_parity.py` | new; trade-by-trade parity and fault-injection tests |
| `scripts/rework3_grid_evidence.py` | new; summary-level parity harness for `b1_grid.main()` |
| `scripts/rework3_mutation_check.py` | new; mutation harness |

Combined diffstat for those five paths: **738 insertions, 17 deletions**
(`git show --stat 9276d2d`). Ancestry: `8ef8957` (C-1 pinned grid reference) →
`9276d2d` → current HEAD `d227757`.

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

## Three checks, reported separately

Per-trade parity, actual-grid summary parity and the mutation checks are separate
checks with separate evidence status.

### Per-trade parity — `NOT VERIFIED`

Intended check: `tests/test_grid_parity.py` compares individual trades against
`backtest_trend.backtest` — entry time, exit time, direction, R, `stop_frac`,
`bars_held` — matched by **entry timestamp**, not list position, for all three
symbols, cold and warm.

| Test (source) | What it covers |
|---|---|
| `test_the_grid_matches_the_reference_engine_cold[symbol]` | cold-cache per-symbol parity |
| `test_the_grid_matches_the_reference_engine_warm[symbol]` | warm-cache per-symbol parity |
| `test_the_grid_scan_origin_is_the_reference_origin` | origin equals `max(entry_lookback, ema_period) + 10` |
| `test_the_grid_never_enters_on_the_final_bar` | no final-bar entry |
| `test_a_final_bar_signal_is_not_an_entry_for_the_grid` | final-bar signal is not an entry |
| `test_the_grid_diverges_from_the_reference_engine_without_the_origin` | fault injection: origin removed → divergence detected |
| `test_the_grid_diverges_from_the_reference_engine_with_a_final_bar_entry` | fault injection: final-bar entry → divergence detected |
| `test_a_cell_cached_at_one_origin_is_not_served_to_another` | cache-key separation by origin |
| `test_a_cell_cached_with_a_final_bar_entry_is_not_served_to_the_grid` | cache-key separation by final-bar flag |

**Execution: `NOT VERIFIED`.** No recorded pytest run of this file exists in the
repository. The only recorded attempts predate the repair and reported
`ERROR: file or directory not found: tests/test_grid_parity.py`, exit 1
([CHECK_C-1.md](./CHECK_C-1.md) round 2). That shows the file was **absent**
then; it is not evidence that the tests pass now.

### Actual-grid summary parity — `NOT VERIFIED`

Intended check: `scripts/rework3_grid_evidence.py` calls the real
`b1_grid.main()` entry point for BTC, ETH and SOL, parses the per-cell trade count
and rounded mean R it prints, and compares them with `backtest_trend.backtest` +
`summarise`. Its documented contract (`rework3_grid_evidence.py:1-24`): **exit 0
means every assertion held, 1 means at least one did not**; the success line is
`OK: 81 cells match the reference summary, cold and warm; cache behaved as
declared`.

Intended assertions, read from the harness source:

- both `b1_grid.main()` calls return 0 per symbol;
- each run reports exactly 27 cells;
- cold cache 0 hits / 27 misses; warm cache 27 hits / 0 misses;
- every cell's summary equals the reference engine's;
- walk-forward pooled result unchanged;
- protected-file hashes printed after the run.

**Execution: `NOT VERIFIED`.** No recorded stdout, exit code or log exists for
this harness. The list above is the harness's *intended* behaviour, not an
observed result.

### Mutation checks — `NOT VERIFIED`

Intended check: `scripts/rework3_mutation_check.py` plants the scan-origin fault
and, separately, the final-bar fault, requires the parity tests to fail for each,
then requires the restored copy to pass. `main()` returns `1 if failures else 0`
(line 102), so exit 0 would mean each planted fault was detected.

**Execution: `NOT VERIFIED`.** No recorded output or exit code exists.

## What was searched, and what was found

| Search | Result |
|---|---|
| Markdown references to the two harnesses and `test_grid_parity` | only this note, the evidence index, and the C-1 record reporting the test file **absent** |
| `docs/evidence/` for a Rework 3 Maker handoff | none. `M-TFC-DOC-1_MAKER.md` is a different mission |
| `CHECK_C-1.md` for a round 3 | absent; the file ends at "Round 2 - C-1 criterion 9 re-check" |
| `CHECK_TE1_TE4.md` | round-1-era Checker record. Its `cold 0/27, warm 27/0` figures are historical and predate this repair; they do not verify it |
| `docs/STATUS.md` | no mention of rework, parity or C-1 |
| Commit `9276d2d` body | describes the work; contains no execution output or exit code |

The repair exists as source and tests at `9276d2d`, but **no Maker execution
record for it was ever committed**. The audit's "NOT VERIFIED" description of
this parity is accurate.

## Verified facts, independent of the harnesses

| Fact | How verified |
|---|---|
| Repair commit is `9276d2d` | `git show --stat 9276d2d` |
| Five files, 738 insertions, 17 deletions | same |
| `8ef8957` is an ancestor | `git log` |
| The nine tests in §"Per-trade parity" exist | source read of `tests/test_grid_parity.py` |
| Harnesses declare exit 0 = all assertions held | source read (`:24`, `:102`) |
| Data files unchanged since the repair commit | `git diff --quiet HEAD -- data` exit 0; last data commit `1db7868` is an ancestor |
| Tree at handoff start | `git status --short`: `PROFESSIONAL_SOP_MAPPING.md` modified before this handoff; no other change |

The data-currency line matters only in that a Checker rerun would read the same
bytes the repair was built against. It does not substitute for the missing run.

## How a Checker reproduces this (no Maker claim)

```
.venv\Scripts\python.exe scripts\rework3_grid_evidence.py
.venv\Scripts\python.exe scripts\rework3_mutation_check.py
.venv\Scripts\python.exe -m pytest tests/test_grid_parity.py -q
.venv\Scripts\python.exe scripts\check_docs.py
```

Per the harness docstrings, all report, cache and ledger writes go to a temporary
scratch directory, and `docs/evidence/trials.jsonl` is read for its hash and
copied, never written.

## Limitations

- Every parity result in this note is `NOT VERIFIED`. No harness was executed to
  produce this handoff.
- A summary match does not imply a trade match. The two checks answer different
  questions and both are required.
- These are engineering checks. They say nothing about whether the rule has an
  edge.
- No MetaEditor, compilation or MT5 Tester run: not authorized.
- C-1's latest recorded independent verdict remains **FAIL** on criterion 9.
  Rework 3 may address it; nothing here shows that it does.
- C-2 and C-3 remain **BLOCKED**. No protected population is established. OD-5
  remains deferred. None of these is affected by this handoff.

## Status of this handoff

`PARTIAL` — the repair revision and changed files are identified, the intended
checks are separated, and the absence of execution records is documented. The
parity evidence itself is unavailable, so no result is claimed.

Maker work for the Checker, not a PASS.
