# FD-1b data recovery audit and acquisition proposal

Date: 2026-12-07, Asia/Rangoon. Scoped owner-authorized investigation; no market evaluation, bar CSV read, download or ledger append.

## Result and search limits

No authentic existing BTCUSDT H4 01A-compatible dataset/manifest was recovered within the inspected scope. This is a bounded negative finding, not proof that no external owner backup exists.

Searched metadata filenames in the current repository (including ignored files, excluding Git internals, virtualenv, node modules and bytecode), all reachable Git histories for `data/BTCUSDT_240m_manifest.json`, and existing FD-1b/data-identity task-specific temporary evidence trees. No other project repository or entire user profile was inspected. Scope and exact candidate paths are in the external audit below.

Three distinct historical BTC H4 manifest contents were found; none has `identity_schema`, `dataset_identity` or boundary-sensitive `raw_pages_sha256`. Current legacy metadata and the Maker snapshot are not 01A-admitted. Four Checker fixture manifests are synthetic or deliberately missing identity, not authentic venue observations. A valid-looking synthetic identity must never be promoted to historical data provenance.

The legacy manifest declares 14,008 rows, `raw_pages=15`, CSV SHA-256 `85bf3403abad83431e7ca86f45770a582e3ef9efdf49d86720e70a091789ba26`, and concatenated raw hash `f4274fedf7d61c4c73c25cba3c16918ce940e469a10316a0c017dd04781e1437`. These are metadata declarations, not fresh byte verification. A concatenated hash cannot recover page boundaries or missing raw responses. Neither current parser defaults nor present-day API responses establish the original acquisition provenance.

[Data dictionary](../07-reference/DATA_DICTIONARY.md) explicitly states that existing manifests were not backfilled and fetchers did not retain raw pages. No legacy manifest, identity or data file was modified.

External machine-readable evidence: `C:/Users/aungp/AppData/Local/Temp/fd1b-data-audit-uvevyyjk/RECOVERY_AUDIT.json`; baseline protected hashes/status in `start.json` and final integrity in `end.json` in the same directory. Retain these as evidence, not disposable test scratch.

## Acquisition proposal - NOT AUTHORIZED

Recovery is unavailable from inspected artifacts. If no authentic owner backup with raw page boundaries, parser/transform provenance and matching manifest is supplied, propose a separate historical-data acquisition/admission card:

1. Public, unauthenticated Bybit V5 kline, linear BTCUSDT, interval 240 only. No account endpoints, keys or orders. Proposed historical span: the existing manifest's first bar (2020-07-12 04:00 UTC) through bars opening strictly before 2026-12-07 00:00 UTC; last permitted H4 open 2026-12-06 20:00 UTC. No operational refresh or forward population.
2. First implement and synthetically verify an explicitly bounded fetch path. The current `fetch_bars.py` CLI is relative `--days` only and is NOT an approved command for this task. Do not fetch a current span then filter sealed bars. Every request must carry a historical end bound; unexpected sealed timestamps must fail closed without being ingested/evaluated. Return/retain a refusal receipt rather than silently filtering a bad response.
3. Store raw response bytes per page, ordered page manifest, request bounds/parameters, source/venue/category and acquisition time in a new external artifact directory. Record page hashes and page-boundary-sensitive ordered digest, real parser version/code hash and actual transform settings. No invented reconstruction of the old dataset.
4. Derive CSV reproducibly from those raw pages with the established parser/transform; emit the established 01A identity, verify it independently, validate timestamps/OHLC/duplicates/coverage/content hash and seal cutoff before strategy access. Preserve legacy `data/` untouched. Do not substitute Binance or another contract/venue.
5. Treat this as a newly acquired historical development dataset, SEEN once used for development; never unseen verification. Record differences from old results and do not alias differing bytes to the old ledger population. Output admission evidence only; no strategy evaluation in the acquisition task.
6. Independent Checker must verify reproducible raw-to-CSV output, identity fields, bounded requests/refusals and no protected-data consumption before FD-1b can use it. Downloads, implementation of that new acquisition card and new network calls require a separate owner go. No additional trial-ledger append is included.

Request-volume limits, exact bounded acquisition implementation/commands and artifact destination must be concrete in that card before network authorization. Existing operational T-S1 permission is not inferred from this proposal.

## Current disposition

FD-1b real run remains blocked on authentic 01A admission. Do not downgrade C-1 or compute a replacement identity from legacy hashes. Regression fixture permission is separate and does not admit legacy fixtures for the real run. See the [proposed WFE protocol](../06-plans/FD1B_WFE_PROTOCOL.md).


## Subsequent approval - D45, 2026-12-07

The owner approved the one bounded acquisition, after synthetic preflight, in the [implementation card](../06-plans/cards/FD1B_DATA_ADMISSION.md). Prior not-authorized wording above is historical. The final requested bar must close before acquisition; the implementation refuses pre-cutoff execution without network. Independent data admission remains required before strategy use.
