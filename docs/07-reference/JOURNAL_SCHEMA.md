# Journal schema

Source of truth: `src/bybit_ai_exec/journal.py`, `session.py`, `scan.py`, `alert.py`, `preflight.py` (probe table)

All stores default to the same SQLite file, `trades.db` (relative to the working directory), so one file holds the tables below. Each class creates its own tables with `CREATE TABLE IF NOT EXISTS` on construction. No code sets a journal mode, foreign keys or any other PRAGMA; there are no foreign keys, `session_id` is joined by value only.

**The journal is mutable, not append-only.** `trades` rows are updated in place when a trade closes; `sessions` rows are updated when a session closes; `alerts.delivered` is flipped after delivery. Only `decisions`, `blocks` and `watch_items` are insert-only in code. Nothing in the code deletes rows except the preflight probe. For an append-only, hashable research record see [TRIAL_LEDGER.md](../03-methodology/TRIAL_LEDGER.md), which is a JSON Lines file, not part of this database.

## trades (`journal.py`, class `Journal`)

| Column | Type | Constraint | Notes |
|---|---|---|---|
| id | INTEGER | PRIMARY KEY | rowid alias; returned by `open_trade` |
| opened_utc | TEXT | NOT NULL | ISO 8601 UTC, `datetime.now(timezone.utc).isoformat()` at insert |
| closed_utc | TEXT | NULL until closed | ISO 8601 UTC, set by `close_trade` |
| symbol | TEXT | NOT NULL | |
| category | TEXT | NOT NULL | not validated in `journal.py` |
| side | TEXT | NOT NULL | `Buy` / `Sell` as passed by the caller (not validated here) |
| qty | TEXT | NOT NULL | `str(Decimal)`; stored as text to keep exact decimals |
| entry | TEXT | NOT NULL | text decimal; the planned entry price, not a fill price |
| exit | TEXT | NULL | text decimal; set at close |
| stop | TEXT | NOT NULL | text decimal |
| target | TEXT | NOT NULL | text decimal |
| risk_usd | REAL | NOT NULL | `qty * abs(entry - stop)`, computed in `workflow.py` |
| r_multiple | REAL | NULL | set at close as `pnl_usd / risk_usd`; NULL when `risk_usd` is 0 |
| pnl_usd | REAL | NULL | set at close |
| reason | TEXT | NULL | free text; overwritten at close |
| mistake_tag | TEXT | NULL | free text; set at close (empty string if none) |
| notes | TEXT | NULL | free text; overwritten at close |
| order_link_id | TEXT | UNIQUE (inline, new databases) | exchange `orderLinkId` of the entry order; see indexes |
| mae_r | REAL | NULL | max adverse excursion in R; only written if the caller passes it at close |
| mfe_r | REAL | NULL | max favourable excursion in R; same |
| fee_usd | REAL | NULL | added by migration; realised fee, only if passed at close |
| slippage_usd | REAL | NULL | added by migration; same |
| funding_usd | REAL | NULL | added by migration; same |

The original `CREATE TABLE` lists the first 20 columns (through `mfe_r`). `fee_usd`, `slippage_usd` and `funding_usd` are added by `ALTER TABLE ... ADD COLUMN` at startup if missing; `order_link_id`, `mae_r` and `mfe_r` are also re-added by the same migration for databases created before they existed. Column order therefore differs between new and migrated databases; read columns by name.

### Indexes

| Index | Definition | Purpose |
|---|---|---|
| `idx_trades_order_link_id` | `CREATE UNIQUE INDEX IF NOT EXISTS ... ON trades(order_link_id) WHERE order_link_id IS NOT NULL` | One journal row per order link id; a second `open_trade` with the same id raises `sqlite3.IntegrityError`. Partial, so several rows may have NULL `order_link_id`. |
| inline `UNIQUE` on `order_link_id` | present only in databases created from the current `SCHEMA` | Same rule, as an automatic index. `ALTER TABLE ADD COLUMN` cannot add UNIQUE, which is why the explicit partial index exists for migrated databases. New databases therefore carry both. |

### Trade lifecycle

