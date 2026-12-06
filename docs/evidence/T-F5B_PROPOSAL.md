# T-F5b proposal: the ledger rows the accounting fix would add

**This batch appended nothing.** `docs/evidence/trials.jsonl` is byte-identical
to HEAD at the start and the end of this batch (SHA-256 `ae301c39…b8c2`,
121 rows) and its git blob hash equals `HEAD:docs/evidence/trials.jsonl`.
Appending these exact rows needs the owner's approval (D41 Card B).

**Historical caveat, stated rather than glossed.** During an earlier Card B
rework a Maker smoke run of `scripts/backtest_trend.py` used its default
`--ledger`, which is the tracked file, and appended 2 rows (121 → 123). The
file was then restored by hash-verified truncation back to 121 rows. The exact
command text, the timestamps and the pre-restoration bytes were not captured, so
**the historical no-append claim is not independently verifiable**. What *is*
verifiable is the current end state: the bytes match HEAD, and matching endpoint
hashes do not prove the file was never touched in between. The durable fix is
the `refuse_under_test` guard plus the `--no-ledger`/scratch-path requirement,
which now make the same accident fail closed.

## What the rows are, and what they are not

`scripts/propose_f5b.py` re-derives the walk-forward's 27-cell train-window
search from the stored BTC bars and writes one row per (fold, cell).

They are **selector train-window evaluations**. They are not out-of-sample
results, they must never be pooled with test-window trades, and they do not
change any B1 verdict on their own.

## Reproducing and reviewing the exact proposal

```
.venv\Scripts\python.exe -B scripts/propose_f5b.py --out docs/evidence/T-F5B_PROPOSED_ROWS.jsonl
```

Byte-identical output was verified between two runs, and the shipped file was
re-checked against a fresh regeneration by a separately reported stored-data verification, `tests/test_accounting.py::test_the_shipped_proposal_regenerates_identically` (marked `stored_data`; the B-2/B-3/B-4 evidence tests are synthetic and do not depend on it).
Line endings are written as `\n` explicitly so a Linux checkout regenerates the
same bytes.

| Artifact | SHA-256 |
|---|---|
| `docs/evidence/T-F5B_PROPOSED_ROWS.jsonl` | `d5d056eaece66b7f6609ff5ae887acf9edc161e4ca0467e8133c39374829dfe5` |
| Rows | 270 |
| Bytes | see the file; the hash above identifies it exactly |

`docs/evidence/trials.jsonl` at the same moment:
`ae301c399c50633b88083c95e47d4fde32adf058d2c1aef8ff6f5e57a9b8c2`.

## Counts and coverage — including what is omitted

| Measure | Value |
|---|---|
| Symbol in scope | BTCUSDT only (D41 defers every other) |
| Anchored folds | 10 |
| Cells per fold | 27 (3 entry × 3 exit × 3 EMA) |
| Rows proposed | 270 |
| Existing ledger rows | 121 |
| Rows after an append | 391 |

**What is covered.** Every (fold, cell) pair the selector evaluated on BTC. The
count is `10 × 27 = 270`, and `tests/test_b3_identity.py::test_evaluation_count_is_cells_times_folds`
asserts the hook fires exactly once per pair, with no duplicate and no fold
missing.

**What is omitted, and why it is stated rather than implied:**

1. **The 10 chosen-cell test-window evaluations.** These are the walk-forward's
   actual out-of-sample record. They are already represented by the existing
   baseline row for BTC, so adding them again would double-count the same trial.
   They are not in the proposal for that reason, not because they were forgotten.
2. **ETH and SOL selections.** 9 × 27 and 8 × 27 evaluations respectively. D41
   item 5 defers every symbol but BTC, so proposing them would imply an approval
   that does not exist.
3. **Searches run before the hook existed.** The grid (27 cells) is in the ledger
   already. Anything else a past session evaluated through a script that printed
   no row cannot be reconstructed, and this proposal does not pretend to recover
   it.

**Identity claim, stated narrowly.** Each row carries `dataset_id`,
`data_sha256` (the CSV content hash), the frozen `spec_sha256`, the cost-model
version, the cell parameters and the fold label. Two rows differ if any of those
differ. That is what makes a row identifiable. It is **not** a claim that the
row replays a historical ledger entry: `rule` is `trend_following` and the
params include a `fold` the older rows do not carry, so these are new
identities, not aliases of old ones.

