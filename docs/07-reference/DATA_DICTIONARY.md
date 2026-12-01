# Data dictionary

Source of truth: `scripts/fetch_bars.py`, `scripts/fetch_funding.py`, `scripts/verify_data.py`, `src/bybit_ai_exec/dataset.py`, `src/bybit_ai_exec/bars.py`, `data/*_manifest.json`

All market data is public Bybit V5 data, fetched from `https://api.bybit.com` (no credentials), category `linear`. Files are stored in `data/` and are produced only by the two fetch scripts. They are meant to be immutable once fetched: each CSV has a manifest holding its SHA-256.

## Files in `data/`

Naming: `<SYMBOL>_<interval>m_bars.csv` with the Bybit interval in minutes (`15`, `60`, `240`), the matching `<SYMBOL>_<interval>m_manifest.json`, and `<SYMBOL>_funding.csv` with `<SYMBOL>_funding_manifest.json`.

| Symbol | Series | Rows | First bar / funding (UTC) | Last (UTC) |
|---|---|---:|---|---|
| BTCUSDT | 15m bars | 38,999 | 2025-10-20 12:30 | 2026-11-30 18:00 |
| BTCUSDT | 60m bars | 52,999 | 2020-11-14 01:00 | 2026-12-01 07:00 |
| BTCUSDT | 240m bars | 13,999 | 2020-07-12 04:00 | 2026-12-01 04:00 |
| BTCUSDT | funding | 6,800 | 2020-09-17 00:00 | 2026-12-01 08:00 |
| ETHUSDT | 60m bars | 50,096 | 2021-03-15 00:00 | 2026-12-01 07:00 |
| ETHUSDT | 240m bars | 12,524 | 2021-03-15 00:00 | 2026-12-01 04:00 |
| ETHUSDT | funding | 6,697 | 2020-10-21 08:00 | 2026-12-01 08:00 |
| SOLUSDT | 60m bars | 44,960 | 2021-10-15 00:00 | 2026-12-01 07:00 |
| SOLUSDT | 240m bars | 11,240 | 2021-10-15 00:00 | 2026-12-01 04:00 |
| SOLUSDT | funding | 6,304 | 2021-06-29 08:00 | 2026-12-01 08:00 |

