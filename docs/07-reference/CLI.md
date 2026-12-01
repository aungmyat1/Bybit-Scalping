# CLI reference

Source of truth: `src/bybit_ai_exec/cli.py` (argparse), `pyproject.toml` (`[project.scripts]`), `scripts/*.py`

The package installs one console entry point, `bybit-ai-exec`, mapped to `bybit_ai_exec.cli:main`. Equivalent: `python -m bybit_ai_exec.cli`.

Environment variables read by these commands are listed in [CONFIG_ENV.md](CONFIG_ENV.md). How the target account is resolved is described in [../02-architecture/ENVIRONMENT.md](../02-architecture/ENVIRONMENT.md).

## Order path: Demo only, literal CONFIRM

- The order path (`ticket --submit`, `confirm --submit`) is Demo-only. `orderpath.assert_demo_environment` refuses any resolved environment other than `demo`. `ticket` runs this check before any exchange call.
- Approval is the literal string `CONFIRM`, passed as `--confirm CONFIRM`. Any other value (including `confirm` or `Confirm`) is refused (`ticket.py`, `transport.py`, `workflow.py` each compare `== "CONFIRM"`).
- `--confirm CONFIRM` without `--submit` runs the gate only. It does not send an order.
- `--submit` additionally runs the order-path checks, the final risk checks and the workflow. With `DRY_RUN` true (the default) it still sends nothing.
- No command submits an order without `--confirm CONFIRM`. `session` never submits an order at all.

## Common behaviour

- Every command except `reconcile` prints a one-line banner first (`env=... endpoint=... auth=... uid=...XXXX key=...XXXX`). It calls `load_dotenv()`, which reads `./.env` from the current directory without overriding variables already set. If the environment cannot be resolved, the command prints `environment error: ...` and exits 2 without contacting the exchange. Exception: `confirm` does not print a banner (see below). `session --no-limits` also skips the banner.
- Uncaught `EndpointError` (bad `BYBIT_ENV`) and `EnvironmentError` are mapped to exit 2 in `main()`.
- Exit code convention across commands: 0 = success, 1 = ran but the result was negative (not qualified, drift, preflight failed, no ticket), 2 = refused or could not start (configuration, environment, exchange unreachable, gate refusal).
- A subcommand is required (`required=True`).

## Subcommands

| Command | Reads exchange | Can place an order | Handler |
|---|---|---|---|
| `clock` | yes (public time endpoint) | no | `_cmd_clock` in `cli.py`, `transport.BybitTransport.check_clock` |
| `verify` | yes (private reads and public instrument info) | no | `_cmd_verify` in `cli.py` |
| `session` | yes (unless `--no-limits`) | no | `_cmd_session`, `operate.run_session` |
| `reconcile` | no (files only) | no | `_cmd_reconcile`, `reconcile.py` |
| `confirm` | yes | yes, with `--confirm CONFIRM --submit` | `_cmd_confirm`, `ticket.py`, `submit.py`, `orderpath.py` |
| `preflight` | yes (private reads) | no (writes a local pass file) | `_cmd_preflight`, `preflight.py` |
| `ticket` | yes | yes, with `--confirm CONFIRM --submit` | `_cmd_ticket`, `plumbing.py`, `ticket.py`, `submit.py`, `orderpath.py` |

### clock

Checks the exchange clock offset. No flags.

- Prints `market_time=<json>` and `{"offset_ms": N}`.
- Exit: 0 on success; 2 if the environment cannot be resolved.

### verify

Read-only pre-flight check. No flags.

- Syncs the clock, then issues GET requests only: `/v5/user/query-api`, `/v5/account/wallet-balance` (UNIFIED), `/v5/position/list` (linear, USDT), `/v5/order/realtime` (linear, USDT), `/v5/market/instruments-info` (linear and spot BTCUSDT).
- Prints each result with keys `apikey`, `api_key`, `secret`, `signature`, `sign`, `rsapublickey`, `userid`, `uid`, `parentuid` replaced by `[REDACTED]`.
- A failing individual call is printed as `<name>_ERROR=...` and does not change the exit code.
- Exit: 0 once it reaches the end (even if individual calls errored); 2 if the environment cannot be resolved.
- Note: `verify` does not read `Limits`, so it does not require the limit variables.

### session

Runs one session against a pinned spec and a bar file. Produces decisions, tickets and alerts. Never submits an order.

| Flag | Default | Meaning |
|---|---|---|
| `--spec` | `specs/orf-btcusdt-m15-v1.json` | Strategy spec file; its SHA-256 is pinned for the session |
| `--bars` | required | Bar file (CSV) |
| `--db` | `trades.db` | Journal database |
| `--cycles` | `1` | Number of cycles |
| `--interval-minutes` | `15` | Minutes per cycle; also the step of the simulated clock when `--at` is used |
| `--equity` | none | Override equity. Without it, equity is read from the exchange; if `--no-limits` and no `--equity`, falls back to `10000` |
| `--risk-frac` | `0.005` | Risk fraction of equity per trade |
| `--no-limits` | off | Skip the account pin, size caps, banner and exchange reads (offline use only) |
| `--at` | none | Run at this UTC instant (ISO 8601; trailing `Z` accepted; naive times treated as UTC), for replaying bars |

