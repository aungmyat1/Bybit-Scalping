# The ticket-to-CONFIRM path

The runner produced tickets and the workflow executed plans behind a literal
`CONFIRM`, but nothing connected the two. This document records the connection
and the evidence that it works.

## The chain

```
runner ticket  ->  size  ->  OrderPlan  ->  confirmation card
                                              |
                                    owner types CONFIRM
                                              |
                                    confirm() gate
                                              |
                              DRY_RUN ? stop : hand to workflow
```

`ticket.py` owns everything up to the gate. `workflow.Workflow.execute` owns
submission and already required the literal string; this module's job is to
make sure the plan handed to it is the plan the owner reviewed.

## Three invariants

1. **The quantity is derived, never supplied.** It comes from the risk budget
   and the stop distance. A caller that could pass a size would be able to
   bypass the risk model, which is the reason the caps exist.
2. **The plan is immutable once shown.** `review()` renders the card and pins a
   SHA-256 fingerprint of the fields being approved. `confirm()` recomputes it
   and refuses if it changed. A plan that changed between review and
   confirmation is the exact failure a CONFIRM gate exists to prevent.
3. **`DRY_RUN` is enforced, not decorative.** Either the flag passed to
   `confirm()` or the one captured in the `Review` is enough to block
   submission, so a caller that forgets one still cannot submit.

## Evidence

A session replayed at `2025-10-22T14:45Z` produced two tickets, both pinned to
the frozen spec hash `eda017999da05b80...`:

```
('TICKET', 'SETUP_FOUND', 'Buy 2.00R, cost 0.07R')
('TICKET', 'SETUP_FOUND', 'Sell 2.00R, cost 0.11R')
```

Both alerts were recorded with entry, stop and target. `bybit-ai-exec confirm`
then rendered the card and gated it:

```
[DRY RUN - no order will be sent]
Symbol: BTCUSDT
Direction: Sell
Qty: 0.006458396896732712242487862485
Price: 108365.2
Estimated value: 699.87
TP: 106841.0
SL: 109127.3
OrderLinkId: aiexec-20261130T204736035Z-cf664f8a
WARNING: estimated value exceeds 20% of equity or $10,000

Fingerprint: 03aa232d6490e643
```

| Confirmation | Result |
|---|---|
| `--confirm yes` | refused, exit 2 |
| `--confirm CONFIRM` | accepted, `Submitted: False (DRY_RUN)` |

The 20%-of-equity warning is correct and worth noting: 699.87 USDT notional on
984.39 USDT equity is 71% of the account. That is not a bug in the warning, it
is the leverage implied by a 0.5% risk budget over a 762-point stop. The
position is small in risk terms and large in notional terms, and the card says
so.

## The caps had to be fixed first

The first attempt at this run produced **zero** tickets, blocked by the size
caps:

```
QTY_TOO_LARGE: 0.003711873510558069381598793363 exceeds MAX_ORDER_QTY_BTC 0.001
ORDER_TOO_LARGE: notional 699.87 USDT exceeds MAX_ORDER_USDT 500
```

That is the mismatch documented in [ACCOUNT_GUARDS.md](./ACCOUNT_GUARDS.md),
observed rather than predicted. The caps were then set coherently for the demo
account's 984.39 USDT equity:

| Variable | Before | After | Why |
|---|---|---|---|
| `MAX_ORDER_USDT` | 500 | 1000 | fits a 0.5%-risk order |
| `MAX_ORDER_QTY_BTC` | 0.001 | 0.01 | agrees with the notional cap within 8% instead of 5.4x |
| `MAX_DAILY_LOSS_USDT` | 100.0 | 30.0 | 3.05% of equity, 6.1R at 0.5% risk, so it binds |

At BTC 93,000 the two size caps now imply 930 and 1000 USDT, so the notional cap
binds and the quantity cap is a genuine backstop rather than the binding
constraint.

## What is still not proven

- **No order has been submitted.** `DRY_RUN=true` and the gate returns
  `submitted=False`. The submission path in `workflow.Workflow.execute` has
  never run against the demo exchange.
- **The management path is untested live.** `management.py` implements the 50%
  partial at 1:1 and the fee-buffered breakeven, and it is unit-tested, but no
  live position has been managed through it.
- **`reconcile` has still not seen real drift.** The demo account is flat, so
  the orphan and mismatch paths remain unit-test-only.