Row counts and dates are taken from the manifests (bar dates converted from the manifest's epoch milliseconds). The M15 file covers only BTCUSDT and only about 406 days; there is no ETHUSDT or SOLUSDT M15 file. Each bar CSV has one more line than its manifest `rows` (the header).

### Bars CSV

Written by `fetch_bars.py` `write_csv`, oldest first, UTF-8, comma separated, header row.

| Column | Type | Meaning |
|---|---|---|
| bar_open_utc | string | bar open time, UTC, format `YYYY-MM-DDTHH:MM:SSZ` |
| open, high, low, close | decimal string | exactly as returned by Bybit, not rounded |
| volume | decimal string | base-asset volume |
| turnover | decimal string | quote-asset turnover |

`CsvBarSource` (`bars.py`) reads only `bar_open_utc`, `open`, `high`, `low`, `close` into `Bar` objects; `volume` and `turnover` are not used by any rule. Rows that fail to parse are silently skipped, rows are re-sorted by time, and when a `now` clock is supplied bars whose window has not finished are dropped.

### Funding CSV

Written by `fetch_funding.py`, oldest first.

| Column | Type | Meaning |
|---|---|---|
| funding_utc | string | settlement time, UTC, ISO 8601 ending in `Z` (usually every 8 hours) |
| symbol | string | |
| funding_rate | decimal string | rate per settlement as returned by Bybit (for example `0.0001`) |

### Manifests

Bar manifest (`fetch_bars.py` `write_manifest`, indent 2):

| Key | Meaning |
|---|---|
| symbol, interval | request parameters; `interval` is the Bybit string, for example `"240"` |
| source | endpoint URL |
| fetched_utc | fetch time, `YYYY-MM-DDTHH:MM:SSZ` |
| rows | number of data rows in the CSV |
| first_bar_utc, last_bar_utc | despite the names, these are epoch milliseconds as strings, not ISO dates |
| csv | CSV file name |
| csv_sha256 | SHA-256 of the CSV bytes |
| raw_pages | number of API pages fetched |
| raw_sha256 | SHA-256 of the concatenated raw API responses |
| note | states that the unclosed final bar is excluded and rows are oldest first |

Funding manifest (`fetch_funding.py`, sorted keys): `symbol`, `rows`, `first_funding_utc` and `last_funding_utc` (ISO 8601 with `+00:00`), `csv_sha256`, `source`, `raw_pages`. It has no `fetched_utc` and no `raw_sha256`. `fetch_funding.py` does not keep the raw pages either; `fetch_bars.py` also only hashes them and does not write them to disk.

## How the files are produced

`scripts/fetch_bars.py --symbol S --interval I --days N [--category linear] [--out data]` (defaults BTCUSDT, 15, 400):

1. Calls `GET /v5/market/kline` with `limit=1000`, walking backwards with `end = oldest - 1`, pausing 0.25 s between pages, until the requested number of days is covered. Each request retries 3 times, then raises `FetchError`. A non-zero `retCode` raises.
2. De-duplicates by timestamp, sorts oldest first, and drops the final bar if `newest + interval` is later than the fetch time (the unclosed bar).
3. Writes the CSV, then the manifest with the CSV hash.

`scripts/fetch_funding.py --symbol S --days N` (defaults BTCUSDT, 2200): walks `GET /v5/market/funding/history` backwards by `endTime` with `limit=200`, de-duplicates by `fundingRateTimestamp`, writes the CSV and manifest.

Both scripts overwrite existing files. Because they overwrite, a re-fetch changes the hash, and `verify_manifest` then fails for anything still holding the old manifest.

## How the files are validated

- `bars.verify_manifest(csv, manifest)` recomputes the CSV SHA-256 and compares it with `csv_sha256`; mismatch or a missing file raises `BarSourceError`. `operate.py` calls it on the bar file before a session. Funding CSVs have no equivalent check in code.
- `scripts/verify_data.py [--out docs/evidence/DATASET.md]` runs `dataset.verify_bars` on exactly three files: BTCUSDT M15, H1 and H4. It does not check ETHUSDT, SOLUSDT, the funding files or any manifest hash. It prints and writes a Markdown report, and exits 0 only if every report is `clean`.

`dataset.verify_bars` checks, per series:

| Check | Rule |
|---|---|
| gaps | consecutive timestamps further apart than one interval; counts missing bars per gap |
| duplicates | equal consecutive timestamps |
| out of order | a timestamp earlier than its predecessor |
| unclosed | non-zero only for a single-bar file; the check does not inspect the last bar against a clock, so it is effectively always 0 for real files |
| outliers | high-low range greater than 10 times the median range (`outlier_factor = 10`); reported as a warning and does not affect `clean` |

`clean` means no gaps, duplicates, out-of-order or unclosed bars. `common_window` is the intersection of the series' first and last timestamps; `like_for_like` is false if any series starts later or ends earlier than the widest span. The verifier never repairs data.

## Known gaps and caveats

- Open interest history is not fetched or stored anywhere. Cards that would use it cannot be evaluated; see [PROFIT_PATH_PLAN.md](../06-plans/PROFIT_PATH_PLAN.md) and [DAILY_ENTRY_REQUIREMENTS.md](../06-plans/DAILY_ENTRY_REQUIREMENTS.md).
- No order book, trade tape or other order-flow data exists, only OHLCV bars.
- Funding history is fetched for the three symbols, but no backtest or research script reads the funding CSVs (the only `funding` hits outside the fetch script are the cost helper in `costs.py`, which defaults funding to zero, and the journal column `funding_usd`). Backtest results are therefore not funding-adjusted.
- The three BTCUSDT bar files do not cover the same window (M15 starts 2025-10-20, H1 2020-11-14, H4 2020-07-12), so `verify_data.py` reports like-for-like as "No" and a timeframe comparison must be restricted to the common window.
- `docs/evidence/DATASET.md` was last generated from an older fetch (it lists H1 at 9,999 bars from 2025-10-10 and H4 at 2,999 bars from 2025-07-18) and does not match the current files and manifests. Re-run `verify_data.py` to regenerate it.
- The `fetch_bars.py` docstring says the raw response is stored before parsing, but the code only hashes the raw pages (`raw_sha256`); the raw bytes are not written to disk, so the CSV cannot be re-derived from stored raw data.

Last verified against code: 2026-12-02
