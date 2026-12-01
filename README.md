# Bybit AI Exec

Bybit V5 toolkit for an AI subaccount, **demo by default**. It ships with a read-only verification CLI and a guarded order workflow. No orders are sent during verify, tests, or setup. The order path is separate and requires the workflow's ordered gates plus an exact human CONFIRM.

> **Status: demo-ready plumbing. Live is NOT authorized. No strategy is approved.**
>
> Stage 1 (the trade foundation) is ready for supervised trading on Bybit
> **Demo** with no strategy attached. Nothing here authorizes mainnet trading.
> The order path refuses any environment that is not demo, and
> `bybit-ai-exec preflight` must exit 0 before a session starts.
>
> Stage 2 (the strategy method) has produced one clear negative - the scalping
> family was retired on a pre-registered test - and one positive measurement
> (B1 trend following) that fails its deflation gate on all three symbols. Neither is adoptable.
>
> **Aim: net profit, Demo first.** Documentation index: [docs/README.md](docs/README.md);
> objective: [docs/01-charter/OBJECTIVE.md](docs/01-charter/OBJECTIVE.md); roles: [docs/01-charter/ROLES.md](docs/01-charter/ROLES.md).
> See [docs/04-strategies/METHOD_DECISION.md](docs/04-strategies/METHOD_DECISION.md).

## Setup

Python 3.10 or newer is required. From this directory:

    py -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -e ".[test]"
    Copy-Item .env.example .env

Set `BYBIT_API_KEY` plus exactly one signing credential ? `BYBIT_API_SECRET` for HMAC or `BYBIT_API_PRIVATE_KEY_PATH` for RSA ? in the process environment or an untracked `.env`, which the CLI loads automatically. Setting both or neither raises. Set `BYBIT_RSA_SIGNER_PATH` only if the supplied signer is not at `~/.copilot/skills/bybit-trading/rsa_signer.py`. The application does not print key material.

### Which account a command touches

`BYBIT_ENV` decides the endpoint, and **unset means demo**. Every command prints the resolved target before doing anything:

```
env=demo endpoint=https://api-demo.bybit.com auth=hmac uid=...6168 key=...nkXm
```

| `BYBIT_ENV` | Endpoint | Note |
|---|---|---|
| unset | `https://api-demo.bybit.com` | the default must never reach mainnet |
| `demo`, `testnet` | `https://api-demo.bybit.com` | |
| `mainnet`, `live`, `prod` | `https://api.bybit.com` | must be asked for by name |
| anything else | ? | raises; a typo must not decide |

A demo key against mainnet raises, and so does a live key against demo. `BYBIT_EXPECTED_DEMO_UID` is required: without an identity pin there is nothing to verify the account against. See [docs/02-architecture/ENVIRONMENT.md](docs/02-architecture/ENVIRONMENT.md).

## CLI

    bybit-ai-exec preflight          # required first step of every session
    bybit-ai-exec clock
    bybit-ai-exec verify
    bybit-ai-exec ticket --card plumbing --side Buy --entry 61100 --stop 60500 --target 62300
    python -m pytest tests -q

`preflight` exits non-zero unless nine conditions hold: demo environment, UID
matches the pin, clock offset within tolerance, the key cannot withdraw or
transfer, `HALT` is absent, the journal is writable, the limits hash prints, no
orphan or phantom positions, and the BTCUSDT instrument filters load. See
[docs/05-operations/RUNBOOK.md](docs/05-operations/RUNBOOK.md).

`ticket --card plumbing` is the Stage 1 manual path: a real order through the
real gates with no strategy behind it. It sizes from the stop distance, defaults
to PostOnly, requires the literal `CONFIRM`, and is demo-only. It bypasses
exactly one gate - cost viability - and records that bypass in the journal. See
[docs/evidence/PLUMBING_EVIDENCE.md](docs/evidence/PLUMBING_EVIDENCE.md).

verify checks clock, API-key identity, unified wallet balance, linear positions, open orders, and BTCUSDT linear and spot instrument filters using GET requests only. Its JSON lines contain endpoint response bodies with account identifiers and signing material redacted. Wallet endpoint access may vary with key permissions.

## Risk limits

Every limit is declared once, in `src/bybit_ai_exec/limits.py`. Nothing else defines one; a test asserts that. The instance carries a SHA-256 that is logged at every session open, so a session record can be tied to the exact configuration in force.

