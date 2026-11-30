# Account guards

Source: the `bybit_connector` configuration in the MT5 research tree
(`C:\Users\aungp\AppData\Roaming\MetaQuotes\Terminal\9BB124B7D418C7FB69DF2865535BA9BF\bybit_connector\.env`).
That project pinned the account identity and declared order-size caps. This
project had none of them, which meant a session could run against the wrong
account, on an unlisted symbol, at an unbounded size.

## What was adopted

| Variable | Value | What it stops |
|---|---|---|
| `BYBIT_EXPECTED_DEMO_UID` | `557736168` | trading the wrong account |
| `ALLOWED_SYMBOLS` | `BTCUSDT,ETHUSDT,SOLUSDT` | trading an unlisted symbol |
| `MAX_ORDER_USDT` | `500` | an oversized notional |
| `MAX_ORDER_QTY_BTC` | `0.001` | an oversized quantity |
| `MAX_OPEN_POSITIONS` | `3` | stacking positions |
| `MAX_DAILY_LOSS_USDT` | `100.0` | a losing day |
| `DRY_RUN` | `true` | accidental live execution |

`account.py` reads them with `AccountLimits.from_env()`. Every one is required:
a missing cap is indistinguishable from an infinite one, so the module refuses
to start rather than defaulting.

## How they are enforced

- **Identity** is checked against the exchange before the session opens. A
  mismatch raises; there is no safe way to continue, because every subsequent
  risk decision would be computed against the wrong equity.
- **Symbol** is checked against the pinned spec's symbol before the session
  opens.
- **Size** is checked per ticket, after the exposure gate. The quantity is
  derived from the risk budget and the stop distance, so the caps cannot be
  bypassed by passing a quantity directly.
- **Equity** is read from the exchange, not defaulted. A default equity is a
  guess about how much money is at risk, and every sizing decision inherits it.

Verified against the live demo account:

```
wrong UID pin   -> "account mismatch: expected UID 999999999, exchange reports
                    557736168; refusing to trade the wrong account"  exit 2
unlisted symbol -> "BTCUSDT is not in ALLOWED_SYMBOLS (ETHUSDT, SOLUSDT)" exit 2
correct config  -> 20 decisions, 0 faults, qualified, uid 557736168,
                   equity 984.388855, limits_enforced true
```

## The finding: the two size caps disagree

Adopting the caps exposed a real inconsistency in the source configuration.

At BTC 93,000:

- `MAX_ORDER_QTY_BTC = 0.001` implies a **93 USDT** notional cap.
- `MAX_ORDER_USDT = 500` implies **0.0054 BTC**.

The quantity cap is **5.4x tighter** than the notional cap. The notional cap is
therefore decorative: it can never bind while the quantity cap is in force.

Worse, both are far below what the risk model wants to trade. At the demo
account's real equity of 984.39 USDT with 0.5% risk and a 650-point stop, the
risk-correct order is 0.0076 BTC / 704 USDT - **7.6x the quantity cap and 1.4x
the notional cap**. Every ticket would be blocked by `RISK_LIMIT`, and the
block would look like a strategy problem rather than a configuration one.

`account.effective_max_notional()` now reports which cap binds and the ratio
between them, so the disagreement is visible instead of being discovered one
blocked ticket at a time.

### What to change

The caps were written for a different account size. Two coherent options:

1. **Keep the caps, raise the risk per trade.** At 984 USDT equity the caps
   allow roughly 0.001 BTC = 93 USDT notional. With a 650-point stop that is
   0.65 USDT of risk, or 0.066% of equity. That is a very small trade, but it
   is internally consistent.
2. **Keep the risk model, raise the caps.** 0.5% of 984 USDT over a 650-point
   stop needs 704 USDT notional. `MAX_ORDER_USDT` would need to be at least
   750 and `MAX_ORDER_QTY_BTC` at least 0.008.

This is an owner decision, not a code decision, so the caps are left as
configured and the inconsistency is documented. The guard does its job either
way: it refuses the order rather than silently placing a size nobody chose.

## What is still not enforced

- **`MAX_DAILY_LOSS_USDT` is not wired into the session loop.** `guard.py`
  enforces a daily loss cap in R, and `daily_loss_limit_r()` converts the USDT
  cap into R, but nothing calls it yet. The conversion is tested; the wiring is
  not done.
- **`MAX_OPEN_POSITIONS` is not wired into the session loop.** `check_open_positions`
  is tested but the runner does not call it, because the runner does not read
  the exchange's open-position count.
- **`DRY_RUN` is read but not enforced.** The session path never submits an
  order, so `DRY_RUN` is currently redundant with the CONFIRM gate. It becomes
  load-bearing only when a submission path is added.
