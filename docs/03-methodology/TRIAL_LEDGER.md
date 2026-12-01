# Trial ledger

Source of truth: `src/bybit_ai_exec/ledger.py`, `docs/evidence/trials.jsonl`, `scripts/b1_grid.py`, `scripts/backtest_trend.py`, `scripts/scalping_feasibility.py`

The ledger records every parameter cell any research script has evaluated, so the Deflated Sharpe uses the real number of trials searched and not the size of one script's loop. It is a JSON Lines file, one canonical JSON object per line, written only by appending. It is deliberately not a database; it can be diffed and hashed (`Ledger.sha256()` hashes the whole file so a result can cite the exact trial set). Append-only is by convention: no code rewrites a line, but nothing prevents editing the file by hand.

## Record fields

| Field | Type | Meaning |
|---|---|---|
| dataset_id | string | required; identifies the data the cell ran on (for example `BTCUSDT_240m_bars`, `btcusdt-2025-10-20-2026-11-30-h1`) |
| spec_sha256 | string | required; hash of the spec or registration the cell belongs to. Not validated as hex: the trend-following records hold the label `b1-trend-following-v1`, and the hourly box sweep records hold the pre-registration hash |
| cost_model_version | string | required; for example `costs-v1` |
| rule | string | required; strategy name (`trend_following`, `hourly_box_sweep`) |
| params | list of `[key, value]` string pairs | the cell, sorted by key; values stringified |
| setups | integer | number of trades or setups in the cell; must be non-negative |
| expectancy_r | decimal string | mean net R per trade; must be finite |
| sharpe_r | decimal string or null | per-trade Sharpe, mean R divided by the sample stdev of R. Optional only so older lines still load; a line without it (null) is skipped by `sharpes()` and cannot enter a deflation |
| note | string | free text, for example `b1_grid` or `M15 BTCUSDT_15m_bars.csv` |

Keys are written sorted, with no whitespace. There is no timestamp, run id or per-trade data in a record.

Example, first line of `docs/evidence/trials.jsonl`:

```json
{"cost_model_version":"costs-v1","dataset_id":"btcusdt-2025-10-20-2026-11-30-m15","expectancy_r":"-1.390632568073648156357040564","note":"M15 BTCUSDT_15m_bars.csv","params":[["box_bars","1"],["target","1"]],"rule":"hourly_box_sweep","setups":4509,"spec_sha256":"efbdea4bc8ede6178e0f78b1206bfe4a0708d06b7d4eb0f3b071feed2125705e"}
```

The first six lines are the M15 cells of the hourly box sweep (`box_bars` 1 and 2, `target` 1, 1.5, 2) and carry no `sharpe_r`, because they were written before that field existed. The last line is a trend-following cell and has `sharpe_r`.

## Identity and counting

`Trial.key()` is the SHA-256 of `{dataset_id, rule, params, spec_sha256}`. `cost_model_version`, `setups`, `expectancy_r`, `sharpe_r` and `note` are not part of the key.

| Method | Returns |
|---|---|
| `entries()` | every line, in file order (raises `LedgerError` with the line number on invalid JSON) |
| `trial_count(dataset_id=None, rule=None)` | number of distinct keys after the optional filters |
| `expectancies(...)` | expectancy of each distinct trial; first occurrence of a key wins |
| `sharpes(...)` | `sharpe_r` of each distinct trial that has one; first occurrence wins |
| `sha256()` | SHA-256 of the file bytes, or None if the file does not exist |

Re-running the same cell appends another line but does not raise the trial count. Because the first occurrence wins and `sharpe_r` is not part of the key, re-running a cell after a code change leaves the original numbers in effect for counting, expectancy and Sharpe dispersion.

## How the count feeds the Deflated Sharpe

In `backtest_trend.py` the trial is appended first (unless `--no-ledger`), then:

1. `trials = ledger.trial_count(rule="trend_following")` (N)
2. `sr_variance = trial_sharpe_variance(ledger.sharpes(rule="trend_following"))`, the sample variance of the per-trade Sharpes of the distinct trials that have one; None below two
3. `deflated_sharpe_ratio(observed_sr, trials, sr_variance, T, skew, kurtosis)`; if N < 2 or the variance is None the DSR is None and gate V2 is undetermined

Details of the formula and V2 are in [GATES.md](GATES.md). `ledger.dispersion()` (variance of expectancies) is an older proxy and is not what `backtest_trend.py` uses.

## How scripts record trials

| Script | What it records | Notes |
|---|---|---|
| `scripts/b1_grid.py` | all 27 cells of entry {40, 55, 70} x exit {10, 20, 30} x EMA {150, 200, 250} on one dataset, `note` `b1_grid`, `spec_sha256` `b1-trend-following-v1` | appends on every run; skips a cell that produces no trades |
| `scripts/backtest_trend.py` | the single cell it runs (entry 55, exit 20, EMA 200 by default) | appends on every run unless `--no-ledger`; `dataset_id` is the CSV file stem |
| `scripts/scalping_feasibility.py` | every cell of the six-cell pre-registered grid, per timeframe (`dataset_id` is the registration dataset plus `-m15`, `-h1` or `-h4`) | `spec_sha256` is the committed registration hash; recording is skipped with `--no-ledger`. The same cell on three timeframes counts as three trials |

Default ledger path for all three is `docs/evidence/trials.jsonl`.

Current content (119 lines, 47 distinct keys): `trend_following` on BTCUSDT 240m (89 lines), ETHUSDT 240m (6) and SOLUSDT 240m (6); `hourly_box_sweep` on M15, H1 and H4 (6 each). 92 lines have no `sharpe_r`.

## Limits

- Summaries only. The ledger stores one mean R, one Sharpe and one setup count per cell. It does not store per-trade or per-block returns.
- PBO (probability of backtest overfitting, CSCV) needs a matrix of aligned per-block returns for all trials, with the same time blocks in every column. That matrix is not stored, so PBO cannot be computed from this ledger. Adding it would need a new record field or a companion file. See [RESEARCH_WORKFLOW.md](RESEARCH_WORKFLOW.md) and the plan in [PROFIT_PATH_PLAN.md](../06-plans/PROFIT_PATH_PLAN.md) (which names the path `docs/evidence/trials.jsonl`; the file is at `docs/evidence/trials.jsonl`).
- Completeness depends on discipline. A cell run without the ledger, or with `--no-ledger`, is an uncounted trial and makes the DSR too generous. The reports say so.
- The count is not independent trials. Distinct keys are counted as independent, but neighbouring parameter cells on the same data are highly correlated, so N overstates the effective number; conversely, the filter is by rule (not by dataset) in `backtest_trend.py`, so ETHUSDT and SOLUSDT cells inflate N for the BTCUSDT result.
- `spec_sha256` is a label for trend following, not a hash of a frozen spec, so edits to the rule do not change the key.
- Records are unauthenticated lines in a text file; integrity relies on version control and on `Ledger.sha256()` being cited in results.

Last verified against code: 2026-12-02