| Guard | Default | Note |
|---|---:|---|
| Risk per trade | 0.5% of equity | `RISK_FRAC` |
| Daily realized loss | lower of `MAX_DAILY_LOSS_USDT` and 3% of equity | a fixed USDT cap is a different fraction at every balance |
| Open positions | 1 | `MAX_OPEN_POSITIONS` |
| Leverage | 10x maximum, isolated only | `MAX_LEVERAGE` |
| Consecutive losses | 3, then halt for 24 hours | `MAX_CONSECUTIVE_LOSSES` |
| Consecutive guard violations | 2, then halt | `MAX_CONSECUTIVE_VIOLATIONS` |
| Trades per session | 10, then halt | `MAX_TRADES` |
| Notional warning | Above 20% of equity | `validate.py` |
| Notional rejection | Above 100% of equity | `validate.py` |

Where the two former risk modules disagreed, the default is the **stricter** of the pair. An explicit environment value wins, because the owner's declaration is a decision and a default is not.

Position size is based on stop distance and rounded down to the quantity step. If the venue's minimum quantity exceeds the risk budget, sizing fails. A kill switch is a sentinel file whose existence halts operation. Leverage changes margin requirements, not risk per trade.

## Workflow and scope

The seven stages are session window, higher-timeframe bias, setup confirmation, risk sizing, execution confirmation, management, and journal. Session, market-structure, strategy-validator, final risk, and margin checks must be provided or verified; failures stop the workflow. The local confirmation card is produced before instrument/ticker validation; after exact human confirmation, the workflow validates live venue filters and reruns kill-switch, daily-loss, and open-position checks before submission.

Derivative orders attach TP and SL with tpslMode=Full and PostOnly limit semantics. Bybit documents TP/SL on spot limit orders too; the spot payload uses category, symbol, side, orderType, qty, price, timeInForce, orderLinkId, takeProfit, stopLoss, tpOrderType, and slOrderType. The TP/SL-specific fields are takeProfit, stopLoss, tpOrderType=Market, and slOrderType=Market; tpslMode and tp/sl trigger-by fields are omitted. The separate spot conditional TP/SL example uses triggerPrice and orderFilter=tpslOrder; that is a different order type. See the [Bybit place-order documentation](https://bybit-exchange.github.io/docs/v5/order/create-order). No live order was used to verify acceptance.

Each order plan receives a deterministic, unique orderLinkId suitable for retry reconciliation. The order-link lookup queries realtime orders by that ID, and successful create acknowledgements are persisted with the journal row. The journal stores trade facts and computed metrics in SQLite. It never records keys, signatures, or raw exchange replies.

| Capability | Status | Boundary |
|---|---|---|
| Market data and instrument checks | Works | Public GET |
| API identity / positions / open orders | Works when permitted | Private GET |
| Unified wallet balance | Read-only endpoint succeeded in live check | Permission listing showed Wallet empty; access may vary |
| Funding balances and transfers | Unsupported / permission blocked | Never inferred from unified wallet response |
| Order create | Implemented behind workflow gates | No live order submitted |
| Cancel one order | Implemented by exact orderLinkId | No cancel-all path |
| Close position | Confirmed reduceOnly market order; optional journal close reconciles filled avgPrice and P&L | No live close submitted |
| Leverage | Caller-invoked set with 10x ceiling | No automatic leverage increase |
| Isolated margin | Caller-invoked switch and read verification | Switch-isolated may be unsupported for UTA2.0 |
| Transfers, withdrawals, main account | Not supported | Not implemented |

Not covered: live authorization to trade, the Demo connector's ticket gates, and Wallet-dependent functions such as funding reads, transfers, or withdrawals. No trade is authorized by this repository or by a successful read-only verification.

Bybit V5 states: “Spot Limit order supports take profit, stop loss or limit take profit, limit stop loss when creating an order.” The spot guard therefore rejects tpslMode but permits inline spot TP/SL. Derivatives margin verification checks position data and account-level margin mode because Bybit marks position tradeMode deprecated in UTA2.0. Switch-isolated is caller invoked; Bybit documents it as unsupported for UTA2.0. See [position info](https://bybit-exchange.github.io/docs/v5/position), [account modes](https://bybit-exchange.github.io/docs/v5/acct-mode), and [switch cross/isolated](https://bybit-exchange.github.io/docs/v5/abandon/cross-isolate).

For UTA2.0 (unifiedMarginStatus 5 or higher), set_isolated skips the unsupported switch-isolated call, sets leverage, and then verifies the current margin mode. This does not convert a cross/regular account to isolated; verification fails closed unless the account mode is already isolated.

When close_position receives both a journal and exactly one of trade_id or journal_order_link_id, it requires the close quantity to match the open journal trade, confirms a filled average price using the order response or realtime lookup, computes realized P&L, and closes the journal row. If reconciliation or journal persistence fails after exchange acceptance, the error includes the close orderLinkId.