The journal has no status column. State is derived from `closed_utc`:

| State | Condition | Entered by |
|---|---|---|
| open | `closed_utc IS NULL` | `Journal.open_trade`, called from `workflow.py` only after the exchange accepted the entry order (a missing journal there is a refusal, an insert failure raises `WorkflowError` asking for reconciliation of the `orderLinkId`) |
| closed | `closed_utc IS NOT NULL` | `Journal.close_trade`, called from `transport.py` `close_position_confirmed` after a confirmed full fill of the reduce-only close order |

There is no cancelled, rejected or partial state. An order that never filled is still journalled as open at `open_trade` time, because the row is written on acceptance, not on fill. `entry` is the plan price; `exit` is the confirmed average fill price of the close. `close_trade` on a row that is already closed (or missing) raises `ValueError("open trade not found")`, so a close is applied at most once.

### Operations that write

| Operation | SQL | Effect |
|---|---|---|
| `Journal.open_trade` | INSERT | New open row. Writes only opened_utc, symbol, category, side, qty, entry, stop, target, risk_usd, reason, notes, order_link_id. |
| `Journal.close_trade` | UPDATE `WHERE id=?` (after a SELECT `AND closed_utc IS NULL`) | Sets closed_utc, exit, pnl_usd, r_multiple, reason, mistake_tag, notes, mae_r, mfe_r, fee_usd, slippage_usd, funding_usd. `reason`, `mistake_tag` and `notes` overwrite the values from `open_trade`, and an omitted cost or excursion argument is written as NULL. `transport.py` currently passes only exit, pnl_usd, reason and mistake_tag, so `mae_r`, `mfe_r`, `fee_usd`, `slippage_usd`, `funding_usd` are NULL for trades closed that way. |
| `Journal.metrics` | SELECT | Closed trades ordered by `closed_utc, id`: trades, win_rate, expectancy_usd, max_drawdown_usd, avg_r, consecutive_losses, consecutive_loss_last_utc. |
| `get_trade`, `get_trade_by_order_link_id`, `get_by_order_link_id`, `get_order_by_link_id` | SELECT | The last two return a raw tuple, the first two a dict. |

Note that `pnl_usd` in `close_trade` is computed by the caller as `(exit - entry) * qty * direction`; it excludes fees, slippage and funding, which are only stored if passed separately.

## sessions (`session.py`, class `SessionStore`)

| Column | Type | Constraint |
|---|---|---|
| id | INTEGER | PRIMARY KEY |
| session_id | TEXT | NOT NULL UNIQUE; format `sess-<YYYYmmddTHHMMSSZ>-<venue[:12]>-<account[:12]>` |
| started_utc | TEXT | NOT NULL |
| ended_utc | TEXT | NULL until closed |
| venue | TEXT | NOT NULL |
| account_alias | TEXT | NOT NULL |
| fault_count | INTEGER | NOT NULL DEFAULT 0 |
| notes | TEXT | NULL |

Writes: `open_session` INSERTs (refuses an already closed session). `close_session` UPDATEs `ended_utc`, `fault_count` and, only if `notes` is not None, `notes`; a second close raises `SessionError`. States: open (`ended_utc IS NULL`) and closed. `fault_free_streak` counts consecutive closed sessions, newest first by `started_utc`, with `fault_count = 0` and at least one row in `decisions`; the first faulty or uncovered closed session ends the streak, open sessions are skipped.

## watch_items (`session.py`)

| Column | Type | Constraint |
|---|---|---|
| id | INTEGER | PRIMARY KEY |
| session_id | TEXT | NOT NULL |
| symbol | TEXT | NOT NULL |
| category | TEXT | NOT NULL (`linear`, `inverse` or `spot` enforced in Python, not SQL) |
| card | TEXT | NOT NULL |
| window_start_utc | TEXT | NOT NULL |
| window_end_utc | TEXT | NOT NULL; the window is half-open `[start, end)` |
| timeframe | TEXT | NOT NULL |

Table constraint: `UNIQUE(session_id, symbol, card)`. Insert-only, written by `open_session`.

## decisions (`scan.py`, class `ScanStore`)

