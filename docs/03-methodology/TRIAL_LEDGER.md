# Trial ledger

Source of truth: `src/bybit_ai_exec/ledger.py`, `docs/evidence/trials.jsonl`, `scripts/b1_grid.py`, `scripts/backtest_trend.py`, `scripts/scalping_feasibility.py`

The ledger records every parameter cell any research script has evaluated, so the Deflated Sharpe uses the real number of trials searched and not the size of one script's loop. It is a JSON Lines file, one canonical JSON object per line, written only by appending. It is deliberately not a database; it can be diffed and hashed (`Ledger.sha256()` hashes the whole file so a result can cite the exact trial set). Append-only is by convention: no code rewrites a line, but nothing prevents editing the file by hand.

## Record fields

Every field below is what `Trial` (in `src/bybit_ai_exec/ledger.py`) requires or
accepts. The `data_sha256` field was added by T-E1; rows written before it still
load, which creates the two identity families described in "Identity" below.

| Field | Type | Meaning |
|---|---|---|
| dataset_id | string | required; identifies the data the cell ran on (for example `BTCUSDT_240m_bars`, `btcusdt-2025-10-20-2026-11-30-h1`) |
| spec_sha256 | string | required; hash of the spec or registration the cell belongs to. Not validated as hex: the trend-following records hold the label `b1-trend-following-v1`, and the hourly box sweep records hold the pre-registration hash |
| cost_model_version | string | required; for example `costs-v1`. Part of the **content identity**, together with `data_sha256`, `rule`, `params` and `spec_sha256` (so `spec_sha256` is in the content identity too) |
| rule | string | required; strategy name (`trend_following`, `hourly_box_sweep`) |
| params | list of `[key, value]` string pairs | the cell, sorted by key; values stringified |
| setups | integer | number of trades or setups in the cell; must be non-negative |
| expectancy_r | decimal string | mean net R per trade; must be finite |
| sharpe_r | decimal string or null | per-trade Sharpe, mean R divided by the sample stdev of R. Optional only so older lines still load; a line without it (null) is skipped by `sharpes()` and cannot enter a deflation |
| data_sha256 | 64-char lowercase hex string or null | content hash of the bars the cell ran on (T-E1). `None` for every pre-T-E1 row. Rejected, not lowercased, if not canonical |
| note | string | free text, for example `b1_grid` or `M15 BTCUSDT_15m_bars.csv` |

Keys are written sorted, with no whitespace. There is no timestamp, run id or per-trade data in a record.

Example, first line of `docs/evidence/trials.jsonl`:

```json
{"cost_model_version":"costs-v1","dataset_id":"btcusdt-2025-10-20-2026-11-30-m15","expectancy_r":"-1.390632568073648156357040564","note":"M15 BTCUSDT_15m_bars.csv","params":[["box_bars","1"],["target","1"]],"rule":"hourly_box_sweep","setups":4509,"spec_sha256":"efbdea4bc8ede6178e0f78b1206bfe4a0708d06b7d4eb0f3b071feed2125705e"}
```

The first six lines are the M15 cells of the hourly box sweep (`box_bars` 1 and 2, `target` 1, 1.5, 2) and carry no `sharpe_r`, because they were written before that field existed. The last line is a trend-following cell and has `sharpe_r`.

## Identity and counting

There are **two identity formulas**, and `Trial.key()` picks between them:

| Identity | Used when | Inputs |
|---|---|---|
| `legacy_key()` | `data_sha256 is None` (every pre-T-E1 row) | `dataset_id`, `rule`, `params`, `spec_sha256` |
| `content_key()` | `data_sha256` is present (every T-E1 row) | `cost_model_version`, `data_sha256`, `rule`, `params`, `spec_sha256` |

`Trial.key()` is therefore "the legacy key for an old row, the content key for a
new one". `setup`/`expectancy_r`/`sharpe_r`/`note` are in neither key. The content
key deliberately drops `dataset_id`: a file stem is not evidence of what the bytes
were, and a renamed copy of identical data must not become a new trial.

`identity_of()` is the authority for counting. It does not simply return
`Trial.key()`; it also applies **provenance reconciliation**:

- A content row can be shown to replay a legacy row only by an explicit record in
  `docs/evidence/trial_provenance.jsonl` that names the `legacy_key`, the
  `data_sha256` and the `cost_model_version` that row was produced under.
- Resolution requires **both** to match. Different data or different costs is a
  different trial.
- The `dataset_id` of the trial is never used as evidence; the legacy key is
  rebuilt from the record's own `dataset_id` and compared.
