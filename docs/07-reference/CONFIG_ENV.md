# Environment variable reference

Source of truth: `src/bybit_ai_exec/environment.py`, `transport.py`, `limits.py`, `account.py`, `preflight.py`, `submit.py`, `alert.py`, `.env.example`

Every variable below is read from the process environment. Scripts in `scripts/` read no variables of their own; they call `bybit_ai_exec.environment.load_dotenv()` and `resolve_environment()` and so inherit the variables below. See also [../02-architecture/ENVIRONMENT.md](../02-architecture/ENVIRONMENT.md) and [../02-architecture/LIMITS_ENFORCEMENT.md](../02-architecture/LIMITS_ENFORCEMENT.md).

## Precedence and parsing rules

1. A variable already set in the process environment wins. `load_dotenv()` (`environment.py`) reads `./.env` from the current working directory and sets only names that are not already present in the environment. A stale line in the file therefore cannot override an explicit `$env:BYBIT_ENV = ...`.
2. `load_dotenv()` ignores blank lines, lines starting with `#`, and lines without `=`. Values are stripped and one layer of surrounding `"` or `'` is removed. Note: a variable that is present but empty counts as present, so an empty `NAME=` line in the shell blocks the file value.
3. `BYBIT_ENV` unset means `demo`. Accepted values (case-insensitive): `demo`, `testnet` (both resolve to `https://api-demo.bybit.com`); `mainnet`, `live`, `prod` (resolve to `https://api.bybit.com`). Any other value raises `EndpointError`, and the command exits 2.
4. Key and endpoint must agree: an API key starting with `demo` against the mainnet endpoint raises, and a key starting with `live` against the demo endpoint raises (both case-insensitive). Even if mainnet resolves, the order path refuses it: orders are Demo-only.
5. Signing scheme follows the credential that is present: `BYBIT_API_SECRET` gives HMAC; `BYBIT_API_PRIVATE_KEY_PATH` gives RSA. Both set, or neither set, raises.
6. The account pin is `BYBIT_EXPECTED_DEMO_UID`, falling back to `EXPECTED_DEMO_UID` when the first is unset or empty. If neither is set, `resolve_environment()` and `Limits.from_env()` both raise.
7. Limit variables (`Limits.from_env`, `limits.py`): empty or whitespace-only counts as unset. Required ones raise when unset; optional ones fall back to the default and are recorded as `default` in the limits `source`. Explicit values win over defaults. The limits are hashed (SHA-256) and the hash is logged.
8. Boolean `DRY_RUN` (T-F1): case-insensitive and whitespace-trimmed; `1`, `true`, `yes` mean true and `0`, `false`, `no` mean false. Any other value (`off`, `on`, a typo such as `ofl`) makes `Limits.from_env` raise `LimitsError` naming `DRY_RUN`, so every command that loads limits refuses. Unset or empty means true.

## Exchange connection and credentials

| Variable | Meaning | Default | Read in | Secret |
|---|---|---|---|---|
| `BYBIT_ENV` | Target environment (see rule 3) | `demo` (unset) | `transport.resolve_base_url` | no |
| `BYBIT_API_KEY` | Bybit API key. Required; its last four characters appear in the banner | none (raises if unset) | `transport.BybitTransport`, `environment.resolve_environment` | yes |
| `BYBIT_API_SECRET` | HMAC secret (Demo Trading keys) | none | `transport.resolve_auth` | yes |
| `BYBIT_API_PRIVATE_KEY_PATH` | Path to the RSA private key file (the key material stays in the file) | none | `transport.resolve_auth` | path is sensitive; the file is a secret |
| `BYBIT_RSA_SIGNER_PATH` | Path to an external RSA signer module; overrides the vendored `rsa_signer`. Used only with RSA auth. Raises if the path does not exist | unset (vendored signer) | `transport._signer` | no |
| `BYBIT_RECV_WINDOW` | Request `recvWindow` in milliseconds (integer) | `5000` | `transport.BybitTransport` | no |

## Account pin and limits

`limits.py` is the single source of truth for limits; `account.AccountLimits` is a projection of it.