| Column | Type | Constraint | Notes |
|---|---|---|---|
| id | INTEGER | PRIMARY KEY | |
| session_id | TEXT | NOT NULL | |
| symbol | TEXT | NOT NULL | |
| category | TEXT | NOT NULL | |
| card | TEXT | NOT NULL | |
| decided_utc | TEXT | NOT NULL | UTC ISO 8601 |
| decision | TEXT | NOT NULL | `NO_SETUP`, `BLOCKED` or `TICKET` |
| reason_code | TEXT | NOT NULL | closed vocabulary `ReasonCode` (for example `SETUP_FOUND`, `NO_SETUP`, `SPREAD_TOO_WIDE`, `COST_TOO_HIGH`, `NET_EV_NEGATIVE`, `RISK_LIMIT`, `KILL_SWITCH`, `DATA_STALE`); an unknown code raises before insert |
| detail | TEXT | NULL | free text |
| decided_by | TEXT | NOT NULL | the algorithm |
| executed_by | TEXT | NULL | intended to name the confirming human; no code path updates it after insert |
| spec_sha256 | TEXT | NULL | required (64 lowercase hex) when `decision = TICKET`; added by migration if missing |
| tz_offset_minutes | INTEGER | NOT NULL | offset captured before normalising to UTC |

Table constraint: `UNIQUE(session_id, symbol, card, decided_utc)`. Python-side rules in `DecisionRecord`: a TICKET must carry `reason_code = SETUP_FOUND` and `SETUP_FOUND` is only valid with TICKET. `record_cycle` writes one row per watch item in one transaction and requires all records to share one session. Insert-only.

## blocks (`scan.py`)

| Column | Type | Constraint |
|---|---|---|
| id | INTEGER | PRIMARY KEY |
| session_id | TEXT | NOT NULL |
| scope | TEXT | NOT NULL; `global` or `symbol` (Python-enforced; a symbol scope requires `symbol`) |
| symbol | TEXT | NULL |
| reason_code | TEXT | NOT NULL |
| reason | TEXT | NOT NULL |
| locked_utc | TEXT | NOT NULL |
| until_utc | TEXT | NULL (NULL means no expiry); must be after `locked_utc` |
| lock_side | TEXT | NULL, or `Buy` / `Sell` |

No unique constraint. Insert-only via `add_block`. Expiry is evaluated in Python (`Block.is_active`); rows are never removed.

## alerts (`alert.py`, class `AlertLog`)

| Column | Type | Constraint |
|---|---|---|
| id | INTEGER | PRIMARY KEY |
| session_id | TEXT | NOT NULL |
| symbol | TEXT | NOT NULL |
| category | TEXT | NOT NULL |
| card | TEXT | NOT NULL |
| side | TEXT | NOT NULL |
| entry | TEXT | NOT NULL |
| stop | TEXT | NOT NULL |
| target | TEXT | NOT NULL |
| alerted_utc | TEXT | NOT NULL |
| expires_utc | TEXT | NOT NULL |
| reason | TEXT | NULL |
| delivered | INTEGER | NOT NULL DEFAULT 0 |

`deliver()` inserts the row first (delivered 0), tries every sink, then runs `UPDATE alerts SET delivered=1 WHERE id=?` if any sink accepted. This is the only update on the table. `cli.py` reads the latest TICKET by joining `decisions` to `alerts` on `session_id` and `symbol`.

## preflight_probe (`preflight.py`, `check_journal_writable`)

| Column | Type | Constraint |
|---|---|---|
| id | INTEGER | PRIMARY KEY |

Created if absent, one row is inserted and then deleted in the same connection, to prove the file is writable. The table remains, empty. It is the only place the code issues a DELETE.

## Surprises worth knowing

- `report.py` (`_trial_count`) reads a `trials` table from the journal if it exists, but no code creates one. The function returns None when the table is missing, so the report-side trial count is always None in practice; the real trial count comes from the JSON Lines ledger.
- `trades.risk_usd` and `entry` are plan values, so `r_multiple` is relative to the planned stop, not the realised fill.

Last verified against code: 2026-12-02
