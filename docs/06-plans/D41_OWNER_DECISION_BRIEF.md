# D41 owner decision brief — 270 proposed rows

Prepared 2026-12-06. **Decision pending; no append or FD-1b start authorized.**
Card B is technically PASS, as recorded in the
[final technical verdict](../evidence/CHECK_D41_CARD_B.md).

## Exact artifact and scope

[T-F5B_PROPOSED_ROWS.jsonl](../evidence/T-F5B_PROPOSED_ROWS.jsonl): **270 rows**,
158,837 bytes; SHA-256
`d5d056eaece66b7f6609ff5ae887acf9edc161e4ca0467e8133c39374829dfe5`.

BTCUSDT H4 B1 **selector train-window evaluations only**: 10 anchored folds
(`train0` through `train9`) x the frozen 27-cell entry/exit/EMA grid, rule
`trend_following`, costs-v1. Prior Checker evidence verified regeneration of this
exact artifact. This brief re-read the artifact and reconciled identities only;
it did not rerun historical market data. See the existing
[proposal](../evidence/T-F5B_PROPOSAL.md) for generation and schema details.

## Measured trial-count impact

Read-only set union of proposal identities with the current ledger, using its
adjacent provenance file; **no append, including to a scratch ledger**, occurred.

| Measure | Current | If these exact rows were appended once |
|---|---:|---:|
| Physical ledger rows | 121 | 391 |
| Distinct N, all ledger rules | 49 | 319 |
| Distinct N, trend-following rule | 29 | 299 |

All 270 proposal identities are distinct and absent from the current ledger.
The two N scopes are different: 49 -> 319 is global; 29 -> 299 is the
trend-following population described by the original proposal. Neither is an
unqualified claim about every possible DSR filter. Adding historical search
changes the statistical input population; any DSR must be recomputed for its
actual filter and moments before it is quoted. No new DSR or strategy verdict
was calculated here.

Baseline ledger SHA-256:
`ae301c399c50633b88083c95e47dd04fde32adf058d2c1aef8ff6f5e57a9b8c2`;
provenance SHA-256:
`dfc5087f0057033a2f0ad50a59355ca84b7832084aaa34b48695183eed7ecd0a`.
Any later append decision should identify the exact proposal and baseline bytes,
and recheck identity impact if either accounting store changes.

## Remaining limitations

- These are development/selection results, not fresh out-of-sample evidence;
  never pool their trades with test-window performance.
- BTC selector history only. ETH/SOL, unrecorded past searches and other omitted
  evaluation families are not recovered. Approval would not make the ledger a
  complete history of all research.
- The proposal excludes the 10 chosen-cell test-window evaluations; the prior
  narrow B-6 verification does not expand to certifying all historical coverage.
- No funding carry is added. Technical acceptance of accounting does not change
  B1's strategy status or establish profitability/trading readiness.
- The proposal's illustrative DSR percentages use representative moments and
  must not be treated as a newly measured B1 result.
- The exact proposal exists locally but is gitignored. Any decision to track it
  or preserve an approved durable copy is separate; no ignore-policy change or
  commit is made here.

## Owner choices and separate process issue

**Approve this exact artifact, reject it, or defer.** Approval should name its
270-row scope and SHA-256. Until then, no rows may be appended. If deferred or
rejected, quoted trial-history/DSR claims must disclose the omitted selector
history. Any append action needs an explicit instruction and recorded before/after
integrity; this brief executes no append command.

Separately, the historical real-ledger append (121 -> 123) and restoration remain
**unwaived; owner disposition pending**. Technical PASS is not process clearance.
The missing original chronology is not reconstructed by endpoint hash equality.

FD-1b remains **not started**. Card C still requires the technical PASS, explicit
approval of ledger additions, and explicit owner "go FD-1b". Proposal approval
alone does not provide that go instruction.


## Owner disposition update - 2026-12-06 (D42)

The owner accepted documented historical recovery as an exception, retaining the breach and missing chronology in the record; approved the exact 270-row proposal and its controlled append; and explicitly gave "go FD-1b". The approved rows have now been appended once with the original prefix preserved. See [append receipt](../evidence/D41_APPROVED_APPEND.md). FD-1b is authorized, implementation not yet started; see [Maker handoff](cards/FD1B_MAKER_HANDOFF.md). Earlier pending-status text above records the state when this brief was prepared and is superseded by this update.
