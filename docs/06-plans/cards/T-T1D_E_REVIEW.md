# T-T1d / T-T1e: joint review (order path; no code authorized)

**Authority:** D41 item 4: prepare for joint owner review. This document
proposes; it changes nothing. Any implementation needs an owner decision
and its own card.

## The two gaps

| Card | Gap | Today |
|---|---|---|
| T-T1d concurrent | Two simultaneous `submit()` calls for one plan both run `check_not_already_submitted` (`submit.py:153`), both find nothing, both POST | The lookup is read-then-act; nothing is reserved before the POST |
| T-T1e crash window (G6) | The exchange accepts the order, then the process dies before the journal row is written | The lookup cannot see the order; a restart could submit it again. `reconcile` (`cli.py reconcile`) compares journal and exchange, but only when run by hand |

They share one cause: the journal learns about an order **after** the POST.
One design fixes both.

## Proposal: reserve before POST, resolve on start

1. **Reserve.** Before any exchange call, insert a journal row with
   `order_link_id` and status `RESERVED`. The journal already has a UNIQUE
   index on `order_link_id` (`journal.py:27`), so the second of two
   concurrent inserts fails at the database. That is the atomic guard for
   T-T1d; no lock or new service is needed.
2. **Submit.** POST with the same `orderLinkId`. On a definite exchange
   rejection, mark the row `REJECTED`. On success, mark it `OPEN` with the
   exchange order id.
3. **Resolve on start (T-T1e).** Before a session can arm, every `RESERVED`
   row is looked up on the exchange by `orderLinkId` (read-only query):
   found means mark `OPEN` and reconcile; not found means mark `ABANDONED`.
   Until every `RESERVED` row is resolved, the session refuses to arm, with a
   named reason. An unknown result (network error) leaves the row `RESERVED`
   and keeps the refusal: fail closed.

Bybit treats `orderLinkId` as unique per account for live orders, so a
retried POST after a crash is also refused by the exchange. That is a
second guard, not the primary one.

## What the owner is asked to decide

| # | Question | Recommendation |
|---|---|---|
| R-1 | Adopt reserve-before-POST as the design for both cards? | Yes: one change, using the existing UNIQUE index |
| R-2 | Resolve-on-start blocks arming until every `RESERVED` row is resolved? | Yes (fail closed); the alternative is a warning only |
| R-3 | Journal schema: add a `status` column through a migration that keeps existing rows (they become `OPEN`/`CLOSED` from their current fields)? | Yes; `trades.db` is never rewritten in place without a backup |
| R-4 | Test method: a two-thread test against a temporary SQLite journal with a recording fake transport (exactly one POST), and a simulated crash between POST and journal update (detected on restart, no second POST) | Yes; no network, no Demo calls |
| R-5 | One card for both, Maker DeepSeek, Checker Codex, after T-T1c passes | Yes |

## Out of scope

Arming, confirmation, the demo guard, the CLI confirmation flow and the
expiry gate (T-T1b) are unchanged. Nothing here authorizes an order.
