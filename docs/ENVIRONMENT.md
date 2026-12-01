# Environment truth table

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-02 and defect D1.

The defect this document closes: three files disagreed about which endpoint a
command reaches. The README said mainnet-only with "no testnet/demo
configuration". READINESS said the resolver defaults to demo. OBJECTIVE pinned a
UID through `BYBIT_EXPECTED_DEMO_UID`. Which account a command touches must never
be ambiguous, because the failure mode is trading someone else's money.

The code is `src/bybit_ai_exec/environment.py`. This document is generated from
`truth_table()` in that module, and a test asserts the resolver agrees with every
row, so the table and the code cannot drift.

## 1. Endpoint resolution

| `BYBIT_ENV` | Endpoint | Why |
|---|---|---|
| unset | `https://api-demo.bybit.com` | the default must never reach mainnet |
| `demo` | `https://api-demo.bybit.com` | explicit demo |
| `testnet` | `https://api-demo.bybit.com` | Bybit's demo endpoint is the testnet |
| `mainnet` | `https://api.bybit.com` | must be asked for by name |
| `live` | `https://api.bybit.com` | alias |
| `prod` | `https://api.bybit.com` | alias |
| anything else | — | raises; a typo must not decide |

## 2. The banner

Every command prints the resolved target before it does anything:

```
env=demo endpoint=https://api-demo.bybit.com auth=hmac uid=557736168 key=...nkXm
```

The UID is shown in full because it is the identity being verified. The key is
shown by its last four characters only — a banner that prints the key is a banner
that leaks it into a terminal scrollback.

A command that cannot resolve its environment prints the reason and exits 2
without contacting the exchange.

## 3. Refusals

| Condition | Result |
|---|---|
| `BYBIT_API_KEY` missing | raises |
| both `BYBIT_API_SECRET` and `BYBIT_API_PRIVATE_KEY_PATH` set | raises; an ambiguous configuration must not pick a scheme |
| neither signing credential set | raises |
| demo key against mainnet | raises |
| live key against demo | raises |
| `BYBIT_EXPECTED_DEMO_UID` missing | raises; no identity pin, nothing to verify against |

The live-key-against-demo case is worth naming: Bybit answers it with an
unhelpful auth error, so catching it locally is the difference between "wrong
key for this endpoint" and "retCode 10004".

## 4. `.env` loading

The CLI loads `.env` from the working directory before resolving. Precedence is
deliberate: **a variable already present in the environment wins.** An explicit
`$env:BYBIT_ENV = "mainnet"` must not be silently overridden by a stale line in a
file, because that is the direction that reaches the wrong account.

## 5. What this does not do

It does not verify that the key belongs to the pinned UID. That is
`account.verify_account`, which reads `/v5/user/query-api` and compares. The
environment resolver answers "which endpoint and which declared account"; the
account guard answers "is this actually that account".

Both are required. The resolver alone would let a correct-looking configuration
reach the wrong account; the guard alone would let a demo key reach mainnet and
fail with a confusing error.