## N and the full DSR effect, kept separate

Correction 8 asks for these as two statements, because N is only one of the two
inputs a Deflated Sharpe reads. The other is the **dispersion of the Sharpes**
across the trials.

| Quantity | Before | After |
|---|---|---|
| Trial count N | **29** | **299** |
| Rows contributing a Sharpe | 27 | 297 |
| Sharpe dispersion (variance of Sharpes) | 0.00060008 | 0.00230045 |

Both inputs move in the direction that lowers the DSR:

- A larger N raises the expected maximum Sharpe under the null.
- A larger dispersion of Sharpes also raises it.

Illustrative magnitude, using the BTC baseline per-trade Sharpe (`0.1071`), 149
trades and representative skew/kurtosis (`-0.35`, `3.2`): the Deflated Sharpe
falls from about **75%** to about **35%**. **Those two figures are illustrative
of direction and scale only** — the skew and kurtosis used are representative
values, not this report's measured moments, so they are not a B1 verdict. The
point that survives without them is the direction: the corrected history makes
the deflation substantially harsher.

B1's recorded V2 verdict is a FAIL at 94.6% over 29 trials. With N at 299 the
same observed Sharpe deflates much further below the 95% floor. **Nothing here
rehabilitates B1**, and nothing here may be quoted as if the corrected inputs had
been applied to a result.

## Per-row schema

The ledger's exact schema, built by `LedgerSink.row()` so it cannot drift:
`cost_model_version`, `data_sha256`, `dataset_id`, `expectancy_r`, `note`,
`params`, `rule`, `setups`, `sharpe_r`, `spec_sha256`.

`sharpe_r` is computed from the cell's own train-window trade series. It is null
only for a cell that did not trade in that window, which cannot support a
Sharpe; `sharpes()` skips such a row.

## A repository policy question this raises

`docs/evidence/T-F5B_PROPOSED_ROWS.jsonl` is **gitignored** (`.gitignore` line
35, `*.jsonl`, with only `trials.jsonl` excepted). The file exists, is
reproducible and its hash is recorded above, but it cannot be committed as it
stands. Committing it needs one more `.gitignore` exception — the same policy
decision that tracks `trials.jsonl`. It is not made here.

## What the owner is asked to decide

1. **Approve** the 270 rows. The exact append command is below. **It has not
   been executed by the Maker**, and the Maker must not execute it:

   ```bash
   cd "D:\\Bybit Scalping" && .venv/Scripts/python.exe -c "
   import pathlib
   ledger = pathlib.Path('docs/evidence/trials.jsonl')
   rows = pathlib.Path('docs/evidence/T-F5B_PROPOSED_ROWS.jsonl').read_text(encoding='utf-8')
   assert rows.strip(), 'proposal is empty'
   with ledger.open('a', encoding='utf-8') as fh:
       fh.write(rows if rows.endswith(chr(10)) else rows + chr(10))
   print('appended', len([l for l in rows.splitlines() if l.strip()]), 'rows')
   "
   ```

   Before running it, verify the proposal hash is
   `d5d056eaece66b7f6609ff5ae887acf9edc161e4ca0467e8133c39374829dfe5`
   and that `git hash-object docs/evidence/trials.jsonl` equals
   `908dafd0903a67cbe23b031ffa062ebca166792a` (121 rows). The append is
   append-only: it rewrites no existing line. Afterwards the owner records the
   new N in a committed note.

2. **Reject**, in which case the walk-forward selection history stays
   under-counted and every quoted DSR must say so.
3. **Defer**, in which case the same statement must still be made.

Recommendation: **approve**, because the alternative is to publish a DSR over a
known-incomplete search. Approving does not make B1 pass; it makes the number
honest, and the honest number is likely to be worse.

## Limitations stated plainly

- BTC only. ETH and SOL remain uncounted.
- Selector train-window rows only; test-window results are the separate baseline
  row.
- The illustrative DSR figures use representative moments, not measured ones.
- No claim is made that all historical search is now accounted for. Only the
  entry points present in this tree are classified, and only the BTC selector
  search is re-derivable.
