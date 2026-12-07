# D41 owner-approved append receipt

Executed 2026-12-06 under D42, after owner approval of the exact artifact.
This is an execution receipt, not a new independent Checker verdict.

```json
{
  "authority": "Owner instruction in this session, 2026-12-06 Asia/Rangoon",
  "head": "42685cd53582efb72e38b017a787e313d1c0c2d2",
  "before": {
    "rows": 121,
    "all_n": 49,
    "trend_n": 29
  },
  "after": {
    "rows": 391,
    "all_n": 319,
    "trend_n": 299
  },
  "ledger_before_sha256": "ae301c399c50633b88083c95e47dd04fde32adf058d2c1aef8ff6f5e57a9b8c2",
  "ledger_after_sha256": "30c72121acb45ac9b19220f359eab39b861f18070f1f548eaf1bcdf474e250bd",
  "proposal_sha256": "d5d056eaece66b7f6609ff5ae887acf9edc161e4ca0467e8133c39374829dfe5",
  "provenance_sha256": "dfc5087f0057033a2f0ad50a59355ca84b7832084aaa34b48695183eed7ecd0a",
  "prefix_preserved": true,
  "evidence_directory": "C:\\Users\\aungp\\AppData\\Local\\Temp\\d41-approved-append-ge_39esx"
}
```

Validation: exact proposal hash, baseline ledger/provenance hashes, canonical row parsing, 270 unique new identities, copied-ledger counts, byte-exact original prefix preservation and exact final concatenation all passed. Proposal and provenance unchanged. No market evaluations, network, orders or commits performed.

External evidence directory retains the pre-append ledger, exact approved proposal, provenance and machine-readable receipt. No claim of complete historical accounting is made. Historical breach remains disclosed; owner accepted its documented recovery as an exception under D42.

See [owner decision record](../01-charter/DECISIONS.md#d42---2026-12-06-card-b-disposition-and-fd-1b-go) and [FD-1b Maker handoff](../06-plans/cards/FD1B_MAKER_HANDOFF.md).
