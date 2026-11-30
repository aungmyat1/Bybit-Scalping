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

## Session-level caps, now wired

`MAX_DAILY_LOSS_USDT` and `MAX_OPEN_POSITIONS` are session-level, not
per-ticket, so they cannot live in the exposure or size gates. They are
enforced by `operate.make_session_guard`, which the runner calls once per cycle
before any symbol is scanned. A halted session records one blocked decision per
symbol rather than scanning and discarding, so the halt is visible in the
journal instead of looking like a quiet market.

Two bugs were found while wiring them, both in the conversion rather than the
guard:

1. **`daily_loss_limit_r` understated the cap by the risk fraction.** It
   returned `max_daily_loss_usdt / equity`, which is a fraction of *equity*, not
   a number of R. One R is `risk_frac` of equity, so the correct conversion is
   `(max_daily_loss_usdt / equity) / risk_frac`. A 100 USDT cap on 1,000 equity
   at 1% risk is 10R, not 0.1R. The original version would have halted after a
   single small loss.
2. **The open-position cap abused `max_trades`.** It passed
   `max_trades = max_open_positions - open_count`, which conflates a count of
   *closed trades* with a count of *open positions*. At the cap the difference
   is zero, so `max(1, 0)` allowed one more trade. Replaced with an explicit
   `HaltReason.MAX_POSITIONS`, added to the guard's closed vocabulary.

## The daily cap is effectively no cap

At the demo account's real equity of 984.39 USDT:

| Risk per trade | One R | 100 USDT cap in R |
|---|---|---|
| 0.5% | 4.92 USDT | **20.3R** |
| 1.0% | 9.84 USDT | **10.2R** |

A 20R daily loss cap cannot bind in practice: the consecutive-violation cap
(2) and the trade cap (10) both halt the session long before 20R is reached.
The cap is 10.16% of equity, which is a large number expressed as a percentage
and a meaningless one expressed in R.

For demo testing a cap of 20-30 USDT (2-3% of equity, or 4-6R at 0.5% risk)
would actually bind. This is an owner decision, so the value is left as
configured.

## What is still not enforced

- **`DRY_RUN` is read but not enforced.** The session path never submits an
  order, so `DRY_RUN` is currently redundant with the CONFIRM gate. It becomes
  load-bearing only when a submission path is added.
- **The open-position count is now read live.** `operate.make_position_reader`
  queries `/v5/position/list` each cycle and counts rows with `size > 0`. A read
  failure raises rather than returning 0, because returning 0 would report "no
  positions" when the truth is unknown and the cap would then permit a position
  that may already exist. The runner maps the raise to a `risk_check_error`
  fault and halts.

## The clock-offset bug this uncovered

Wiring the live position reader exposed a defect that had been silently
degrading every private call.

`check_clock()` measured the server offset and reported it, but **nothing
applied it**. The signature timestamp was built from the raw local clock, so a
drifting machine failed private calls with:

```
retCode=10002: invalid request, please check your server timestamp or
recv_window param: req_timestamp[1796071157394],
server_timestamp[1796071164525], recv_window[5000]
```

That is a 7.1-second drift against a 5-second recvWindow. The failure was
intermittent, which is the worst kind: `clock` reported a healthy 67-82 ms
offset while `verify` and `session` failed on whichever call happened to land
after a drift spike.

The fix is `sync_clock()`, which measures the offset and stores it, and
`_timestamp()`, which adds it to every signed request. The CLI calls
`sync_clock()` before any private request. After the fix all three private
endpoints succeed on the first attempt.

This is the second defect of the same shape found by running against the real
account: the code measured something correctly and then did not use the
measurement. The first was the RSA-only transport that could not sign with the
HMAC demo key.