- A legacy key with **no** provenance record is **unproven**. It retains its own
  separate identity, and its relationship to any later content row is **unknown**;
  nothing establishes or asserts that relationship. Unproven keys are listed by
  `unproven_legacy_keys()` so the count increase is visible.
- A *pending* content trial, not yet appended, resolves the same way, because
  candidates come from the records. This is what makes a caller-side skip work on
  the **first** replay rather than the second.
- No provenance record means **no inferred alias**. There is no fallback to the
  file stem, to the dataset name or to a matching value.

Two counts follow, and they are different numbers:

| Measure | What it is |
|---|---|
| physical rows | lines in the file, including replays |
| distinct reconciled identities | what `trial_count()` returns — one per identity produced by `identity_of()` |

These two counts diverge whenever a replay has been appended. Historical figures
for the current file appear in the existing evidence reports and in
[CHECK_C-1.md](../evidence/CHECK_C-1.md); this document does not refresh them and
does not add a new probe-derived total.

### Reader deduplication

All three statistical readers deduplicate through `identity_of()`, so a replay can
never be counted twice:

| Method | Returns | Deduplication |
|---|---|---|
| `entries()` | every line, in file order (raises `LedgerError` with the line number on invalid JSON) | none — this is the raw row view |
| `trial_count(dataset_id=None, rule=None)` | number of distinct reconciled identities after the optional filters | `{identity_of(t) for t in entries}` |
| `expectancies(...)` | expectancy of each distinct reconciled identity | `setdefault(identity_of(t), expectancy_r)` — first occurrence wins |
| `sharpes(...)` | `sharpe_r` of each distinct reconciled identity **that has an observed finite Sharpe** | `setdefault(identity_of(t), sharpe_r)`; rows with `sharpe_r is None` are skipped, never imputed as zero |
| `sha256()` | SHA-256 of the file bytes, or None if the file does not exist | — |

A missing Sharpe is **missing**. `sharpes()` returns a shorter tuple than the
reconciled identity count, and no caller may treat the gap as a zero-Sharpe trial.
Sharpe completeness is a property of an **identity** with an observed finite value,
not of a numeric value happening to differ from a neighbour's. `dispersion()` and
the DSR path both return None below two observations.

### `append()` versus caller-side replay suppression

This is the one place where the ledger's guarantee is weaker than it looks:

- `Ledger.append()` **always writes**. It validates the `Trial` and appends one
  JSON line. It does not check whether the identity already exists.
- Suppression is **caller-side**. A caller does `identities()` (or `identity_of()`
  on a pending trial) and appends only when the identity is new.

So "append-only" means no line is ever rewritten; it does **not** mean a duplicate
line is impossible. A script that calls `append()` twice writes two rows with one
identity. `trial_count()`, `expectancies()` and `sharpes()` are unaffected because
they deduplicate; the row count grows.

### Grid replay behaviour, as implemented

`scripts/b1_grid.py:main()` builds the ledger, takes `recorded = ledger.identities()`
once, then for each of the 27 cells computes a `Trial` carrying
`data_sha256=data_sha` of the CSV and appends only when
`ledger.identity_of(trial) not in recorded`, adding the identity to `recorded` on
the same pass. A replay run therefore adds **zero rows**, and each new identity
adds exactly one.

Consequence: the grid's own `--no-cache` flag affects simulation caching, not
ledger writes. And because the printed search-history line reads
`ledger.trial_count(rule="trend_following")`, a five-cell view still deflates
against the full 27-cell history.

### Distinct identities are not independent samples

The count is a count of **identities**, not of independent statistical trials:

- Neighbouring parameter cells on the same data are highly correlated, so the
  effective number is lower than the distinct count.
- `backtest_trend.py` filters by `rule` only, so ETHUSDT and SOLUSDT cells enter
  the BTCUSDT deflation count.
- `spec_sha256` is a label, not a frozen-spec hash, for trend following, so a rule
  edit does not create a new identity.
- Unproven legacy identities have no recorded relationship to later content rows,
  so part of the history is counted under an identity whose content is not proven.

No updated totals are asserted here. Any figure quoted from a report is quoted
from that report; this document does not refresh it and does not report a
probe-derived current total.

## How the count feeds the Deflated Sharpe

In `backtest_trend.py` the trial is appended first (unless `--no-ledger`), then:

