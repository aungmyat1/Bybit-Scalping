# FD-1b bounded acquisition and admission

Owner approved 2026-12-07 under D45. Maker: Codex; independent Checker: a separate Codex session. No self-acceptance.

Scope: new `scripts/acquire_fd1b_history.py`, synthetic tests, existing script-classification inventories, and necessary documentation. Preserve legacy fetch behavior, data files, ledger, provenance, gates and specs.

One public unauthenticated acquisition: Bybit V5 `/market/kline`, category linear, BTCUSDT, interval 240, limit 1000. Start inclusive 2020-07-12 04:00 UTC; end exclusive 2026-12-07 00:00 UTC. Every request must be explicitly bounded. No alternate endpoint, current-window request, credentials or trading API. Maximum 20 pages / 60 HTTP attempts, three attempts per page, timeout 20 seconds, at least one second between attempts. Stop on HTTP error/rate limit, no progress, missing coverage, invalid response or sealed timestamp. Retain raw pages and failed-request receipts before parsing. Reject sealed timestamps before OHLC validation/use; never silently filter them into an admitted dataset.

Output only to a new external directory. Keep ordered request/page metadata, exact raw response bytes/hashes, established parser/transform code pins, reproducible CSV, 01A manifest, continuity and refusal/admission evidence. Legacy manifests are not backfilled. An acquired historical artifact is development/SEEN, not unseen verification.

Acceptance: synthetic preflight demonstrates bounds, pagination, retries/budgets, scope refusals, no-progress/duplicate/gap rejection, raw retention, sealed refusal, external-only outputs and reproducible identity/CSV. Run it before network. Independent Checker must validate raw-to-CSV, identity and admission before FD-1b research consumes the artifact. No strategy evaluation or ledger append belongs in this task. Record full commands, failures and integrity.

The owner also approved the existing [development WFE protocol](../FD1B_WFE_PROTOCOL.md). Its synthetic implementation and independent review remain prerequisites to real WFE evaluation, as is authentic data admission. No forward testing or T-X9.
