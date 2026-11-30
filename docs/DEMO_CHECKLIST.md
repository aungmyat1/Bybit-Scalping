# Bybit Demo checklist - run log

Executed against `api-demo.bybit.com` on 2026-12-01. This is the first time the
checklist was run against a real demo account, and it found a blocker that no
unit test could have caught.

## Result

| Step | Command | Result | Evidence |
|---|---|---|---|
| 1 | Set `BYBIT_ENV=demo` | PASS | endpoint resolved to `api-demo.bybit.com` |
| 2 | `clock` | PASS | offset 189 ms, then 67-69 ms; recvWindow 5000 ms |
| 3 | `verify` | PASS | api, wallet, positions, orders, instrument, spot_instrument all `retCode=0` |
| 4 | `session --cycles 20` | PASS | 20 decisions, 0 faults, qualified, 0 tickets |
| 5 | `reconcile` | PASS | clean: 0 positions match, no drift |

Account: demo UID `557736168`, `readOnly=0`, permissions
`ContractTrade: [Order, Position]`, `Spot: [SpotTrade]`. No open positions and
no open orders at the time of the run, which is why reconcile is trivially
clean - it is a real check of the wiring, not yet a check of drift handling
against live state.

## The blocker this found

`verify` failed on every private call with `retCode=10003: API key is invalid`,
and the second configured key failed with `retCode=10004: Error sign`.

Two separate problems, both real:

1. **The RSA key does not exist on demo.** `bg8s...` is an RSA subaccount key
   for a different environment. Demo rejects it outright with 10003.
2. **The transport only spoke RSA.** The demo key `Cjzm...` is an HMAC key, and
   `transport.py` had no HMAC path at all - it always sent
   `X-BAPI-SIGN-TYPE: 2` and called the RSA signer. Every private call returned
   10004 regardless of whether the key was valid.

The second is the one that matters. The project shipped with a transport that
could not authenticate to the environment it defaults to. The unit tests did not
catch it because they never signed a real request; the readiness harness did not
catch it because it replays CSV bars and never touches the network.

## The fix

`transport.py` now selects the signing scheme from the credential that is
present:

- `BYBIT_API_SECRET` set -> HMAC-SHA256, `X-BAPI-SIGN-TYPE: 2`.
- `BYBIT_API_PRIVATE_KEY_PATH` set -> RSA, `X-BAPI-SIGN-TYPE: 2`.
- Both set -> raises. An ambiguous configuration must not silently pick one.
- Neither set -> raises.

`resolve_auth` makes the choice explicit and testable, and `hmac_signature` is a
module function so it can be checked against the documented construction
(`timestamp + api_key + recv_window + param_str`, hex digest) without a network
call.

## How to run it

```powershell
cd 'D:\Bybit Scalping'
# Load the demo credentials into this shell only.
Get-Content .env | ForEach-Object {
  if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') {
    Set-Item -Path "env:$($matches[1])" -Value $matches[2].Trim().Trim('"')
  }
}
$env:BYBIT_ENV = 'demo'
Remove-Item Env:BYBIT_API_PRIVATE_KEY_PATH -ErrorAction SilentlyContinue  # HMAC key

.\.venv\Scripts\python.exe -m bybit_ai_exec.cli clock
.\.venv\Scripts\python.exe -m bybit_ai_exec.cli verify
.\.venv\Scripts\python.exe -m bybit_ai_exec.cli session --bars data\BTCUSDT_15m_bars.csv --db demo_session.db --cycles 20
```

`Remove-Item Env:BYBIT_API_PRIVATE_KEY_PATH` is not cosmetic: with both
credentials present the transport refuses to start, by design.

## What is still not proven

- **Reconcile has not seen real drift.** The demo account was flat, so the
  orphan/phantom/mismatch paths were exercised only by unit tests. A real check
  needs an open position that the journal does not know about.
- **No ticket was produced**, so the CONFIRM gate has not been exercised
  end-to-end against the exchange. The session ran 20 cycles on historical bars
  and the rule offered nothing that cleared the cost gate.
- **The session used CSV bars, not the live feed.** `BybitBarSource` exists and
  is tested, but the checklist ran on the stored file so the result is
  reproducible.