1. `trials = ledger.trial_count(rule="trend_following")` (N)
2. `sr_variance = trial_sharpe_variance(ledger.sharpes(rule="trend_following"))`, the sample variance of the per-trade Sharpes of the distinct trials that have one; None below two
3. `deflated_sharpe_ratio(observed_sr, trials, sr_variance, T, skew, kurtosis)`; if N < 2 or the variance is None the DSR is None and gate V2 is undetermined

Details of the formula and V2 are in [GATES.md](GATES.md). `ledger.dispersion()` (variance of expectancies) is an older proxy and is not what `backtest_trend.py` uses.

## How scripts record trials

| Script | What it records | Notes |
|---|---|---|
| `scripts/b1_grid.py` | all 27 cells of entry {40, 55, 70} x exit {10, 20, 30} x EMA {150, 200, 250} on one dataset, `note` `b1_grid`, `spec_sha256` `b1-trend-following-v1` | appends only when `identity_of(cell)` is new, so a replay adds **zero** rows; skips a cell that produces no trades |
| `scripts/backtest_trend.py` | the single cell it runs (entry 55, exit 20, EMA 200 by default) | appends on every run unless `--no-ledger`; `dataset_id` is the CSV file stem; no identity suppression |
| `scripts/scalping_feasibility.py` | every cell of the six-cell pre-registered grid, per timeframe (`dataset_id` is the registration dataset plus `-m15`, `-h1` or `-h4`) | `spec_sha256` is the committed registration hash; recording is skipped with `--no-ledger`. The same cell on three timeframes counts as three trials |

Default ledger path for all three is `docs/evidence/trials.jsonl`.

The current row count, reconciled identity count and per-dataset breakdown are
**not restated here**. They were removed from this document by the narrow rework
because the mission prohibited refreshing totals, and a probe-derived count is a
refresh. For a recorded historical figure, cite an existing evidence report —
notably [CHECK_C-1.md](../evidence/CHECK_C-1.md), which records the counts it
reviewed against a specific baseline. No new count is claimed by this document.

## Limits

- Summaries only. The ledger stores one mean R, one Sharpe and one setup count per cell. It does not store per-trade or per-block returns.
- **Scope of this document.** The ledger records evaluated parameter cells. It
  does **not** record a child-slot reservation, a campaign, an abandoned attempt or
  an authorization. Those are proposed as a separate registry in
  [TREND_FAMILY_COMPARISON.md](../04-strategies/TREND_FAMILY_COMPARISON.md) §5a and
  do not exist in code. Statistical trial accounting and operational reservation
  accounting are different books.
- **Identity is not independence.** A distinct identity is not an independent
  statistical sample. Correlated neighbours, cross-symbol pooling under a
  rule-only filter, and a non-hash `spec_sha256` label all mean the effective
  search is smaller than the distinct count. Separately, unproven legacy
  identities retain separate identities; their relationship to later content rows
  is unknown. Any deflation therefore carries both directions of error; the
  document does not claim the count is conservative.
- PBO (probability of backtest overfitting, CSCV) needs a matrix of aligned per-block returns for all trials, with the same time blocks in every column. That matrix is not stored, so PBO cannot be computed from this ledger. Adding it would need a new record field or a companion file. See [RESEARCH_WORKFLOW.md](RESEARCH_WORKFLOW.md) and the plan in [PROFIT_PATH_PLAN.md](../06-plans/PROFIT_PATH_PLAN.md) (which names the path `docs/evidence/trials.jsonl`; the file is at `docs/evidence/trials.jsonl`).
- Completeness depends on discipline. A cell run without the ledger, or with `--no-ledger`, is an uncounted trial and makes the DSR too generous. The reports say so.
- The count is not independent trials. Distinct keys are counted as independent, but neighbouring parameter cells on the same data are highly correlated, so N overstates the effective number; conversely, the filter is by rule (not by dataset) in `backtest_trend.py`, so ETHUSDT and SOLUSDT cells inflate N for the BTCUSDT result. See "Distinct identities are not independent samples" above.
- `spec_sha256` is a label for trend following, not a hash of a frozen spec, so edits to the rule do not change the key.
- Records are unauthenticated lines in a text file; integrity relies on version control and on `Ledger.sha256()` being cited in results.
- `ledger.dispersion()` is an older proxy and is **not** what `backtest_trend.py` uses; it takes the variance of expectancies, which is not the DSR's `sr_variance`. The DSR path uses `report.trial_sharpe_variance(ledger.sharpes(rule=...))`.

Last verified against code: 2026-12-03 (ledger identity, provenance reconciliation,
reader deduplication, `append()` versus caller-side suppression, and
`scripts/b1_grid.py:main()` replay behaviour).
