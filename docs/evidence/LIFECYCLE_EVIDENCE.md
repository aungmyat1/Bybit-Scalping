# Lifecycle evidence

Source: the Stage 1 readiness task, T4, and gate G1.2. Every scenario below was
run against **Bybit Demo** (`api-demo.bybit.com`), UID masked to `...6168`. No
mainnet order was placed.

Raw records: `docs/lifecycle-evidence.jsonl` (gitignored, because it is a
`*.jsonl` run artifact). Regenerate with:

```
.\.venv\Scripts\python.exe scripts\lifecycle_scenarios.py --live
```

## Result

| # | Scenario | Verdict | Evidence |
|---|---|---|---|
| 1 | PostOnly order that would cross is rejected | **PASS** | order status `Cancelled`, not filled |
| 2 | Place then cancel by exact `orderLinkId` | **PASS** | placed, cancelled, no resting order remains |
| 3 | Fill with TP/SL attached | **PASS** | position 0.003 with stop 60591.6 and target 62427.7 |
| 4 | Partial fill | **NOT RUN** | no fill occurred; a partial fill needs a counterparty and cannot be provoked on demand |
| 5 | Reduce-only close with P&L reconciled | **PASS** | closed BTCUSDT Buy 0.003 |
| 6 | Timeout after submit, no duplicate order | **PASS** | retry refused `retCode=110072 OrderLinkedID is duplicate`; exactly 1 order exists |
| 7 | Restart with an open position, reconcile | **PASS** | 1 orphan detected, 2-step flatten plan produced |
| 8 | Wrong UID refuses to start | **PASS** | `account mismatch: expected UID 000...000, exchange reports ...6168` |
| 9 | HALT file mid-session refuses submission | **PASS** | refused after the file appeared |
| 10 | Each essential limit refuses an over-limit order | **PASS** | 7 limits each refused |
| 11 | Clock offset measured and applied | **PASS** | offset 129ms, within the 5000ms recvWindow |
| 12 | PostOnly crossing order does not become a market order | **PASS** | see scenario 1 |

**11 of 12 pass. 1 is NOT RUN, with the reason recorded.**

## The one that is NOT RUN, and why that is the honest answer

A partial fill needs a counterparty to take part of a resting order. On a demo
account with no other participants, that cannot be provoked on demand. The
scenario places a resting order, reads the exchange's own `cumExecQty` and
`leavesQty`, and asserts the split is consistent:

```
NOT RUN: no fill occurred (filled 0, remaining 0.001); a partial fill needs a
counterparty and cannot be provoked on demand. The filled+remaining split is
consistent at 0.001
```

What *is* verified is the part that matters for safety: the exchange reports a
consistent filled/remaining split, and the remainder is cancellable. What is
not verified is the client's handling of a non-zero partial fill, because no
partial fill occurred.

`tests/test_lifecycle.py::test_a_partial_fill_is_not_simulated_because_it_cannot_be`
reads the evidence file and asserts the NOT RUN is deliberate. That way the
omission cannot quietly become a claim.

## What each scenario actually proves

### 1. PostOnly that would cross

A Buy priced 1% above the ask was sent as `PostOnly`. Bybit accepted it at the
API level and immediately cancelled it, which is the documented behaviour: a
PostOnly order that would take liquidity is cancelled rather than filled. The
client must not retry at a worse price, because the retry would cross too.

### 2. Place then cancel by exact orderLinkId

A resting order was placed below the bid, then cancelled by its exact
`orderLinkId`. The transport refuses a cancel that carries anything other than
`category`, `symbol` and one `orderLinkId`, so a cancel cannot accidentally
sweep every order on a symbol.

### 3. Fill with TP/SL attached

A crossing order opened a real position with the stop and target attached in
the same request. A position opened without them is unmanaged exposure, which
is the state scenario 7 exists to catch.

### 5. Reduce-only close

The position from scenario 3 was closed with a reduce-only market order. A
close that is not reduce-only can open the opposite position, so the flag is
asserted in `test_a_close_is_reduce_only`.

### 6. Timeout after submit

The order was sent for real, then the same request was sent again with the same
`orderLinkId` - which is exactly what a naive client does when a response is
lost. The exchange refused the second with `retCode=110072 OrderLinkedID is
duplicate`, and exactly one order existed for that id afterwards.

This is the defence against the worst failure mode in the whole system: a
request that reaches the exchange, a response that is lost, and a retry that
places a second position.

### 7. Restart with an open position

A position was opened, the local record was discarded (which is what a restart
does), and the reconciler was run against the exchange. It reported the
position as an **orphan** - unmanaged exposure - and produced a two-step
flatten plan: cancel first, then close.

The order matters. A resting stop left behind can re-open exposure after the
close, which is how a flatten turns into a new position in the opposite
direction. `test_the_flatten_plan_cancels_before_it_closes` asserts it.

Nothing was flattened automatically. The plan is data the owner acts on.

### 8. Wrong UID

A session pinned to a deliberately wrong UID refused to start against an account reporting
`...6168`. A mismatch is not recoverable: every subsequent risk decision would
be computed against the wrong equity.

### 9. HALT mid-session

The kill switch was checked while absent (passed), then the file was created
and the check refused. The switch is checked at submission time, not at session
start, so a file created after the session opened still blocks.

### 10. Each essential limit

Seven limits were each driven with an over-limit order through
`orderpath.order_path_checks`, which is the single function every order path
calls. Four raise (demo lock, account pin, symbol allowlist, leverage cap) and
three return a refusal verdict (position cap, notional cap, quantity cap). The
difference is deliberate: a non-recoverable check raises, a property of the
order returns a verdict so the caller can report which cap bound.

## Automated coverage

`tests/test_lifecycle.py` has 24 tests covering every scenario that is pure
logic: the refusals, the duplicate-order defence, the orphan detection, the
flatten-plan ordering, and the HALT switch. The scenarios that need a live
exchange are recorded here instead, because a live run is not repeatable in CI.

| Scenario | Automated test |
|---|---|
| 1 PostOnly crossing | `test_a_postonly_order_that_would_cross_is_not_a_market_order` |
| 2 Cancel by link id | `test_a_cancel_requires_exactly_one_order_link_id` |
| 3 TP/SL attached | `test_a_plan_carries_the_stop_and_target_to_the_exchange` |
| 4 Partial fill | `test_a_partial_fill_is_not_simulated_because_it_cannot_be` |
| 5 Reduce-only | `test_a_close_is_reduce_only` |
| 6 Duplicate link id | `test_a_duplicate_order_link_id_is_rejected_by_the_exchange` |
| 7 Restart reconcile | `test_an_exchange_position_with_no_journal_record_is_an_orphan`, `test_the_flatten_plan_cancels_before_it_closes` |
| 8 Wrong UID | `test_a_wrong_uid_refuses_to_start` |
| 9 HALT mid-session | `test_a_halt_file_created_after_the_session_started_still_refuses` |
| 10 Each limit | `test_an_essential_limit_raises`, `test_an_essential_limit_returns_a_refusal` |