- With limits enabled: loads `Limits.from_env()`, reads the account (UID and USDT equity) from the exchange, and passes a position reader to the session.
- Prints a JSON report: `session_id`, `decisions`, `tickets`, `faults`, `qualified`, `qualification_reason`, `account_uid`, `equity`, `limits_enforced`, `limits_sha256`.
- Exit: 0 if the session is qualified; 1 if not qualified; 2 on environment, spec, limits, account-read or session-start errors.

### reconcile

Compares a journal snapshot with an exchange snapshot. Never calls the exchange.

| Flag | Default | Meaning |
|---|---|---|
| `--journal` | required | JSON list of `{symbol, side, qty}` |
| `--exchange` | required | JSON list of `{symbol, side, qty}` |

- Prints a summary, each drift item and, if there is drift, an ordered flatten plan "for the owner to execute".
- Exit: 0 if clean; 1 if drift; 2 if a snapshot cannot be read.
- No banner and no environment resolution.

### confirm

Takes the most recent recorded ticket from a session database, builds a reviewed plan and gates it on `CONFIRM`.

| Flag | Default | Meaning |
|---|---|---|
| `--db` | required | Session database holding the ticket (joins `decisions` and `alerts`, latest `TICKET` row) |
| `--equity` | required | Equity used for sizing (a caller-supplied value, unlike `ticket`) |
| `--risk-frac` | `0.005` | Risk fraction |
| `--confirm` | none | Must be exactly `CONFIRM` to approve |
| `--submit` | off | Run the order-path checks and final risk checks and reach the workflow (still blocked by `DRY_RUN`) |

- Requires `Limits.from_env()` (all required limit variables).
- Reads `qtyStep` from the exchange; if that fails it prints a warning and continues without it.
- Without `--confirm`: prints the card and fingerprint, then "Not confirmed", exit 0.
- With `--confirm CONFIRM` and no `--submit`: runs the CONFIRM gate; prints `Submitted: <bool>` (false under `DRY_RUN`), exit 0.
- With `--submit`: reads the account, runs `order_path_checks` (demo lock, account pin, symbol allowlist, leverage, size and loss caps), builds the kill-switch, daily-loss and open-position checks, then calls `submit.submit`. Prints the result detail and `OrderLinkId`.
- Does not call `_print_banner()` and does not call `read_pass` (the preflight pass is not required here, unlike `ticket --submit`).
- Exit: 0 on success or "not confirmed"; 1 if the database has no recorded ticket; 2 on limits error, unreadable database, plan refusal, exchange unreachable or any refusal.

### preflight

The required first step of a session. Every check is reported, so one failure does not hide the others.

| Flag | Default | Meaning |
|---|---|---|
| `--symbol` | `BTCUSDT` | Symbol whose instrument info is checked |
| `--db` | `trades.db` | Journal read (read-only, immutable) to compare open positions |

- Reads: query-api, instrument info, positions and open orders. Opens the journal read-only. Does not place orders.
- On pass, writes the preflight pass file (`write_pass`; path from `BYBIT_PREFLIGHT_PASS_PATH`, default `.preflight-pass`) and prints `pass written: expires <utc>`. Nothing is written on failure.
- Checks (from `preflight.py`) include the demo environment, the UID pin, the clock offset, the kill-switch file, journal writability, journal vs exchange reconciliation and instrument info.
- Exit: 0 if all checks pass; 1 if any fails; 2 on limits, environment, exchange or journal-read errors.

### ticket

Builds a manual "plumbing" card (Stage 1 path: a real Demo order through the real gates with no strategy behind it) and gates it on `CONFIRM`.

| Flag | Default | Meaning |
|---|---|---|
| `--card` | required; choices: `plumbing` | Card type; only `plumbing` exists |
| `--symbol` | `BTCUSDT` | Linear perpetual symbol |
| `--side` | required; choices: `Buy`, `Sell` | Direction |
| `--entry` | required | Entry price |
| `--stop` | required | Stop price |
| `--target` | required | Target price |
| `--risk-frac` | `0.005` | Risk fraction |
| `--db` | `trades.db` | Journal the order is recorded in |
| `--confirm` | none | Must be exactly `CONFIRM` to approve |
| `--submit` | off | Run final risk checks and reach the workflow (still blocked by `DRY_RUN`) |

- There is deliberately no `--equity` flag: equity is always the live exchange balance.
- Order of operations: card check, banner, `Limits.from_env()`, resolve environment, demo lock (before any network call), read account and `qtyStep`, build and review the card (reason code `PLUMBING_REASON`, excluded from edge statistics).
- Without `--confirm`: prints card and fingerprint, "Not confirmed", exit 0.
- With `--confirm`: runs `order_path_checks` first (leverage fixed at 1), then, without `--submit`, the CONFIRM gate only.
- With `--confirm CONFIRM --submit`: additionally requires a current preflight pass (`read_pass`, bound to the limits hash and UID), reads closed trades for the day from the journal, runs the kill-switch, daily-loss and open-position checks, then `submit.submit`. Prints detail, `OrderLinkId` and the journal path.
- The plumbing path bypasses exactly one check, the cost-viability gate, and records that in the journal.
- Exit: 0 on success or "not confirmed"; 2 on any refusal or error (unknown card, limits, environment, demo lock, exchange, plan, order-path, missing/stale preflight pass, submit).