| Variable | Meaning | Default | Required | Read in |
|---|---|---|---|---|
| `BYBIT_EXPECTED_DEMO_UID` | Expected account UID; checked against the exchange | none | yes | `environment.py`, `limits.py` |
| `EXPECTED_DEMO_UID` | Fallback name for the UID pin | none | no (fallback) | `environment.py`, `limits.py` |
| `ALLOWED_SYMBOLS` | Comma-separated symbol allowlist (upper-cased) | none | yes | `limits.py` |
| `MAX_ORDER_USDT` | Maximum order notional in USDT; must be positive | none | yes | `limits.py` |
| `MAX_ORDER_QTY_BTC` | Maximum order quantity; must be positive | none | yes | `limits.py` |
| `MAX_DAILY_LOSS_USDT` | Daily loss cap in USDT. The binding cap is the lower of this and `MAX_DAILY_LOSS_PCT` of equity | none | yes | `limits.py` |
| `DRY_RUN` | When true, nothing is submitted (see rule 8) | `true` | no | `limits.py` |
| `TICKET_MAX_AGE_SECONDS` | Ticket maximum age in whole seconds (T-T1b, D17: owner value 300). A plan is also refused at the next UTC H4 open after it was created, whichever is sooner. Unset, empty, zero, negative or non-integer makes `ticket --submit` and `confirm --submit` refuse before any exchange call; not read by other commands | none | yes, for `--submit` | `limits.py` (`ticket_max_age_from_env`), `ticket.py`, `submit.py` |
| `RISK_FRAC` | Risk per trade as a fraction of equity (must be below 1) | `0.005` | no | `limits.py` |
| `MAX_OPEN_POSITIONS` | Maximum simultaneous open positions | `1` | no | `limits.py` |
| `MAX_DAILY_LOSS_PCT` | Daily loss cap as a fraction of equity (must be below 1) | `0.03` | no | `limits.py` |
| `MAX_CONSECUTIVE_LOSSES` | Consecutive losses before a halt | `3` | no | `limits.py` |
| `MAX_CONSECUTIVE_VIOLATIONS` | Consecutive rule violations before a halt | `2` | no | `limits.py` |
| `MAX_TRADES` | Maximum trades | `10` | no | `limits.py` |
| `MAX_LEVERAGE` | Maximum leverage | `10` | no | `limits.py` |
| `LOSS_HALT_HOURS` | Length of the halt after the loss streak, in hours | `24` | no | `limits.py` |
| `MIN_STOP_FRAC` | Minimum stop distance as a fraction of price | `0.006` | no | `limits.py` |
| `MAX_COST_R` | Maximum cost in R | `0.15` | no | `limits.py` |

None of these is a secret except the UID pin, which is an account identifier: it is masked to its last four characters in the banner. Integer limits must be at least 1; decimal limits other than the two fractions must be positive.

## Files and paths

| Variable | Meaning | Default | Read in | Secret |
|---|---|---|---|---|
| `BYBIT_KILL_SWITCH_PATH` | Path of the kill-switch file; trading is refused while it exists (existence only, content ignored) | `HALT` (also used if the value is empty) | `submit.kill_switch_path`; `preflight` via the CLI | no |
| `BYBIT_PREFLIGHT_PASS_PATH` | Path of the preflight pass file written by `preflight` and required by `ticket --submit` | `.preflight-pass` | `preflight.pass_path` | no |

## Alerts

| Variable | Meaning | Default | Read in | Secret |
|---|---|---|---|---|
| `TELEGRAM_BOT_TOKEN` | Telegram bot token for alerts; alerts are silently dropped when not configured | empty | `alert.TelegramSink` | yes |
| `TELEGRAM_CHAT_ID` | Telegram chat id for alerts | empty | `alert.TelegramSink` | no (sensitive) |

## Cross-check with `.env.example`

`.env.example` lists: `BYBIT_API_KEY`, `BYBIT_API_PRIVATE_KEY_PATH`, `BYBIT_RECV_WINDOW=5000`, `BYBIT_JOURNAL_PATH=trades.db`, `BYBIT_KILL_SWITCH_PATH=HALT`, `TICKET_MAX_AGE_SECONDS=300`.

- `BYBIT_JOURNAL_PATH` is in `.env.example` but is not read anywhere in `src/` or `scripts/`. Journal locations come from the `--db` flags (default `trades.db`; the `Journal` constructor also defaults to `trades.db`). Setting it has no effect.
- `.env.example` says secrets live outside the repo and are loaded by VS Code (`python.envFile`); the code additionally loads `./.env` from the working directory via `load_dotenv()`.
- Not in `.env.example` but required to run any command that resolves the environment or limits: `BYBIT_EXPECTED_DEMO_UID`, `ALLOWED_SYMBOLS`, `MAX_ORDER_USDT`, `MAX_ORDER_QTY_BTC`, `MAX_DAILY_LOSS_USDT`.
- Not in `.env.example`: `BYBIT_ENV`, `BYBIT_API_SECRET`, `BYBIT_RSA_SIGNER_PATH`, `BYBIT_PREFLIGHT_PASS_PATH`, `DRY_RUN`, the optional limit variables, and the two Telegram variables.
- `.env.example` shows only the RSA variable. HMAC (`BYBIT_API_SECRET`) is the scheme Bybit Demo Trading keys use, per the `transport.py` docstring.

## Which commands need what

| Command | Needs |
|---|---|
| `clock`, `verify` | `BYBIT_API_KEY`, one signing credential, `BYBIT_EXPECTED_DEMO_UID` (via `resolve_environment`); no limits |
| `session` | as above plus all required limit variables, unless `--no-limits` |
| `reconcile` | none |
| `confirm`, `preflight`, `ticket` | all of the above plus the required limit variables |

Last verified against code: 2026-12-02
