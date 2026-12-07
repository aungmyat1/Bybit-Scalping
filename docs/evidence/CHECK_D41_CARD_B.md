# D41 Card B final technical verdict

Recorded 2026-12-06 by Codex at the owner's request. This records completed
Checker findings; it does not claim a new implementation review or test run.

**Technical verdict: PASS.** T-I7/T-I8 Card B technical acceptance combines the
final narrow B-1/B-2 PASS with the unaffected prior criterion passes below.
Implementation baseline: HEAD `42685cd53582efb72e38b017a787e313d1c0c2d2`, reviewed
with the existing uncommitted work present. This is not a clean-commit verdict.

## Acceptance record

| Criterion | Final technical verdict | Evidence and limits |
|---|---|---|
| B-1 inventory | PASS | Final recheck closes population/inventory mismatch; generated inventory agrees with registries. |
| B-2 accounting | PASS | Actual CLI reference uses established identity fields and aliases on the provenance pin; different content remains distinct. Both 34/7 and 18/5 synthetic populations agree across events, ledger, console and report. Required no-ledger run header appears once; no ledger write. |
| B-3 cell selection | PASS preserved | Prior countability and unchanged trade-selection evidence; not rerun in the final narrow recheck. |
| B-4 stressed V2 inputs | PASS preserved | Prior stressed-input/rejection evidence; protected code unchanged. |
| B-5 protected state | Current-state PASS preserved | Specs, thresholds and ledger endpoint integrity verified. This does not certify uninterrupted historical no-append compliance. |
| B-6 proposal preparation | Narrow PASS preserved | Exact 270-row BTC selector artifact previously regenerated and verified. No claim of complete historical accounting or approval to append. |
| B-7 funding omission | PASS preserved | Prior report evidence; protected baseline code unchanged. |
| B-8 test isolation | PASS preserved | Synthetic fixtures/temporary accounting paths and prior refusal evidence; no new stored-data evaluations. |

## Checker sources

Final authoritative review:
`C:/Users/aungp/AppData/Local/Temp/d41_final_checker_678d15b185eb48b4a18a5f22f47aaf44/CHECKER_REPORT.md`.
SHA-256: `34d2a554031f8394dea3acac6237c718a76d0fec9306262c5ddd9c135fc13f75`.

Its `results.json`, `pytest.log`, `start.json`, `end.json`, `post_cleanup.json`
and `preserved.json` retain detailed probes and integrity evidence. Final focused
result: **20 passed in 8.64s**, exit 0; no final full-suite rerun was claimed.

Preceding semantic review:
`C:/Users/aungp/AppData/Local/Temp/d41_semantic_checker_ea6731469e424d8892b49f3ff943846c/CHECKER_REPORT.md`.
Its two remaining failures are superseded only by the final recheck; unaffected
passes and their limitations remain applicable. Earlier preserved criterion
history is cited in that review. Local temporary evidence should be retained
with the project handoff; paths alone are not durable storage.

Final Checker endpoint: unchanged HEAD/status and 440 file hashes, including
ledger SHA-256 `ae301c399c50633b88083c95e47dd04fde32adf058d2c1aef8ff6f5e57a9b8c2`
and provenance SHA-256
`dfc5087f0057033a2f0ad50a59355ca84b7832084aaa34b48695183eed7ecd0a`.

## Historical process disposition — separate and open

An earlier Card B smoke run appended two real-ledger rows (121 -> 123), followed
by hash-verified restoration. Exact original command/timing/intermediate bytes
were not retained. The breach remains disclosed, unwaived and awaiting owner
disposition. Endpoint equality cannot prove the ledger was never changed.
Technical PASS neither closes this process issue nor supplies missing evidence.

## Pending owner decisions

See [D41 owner decision brief](../06-plans/D41_OWNER_DECISION_BRIEF.md).
The 270 proposed rows are **not approved or appended**. FD-1b remains prepared
and **not started**. Its existing Card C start conditions still apply: Card B
Checker PASS, explicit approval of ledger additions, and explicit owner
"go FD-1b". This record grants none of those owner approvals.


## Subsequent owner disposition - D42, 2026-12-06

The owner accepted the documented historical recovery as an exception, retaining the breach, approved the exact proposal and controlled append, and gave "go FD-1b". See [append receipt](D41_APPROVED_APPEND.md). This later authorization supersedes pending owner-decision status above; it does not change historical Checker results or certify original process compliance. FD-1b is authorized but not yet implemented.
