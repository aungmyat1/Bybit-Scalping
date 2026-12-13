# Plumbing ticket evidence

Source: the Stage 1 readiness task, T3. The plumbing card is a manual ticket
with no strategy behind it, so Stage 1 can place a real order through the real
gates without pretending a strategy produced it.

All runs below are on **Bybit Demo** (`api-demo.bybit.com`), UID masked to
`...6168`. No mainnet order was placed.

## What the card bypasses, and what it does not

| Check | Strategy card | Plumbing card |
|---|---|---|
| Demo lock | enforced | **enforced** |
| Account UID pin | enforced | **enforced** |
| Symbol allowlist | enforced | **enforced** |
| Risk per trade 0.5% | enforced | **enforced** |
| Stop distance defines size | enforced | **enforced** |
| Max order notional | enforced | **enforced** |
| Max order quantity | enforced | **enforced** |
| Open position cap | enforced | **enforced** |
| Daily loss cap | enforced | **enforced** |
| Leverage cap | enforced | **enforced** |
| HALT kill switch | enforced | **enforced** |
| Literal `CONFIRM` | enforced | **enforced** |
| **Cost viability** | enforced | **bypassed, recorded** |

The bypass is exactly one gate. It is recorded in the journal row as
`bypassed=COST_VIABILITY`, and the trade carries reason code `PLUMBING`, which
`report._r_multiples` filters out of every edge statistic.

## The bypass window is narrow

The card bypasses the cost gate, not the size gate, so a stop tight enough to
fail the cost check is often too tight to size at all. At 0.5% risk on
984.39 USDT equity with a 1,000 USDT notional cap and a 0.01 BTC quantity cap:

| Stop width | Quantity needed | Outcome |
|---|---|---|
| 0.10% | 0.049 BTC | refused: `ORDER_TOO_LARGE` (4,900 USDT) |
| 0.50% | 0.009 BTC | **accepted**, cost 0.160R (above the 0.15R cap) |
| 0.98% | 0.008 BTC | accepted, cost 0.081R (below the cap, so no bypass needed) |
| 5.00% | 0.000984 BTC | refused: `SIZE_BELOW_STEP` |

So the band where a card is sizeable *and* actually needs the bypass is roughly
0.49%-0.53% of price. That is a property of this account's equity, not of the
card, and it is the same sizing constraint recorded in
[METHOD_DECISION.md](../04-strategies/METHOD_DECISION.md) section 4a.

## Run 1: card built, not confirmed

```
bybit-ai-exec ticket --card plumbing --side Buy --entry 61000 --stop 60400 --target 62000
```

```
env=demo endpoint=https://api-demo.bybit.com auth=hmac uid=...6168 key=...nkXm
card=plumbing symbol=BTCUSDT side=Buy
entry=61000 stop=60400 target=62000
qty=0.008 notional=488.00 USDT
stop=0.984% of price, cost=0.081R
bypassed=COST_VIABILITY

[DRY RUN - no order will be sent]
Symbol: BTCUSDT
Category: linear
Direction: Buy
Qty: 0.008
Price: 61000
Estimated value: 488.000
TP: 62000
SL: 60400
OrderLinkId: aiexec-20261201T122342979Z-9e307097
WARNING: estimated value exceeds 20% of equity or $10,000

Fingerprint: e653fdf6964260d0
Reason code: PLUMBING (excluded from edge statistics)

Not confirmed. Re-run with --confirm CONFIRM to approve.
```

Exit code 0. No order sent.

## Run 2: wrong confirmation word refused

```
bybit-ai-exec ticket --card plumbing ... --confirm yes
```

```
refused: human confirmation must be exactly "CONFIRM"
```

Exit code 2. The literal gate holds.

## Run 3: DRY_RUN blocks the submit

```
bybit-ai-exec ticket --card plumbing ... --confirm CONFIRM --submit
```

```
DRY_RUN: confirmed but not submitted
OrderLinkId: aiexec-20261201T122423371Z-ea4702f9
Journal row: reason=PLUMBING notes=card=plumbing bypassed=COST_VIABILITY cost=0.081R stop=0.984% session=plumbing
```

Exit code 0. `DRY_RUN` is enforced twice - once in `ticket.confirm`, once in
`submit.submit` before the workflow is constructed - and both held.

## Run 4: real Demo order accepted

`DRY_RUN=false` set for this invocation only, never in `.env`:

```
bybit-ai-exec ticket --card plumbing --side Buy --entry 61000 --stop 60400 --target 62000 --confirm CONFIRM --submit
```

```
order accepted by the exchange
OrderLinkId: aiexec-20261201T122434080Z-bb8941c7
Journal row: reason=PLUMBING notes=card=plumbing bypassed=COST_VIABILITY cost=0.081R stop=0.984% session=plumbing
```

Exit code 0.

## Run 5: the order verified on the exchange

```
GET /v5/order/realtime?category=linear&symbol=BTCUSDT
```

```
orderLinkId aiexec-20261201T122434080Z-bb8941c7 status New side Buy qty 0.008
  price 61000 stopLoss 60400 takeProfit 62000
positions: []
```

The order is resting at 61,000 with the stop at 60,400 and the target at
62,000 attached, and no position has opened because the price is above the
limit. That is the expected state for a PostOnly Buy below market.

## Run 6: cancelled by exact orderLinkId

```
POST /v5/order/cancel {"category":"linear","symbol":"BTCUSDT","orderLinkId":"aiexec-20261201T122434080Z-bb8941c7"}
```

```
cancel retCode 0 OK
remaining orders: []
```

The account is flat and has no resting orders.

## What this proves and what it does not

**Proves:** the plumbing card builds, sizes from the stop distance, validates
against the live instrument filters, prints the confirmation card, refuses a
wrong confirmation word, is blocked by `DRY_RUN`, submits a real order to Demo
when `DRY_RUN` is off, attaches TP/SL, and can be cancelled by exact
`orderLinkId`. The bypass is recorded and the trade is excluded from edge
statistics.

**Does not prove:** that a fill behaves correctly (the order rested and was
cancelled, so no position opened), that partial fills work, or that the
reconciliation path handles a real position. Those are T4 and T5.