## Scripts

Run as `python scripts/<name>.py`. Descriptions come from each module docstring; "Writes" comes from the argparse defaults or path constants. Scripts that print only to the terminal are marked "stdout".

| Script | What it does | Writes |
|---|---|---|
| `fetch_bars.py` | Fetch BTCUSDT bars from Bybit and record their hash; raw response stored before parsing | `data/` (`--out`): bar CSV plus manifest |
| `fetch_funding.py` | Fetch funding-rate history for a linear perpetual (public, paginated) | `data/` (`--out`): funding CSV and `<SYMBOL>_funding_manifest.json` |
| `verify_data.py` | Verify bar datasets: gaps, duplicates, ordering, coverage; never repairs a file | `docs/evidence/DATASET.md` (`--out`) |
| `stop_distribution.py` | Measure the stop-size distribution on real BTCUSDT bars against the maker floor | `docs/evidence/STOP_DISTRIBUTION.md` (`--out`) |
| `backtest_trend.py` | Backtest B1 (H4 trend following), judged by the plan's gates | `docs/evidence/BACKTEST_TREND.md` (`--out`) |
| `b1_grid.py` | B1 parameter grid (entry x exit x EMA), every cell recorded in the trial ledger | `docs/evidence/B1_GRID.md` (`--out`) |
| `walk_forward.py` | Walk-forward evaluation of a rule on BTCUSDT bars (`--rule`, `--anchored`) | `docs/evidence/walk-forward/WALK_FORWARD.md` (`--out`) |
| `reality_check.py` | Multiple-testing correction (bootstrap, White-style) for a variant sweep | stdout; optional `--json` |
| `rule_harness.py` | Generic harness: run any deterministic rule against stored FX bars | stdout; optional `--json` |
| `calibrate_opening_range.py` | Calibrate the Opening Range Fade rule against stored FX bars (calibration, not a backtest claim) | stdout; optional `--json` |
| `calibrate_ema_pullback.py` | Calibrate the EMA Trend Pullback rule against stored FX bars (`--sweep`) | stdout; optional `--json` |
| `scalping_feasibility.py` | Pre-registered scalping feasibility test (`--register`, `--run`) | `specs/scalping-feasibility-v1.json` (register); `docs/04-strategies/SCALPING_CLOSURE.md` (run) |
| `measure_costs.py` | Record real fills and measure what they cost (`--fills` or `--from-exchange`); `--from-exchange` reads the Demo account | `docs/evidence/COSTS.md` (`--out`) |
| `conformance.py` | R2 conformance: re-derive every recorded ticket and compare; exit 0 only at 20+ tickets and 100% agreement | `docs/evidence/CONFORMANCE.md` (`--out`) |
| `readiness.py` | Readiness harness proving R1, R2 and R3 against real bars | `readiness.db` (`--db`); `docs/evidence/READINESS.generated.md` (`--out`) |
| `kill_drill.py` | Logic kill drill: discard the in-memory session, reopen the journal, reconcile | `docs/evidence/KILL_DRILL.md` (`--out`) |
| `process_kill_drill.py` | Real process kill of a child mid-session, restart, reconcile (`--live` reconciles against the Demo account) | `docs/evidence/PROCESS_KILL_DRILL.md` (`--out`) |
| `process_kill_drill_live.py` | Real kill drill with a live Demo position opened through the CONFIRM path | `drill_live.db` (`--db`); `docs/evidence/LIVE_KILL_DRILL.md` (`--out`) |
| `lifecycle_scenarios.py` | Order lifecycle scenarios for gate G1.2, run against Bybit Demo | evidence file and a JSON-lines log (see script) |
| `update_status.py` | Generate `docs/STATUS.md` from local files and the journal; never contacts the exchange or reads `.env` | `docs/STATUS.md` |
| `check_docs.py` | Check the docs tree for broken relative links and orphan documents (`--orphans`); read-only | none; exit 1 on any problem |
| `_kill_drill_child.py` | Child process terminated by `process_kill_drill.py`; not run directly | the journal passed with `--db` |
| `_live_kill_child.py` | Child process terminated by `process_kill_drill_live.py`; not run directly | the journal passed with `--db` |

Scripts that touch the exchange: `fetch_bars.py` and `fetch_funding.py` (public endpoints), `measure_costs.py --from-exchange`, `lifecycle_scenarios.py`, `process_kill_drill.py --live`, `process_kill_drill_live.py` and the kill-drill helpers. The last three call `load_dotenv()` and print the banner. `lifecycle_scenarios.py`, `process_kill_drill_live.py` and the live child can place Demo orders through the CONFIRM path; read their docstrings before running.

Last verified against code: 2026-12-02
