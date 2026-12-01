# The submission path

The last unexercised link. `workflow.Workflow.execute` could submit, but nothing
built the three final risk checks it requires by name, so the path had never
run. `submit.py` builds them and wires the whole chain.

## The chain

```
ticket -> plan -> review -> CONFIRM -> final checks -> workflow.execute
```

`submit.submit` is the only function that can reach `/v5/order/create`. The
order of operations is the safety property:

1. `ticket.confirm` re-checks the literal string and the plan fingerprint.
2. `DRY_RUN` short-circuits before the workflow is even constructed.
3. `workflow.prepare` runs the four staged checks.
4. `workflow.execute` re-runs the three final checks and submits.

A failure at any step raises. Nothing is caught and downgraded.

## The three final checks

`execute` demands exactly three callables and treats anything that is not
literally `True` as a refusal. Each check therefore returns `True` or raises -
a check that returned `None` on success would silently block every order, and
one that returned `None` on failure would silently allow one.

| Check | Refuses when |
|---|---|
| `make_kill_switch_check` | the `HALT` file exists (existence, not content - a truncated write must not re-enable trading) |
| `make_daily_loss_check` | realised loss has reached `MAX_DAILY_LOSS_USDT` converted to R |
| `make_open_position_check` | the account already holds `MAX_OPEN_POSITIONS` |

They are re-evaluated at submission time, not reused from the session. A kill
switch checked five minutes ago is not a kill switch.

## Evidence: a real order on demo

With `DRY_RUN=false` and every check passing, the chain submitted to
`api-demo.bybit.com` and the exchange accepted:

```
orderId:      041bae79-b88a-49a8-b662-c9da55e50c61
symbol:       BTCUSDT
side:         Sell
orderType:    Limit
qty:          0.006
price:        108365.2
orderStatus:  New
timeInForce:  PostOnly
stopLoss:     109127.3
takeProfit:   106841
slTriggerBy:  MarkPrice
tpTriggerBy:  LastPrice
```

Every parameter is the one the design requires. `PostOnly` avoids taker fees.
`slTriggerBy=MarkPrice` prevents a single-exchange wick from stopping the
position out. `tpTriggerBy=LastPrice` lets a micro-spike fill the target. The
quantity is `0.006`, rounded down from `0.006458` to the instrument's
`qtyStep` of `0.001`.

The order was then cancelled and the account returned to flat.

## Refusals, verified live

| Condition | Result |
|---|---|
| `DRY_RUN=true`, `CONFIRM` | `DRY_RUN: confirmed but not submitted` |
| `DRY_RUN=false`, `HALT` file present | `refused: final risk re-check raised: kill switch is engaged (HALT)` |
| `--confirm yes` | `refused: human confirmation must be exactly "CONFIRM"` |
| plan changed after review | `refused: the plan changed after it was reviewed` |

## Two bugs this found

1. **`RunnerReport.tickets` was never incremented.** It was declared and
   defaulted to 0, so every session reported zero tickets even when it produced
   them. A working session looked like a dead one. Now counted in `_record`.

2. **The quantity was not rounded to the instrument step.** The first
   submission attempt was refused by the validator:

   ```
   qty: 0.006458396896732712242487862485 is not a multiple of qtyStep 0.001
   ```

   `ticket.round_to_step` now rounds **down**, because rounding up would exceed
   the risk budget and the budget is the constraint that must not be violated.
   The step is read from `/v5/market/instruments-info` rather than assumed,
   because it differs per symbol.

## What is still not proven

- **No position was ever opened.** The order rested unfilled and was cancelled,
  so the fill path, the management path and the reconcile-with-drift path are
  all still unexercised against a live position.
- **`management.py` has never managed a live position.** The 50% partial at 1:1
  and the fee-buffered breakeven are unit-tested only.
- **`reconcile` has still not seen real drift.** The account was flat at every
  check, so orphan and mismatch remain unit-test-only.
- **The staged checks are stubs in the CLI.** `session_check`, `bias_check`,
  `setup_check` and `risk_check` are passed as `lambda p: True` because the
  runner already performed those gates when it produced the ticket. That is
  defensible but it means `workflow.prepare` is not independently verifying
  them at submission time.
