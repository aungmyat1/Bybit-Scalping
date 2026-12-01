# Runbook

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-5.

The operations this project needs, in the order an operator needs them. Every
command prints the resolved target account first; if the banner is not what you
expect, stop.

## 0. Before anything

```
cd 'D:\Bybit Scalping'
.\.venv\Scripts\python.exe -m bybit_ai_exec.cli clock
```

The banner must read `env=demo`. If it reads `env=mainnet`, `BYBIT_ENV` is set
somewhere you did not intend. See [ENVIRONMENT.md](./ENVIRONMENT.md).

## 1. Start a session

```
.\.venv\Scripts\python.exe -m bybit_ai_exec.cli session `
    --bars data\BTCUSDT_15m_bars.csv `
    --db demo_session.db `
    --cycles 20
```

A session produces tickets and alerts. It never submits an order. Exit code 0
means the session qualified; 1 means it recorded a fault; 2 means it refused to
start.

## 2. Confirm a ticket

A ticket is not an order. Review the printed card — symbol, side, quantity,
entry, stop, target, notional, and the cost in R — then:

```
.\.venv\Scripts\python.exe -m bybit_ai_exec.cli confirm `
    --db demo_session.db --equity 984.39 --confirm CONFIRM
```

Without `--submit` this only records the decision. With `--submit` it runs the
three final risk checks and reaches the workflow, which is still blocked by
`DRY_RUN` unless that is explicitly disabled.

## 3. Stop trading immediately

Create the kill-switch file. Its **existence** is the halt; its content is
irrelevant, so an empty file works and a truncated write cannot re-enable
trading.

```
New-Item -ItemType File -Path HALT -Force
```

Every submission path checks it at submission time, not at session start. Remove
the file to resume.

## 4. Flatten a position

Reconciliation produces a plan; the owner executes it. Nothing here flattens
automatically, because an automatic flatten that misfires is worse than a stale
position.

```
.\.venv\Scripts\python.exe -m bybit_ai_exec.cli reconcile `
    --journal journal_snapshot.json --exchange exchange_snapshot.json
```

The plan is ordered: **cancel resting orders first, then close the position.** A
resting stop left behind can re-open exposure after the close, which is how a
flatten turns into a new position in the opposite direction.

## 5. Recover after a crash

```
.\.venv\Scripts\python.exe scripts\kill_drill.py --live
```

This reads the real account and reconciles it against an empty journal. A
position on the exchange with no local record is an **orphan** — the dangerous
case, because it is unmanaged. The drill prints the flatten plan for it.

The expected result on a flat account is `clean: 0 position(s) match`. A
non-zero exit means there is drift to resolve before the next session.

## 6. Rotate a key

1. Create the new key on Bybit with the same permissions (read + trade, no
   withdrawal).
2. Put it in `.env` as `BYBIT_API_KEY` / `BYBIT_API_SECRET`.
3. Run `clock` and confirm the banner shows the new key's last four characters
   and the expected UID.
4. Run `verify` and confirm every read succeeds.
5. Revoke the old key on Bybit.

`.env` is gitignored. Never commit it, never paste a key into a ticket, a log, or
a commit message.

## 7. What to check when something is wrong

| Symptom | First check |
|---|---|
| `retCode=10004` on every private call | signing scheme: HMAC key with `BYBIT_API_SECRET`, RSA with `BYBIT_API_PRIVATE_KEY_PATH`, never both |
| `retCode=10002` timestamp | `clock`; the offset is measured and applied, so a persistent failure means the local clock is jumping |
| `environment error: BYBIT_API_KEY is not set` | `.env` is missing or in the wrong directory |
| `a demo API key is configured against the mainnet endpoint` | `BYBIT_ENV` is set to mainnet somewhere |
| Session exits 1 | read the fault line; a fault resets the R1 streak |
| Every ticket blocked `COST_TOO_HIGH` | the stop is below the cost floor; see [COST_REALITY.md](./COST_REALITY.md) |
| Every ticket blocked `RISK_LIMIT` | the size caps disagree, or the risk budget is smaller than one exchange step |

## 8. What this runbook does not cover

- **Mainnet.** Stage 1 is demo-only until gate G1.6.
- **Automatic recovery.** Every recovery step is a command the owner runs.
- **Funding and transfers.** Not implemented, by design.
