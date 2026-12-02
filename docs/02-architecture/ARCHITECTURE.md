# Architecture

Status: current; describes `src/bybit_ai_exec` as of the commit that introduced this file.
Source of truth: the code in `src/bybit_ai_exec/` (module docstrings), not this page.

Demo-only toolkit. The system proposes; the owner types the literal `CONFIRM`. No
module places an order without that gate (see [ORDER_PATH.md](ORDER_PATH.md)).
Risk sizing and limits are owner-managed; this page documents where they are
enforced, not what the values should be.

## 1. Two stages

| Stage | Meaning | Strategy-agnostic? |
|---|---|---|
| Stage 1 | Trade foundation: reach the exchange safely, record what happened, reconcile, report | Yes. Works for any rule that produces a ticket |
| Stage 2 | Strategy method: decide whether a rule deserves trust (gates, trial ledger, preregistration) and the rules themselves | No. Rule-specific, or about how rules are judged |

## 2. Module map

### Stage 1: trade foundation

| Module | Responsibility | Key public names |
|---|---|---|
| `environment.py` | Resolve which account a command touches; banner; `.env` loader (never overrides existing vars) | `resolve_environment`, `Environment`, `load_dotenv`, `truth_table` |
| `transport.py` | Bybit V5 HTTP client, signing, POST allowlist, order capability check, `orderLinkId` helpers | `BybitTransport`, `resolve_base_url`, `assert_demo_isolation`, `make_order_link_id` |
| `rsa_signer.py` | Vendored RSA-SHA256 signer | signer class |
| `limits.py` | Single source of truth for every risk limit; canonical hash | `Limits`, `strictest` |
| `account.py` | Account projection of limits; UID pin, symbol allowlist, size and position caps | `AccountLimits`, `verify_account`, `check_symbol`, `check_order_size`, `check_open_positions` |
| `orderpath.py` | The one shared check every order path runs before submit | `order_path_checks`, `assert_demo_environment`, `OrderPathVerdict` |
| `preflight.py` | Nine session-start checks; time-limited pass file | `run_preflight`, `write_pass`, `read_pass` |
| `guard.py` | Session guard: daily loss, consecutive violations, trade count, manual halt | `evaluate`, `GuardState`, `TradeOutcome`, `pre_trade_checklist` |
| `sizing.py` | Position sizing, margin arithmetic, leverage assertion, step rounding | `assert_leverage`, `risk_based_qty`, `size_position` |
| `ticket.py` | Ticket to sized `OrderPlan`; review card with plan fingerprint; the CONFIRM gate | `Ticket`, `size_ticket`, `build_plan`, `review`, `confirm` |
| `workflow.py` | Seven-stage workflow; builds the order payload; mints the capability; journal write | `OrderPlan`, `Workflow`, `confirmation_card` |
| `capability.py` | Single-use, payload-bound, 30 s order capability | `mint`, `consume`, `OrderCapability` |
| `submit.py` | The submission chain; final risk checks (kill switch, daily loss, open positions); DRY_RUN | `submit`, `make_kill_switch_check`, `make_daily_loss_check`, `make_open_position_check`, `make_validator` |
| `validate.py` | Read-only instrument validation (tick, step, min notional) | `validate_order` |
| `plumbing.py` | Manual "plumbing card" that exercises the order path; tagged so reports exclude it from edge statistics | `build_plumbing_card`, `to_plan`, `journal_row` |
| `journal.py` | SQLite trade journal; `order_link_id` UNIQUE index | `Journal` |
| `reconcile.py` | Journal vs exchange positions; drift; manual flatten plan | `reconcile`, `flatten_plan`, `summarise` |
| `management.py` | Partial at 1R, breakeven on the remainder | `evaluate`, `evaluate_bar`, `realised_r` |
| `report.py` | Decision-quality report; reads the journal only, never the exchange | `build_report`, `write_report`, `trade_stats`, `deflated_sharpe_ratio` |
| `bars.py` | Closed-bar sources (CSV, Bybit) and manifest verification | `CsvBarSource`, `BybitBarSource`, `verify_manifest` |
| `dataset.py` | Dataset verification: gaps, duplicates, ordering, coverage | `verify_bars`, `common_window` |
| `session.py`, `scan.py` | Session and watch list; scan decision records and locks (SQLite) | `SessionStore`, `ScanStore`, `Decision`, `ReasonCode` |
| `runner.py` | Session loop: window check, bars, rule, record decision, alert. Never submits | `Runner` |
| `operate.py` | Wires runner to real collaborators; `RULES` dispatch table; session guard builders | `build_runner`, `run_session`, `make_session_guard`, `RULES` |
| `alert.py` | Deliver a setup to the owner (console, Telegram). An alert is not a ticket | `make_alert`, `deliver`, `ConsoleSink`, `TelegramSink` |
| `exposure.py` | Correlated pairs count as one bet | `check`, `net_direction` |
| `windows.py` | Session and macro-blackout windows | `classify`, `in_macro_blackout` |
| `costs.py`, `execution_costs.py`, `execution.py` | Fee/slippage model and viability floor; measured fills; order-type choice | `round_trip_cost`, `check_stop_viability`, `measure`, `plan_entry` |
| `faults.py`, `conformance.py` | Fault categories; offline recompute of recorded tickets | `classify`, `check` |
| `cli.py` | Entry point: `clock`, `verify`, `session`, `reconcile`, `confirm`, `preflight`, `ticket` | `main` |

### Stage 2: strategy method

| Module | Responsibility | Key public names |
|---|---|---|
| `gates.py` | Validation gates V0 to V7, evaluated in order; stops at first non-pass | `v0_feasibility` ... `v7_forward_demo`, `evaluate_all` |
| `ledger.py` | Trial ledger: every grid cell ever run, so deflation uses the true count | `Ledger`, `Trial` |
| `preregistration.py` | Commit hypothesis and kill criteria before a run; hash verification | `PreRegistration`, `load`, `verify` |
| `spec.py` | Frozen, hash-pinned strategy spec that conformance is measured against | `StrategySpec`, `load_pinned`, `verify_pin` |
| `walkforward.py` | Rolling and anchored splits, leakage check, holdout digest | `rolling_splits`, `anchored_splits`, `verify_no_leakage` |
| `strategy/trend_following.py` | B1 rule (candidate; see [B1_TREND.md](../04-strategies/B1_TREND.md)) | `scan`, `donchian`, `ema`, `exit_signal` |
| `strategy/` (other files) | Closed scalping family; see [CLOSED_SCALPING.md](../04-strategies/CLOSED_SCALPING.md) | `scan` per module, `rule_adapters` |

Offline scripts in `scripts/` (backtests, grid, walk-forward, data fetch, readiness)
sit outside the package and call Stage 2 modules.

## 3. Data flow

```
 data/*.csv or Bybit klines          (bars.py, dataset.py: closed bars only, manifest-verified)
        |
        v
 strategy scan(bars) --------------> setup | no setup + reason        (strategy/*, Stage 2 rule)
        |
        v
 runner/scan: window check, exposure, size blocks, record DecisionRecord (runner.py, scan.py, session.py)
        |
        v
 ticket + alert to owner             (alert.py; runner never submits)
        |
        v
 ticket.build_plan -> review card + fingerprint                          (ticket.py)
        |
        v
 owner types CONFIRM  ----------- literal match, fingerprint re-check    (ticket.confirm)
        |
        v
 order_path_checks (demo lock, UID, symbol, leverage, daily loss,
                    positions, size caps, risk budget)                   (orderpath.py)
        |
        v
 workflow.prepare -> execute: final kill switch / daily loss /
                    position re-check, mint capability                   (workflow.py, submit.py, capability.py)
        |
        v
 transport POST /v5/order/create (capability consumed) ---> EXCHANGE (Demo)
        |
        v
 journal.open_trade (order_link_id UNIQUE)                               (journal.py)
        |
        v
 reconcile journal vs exchange positions; management; close              (reconcile.py, management.py)
        |
        v
 report (journal only; plumbing trades excluded from edge stats)         (report.py)
```

Research path (Stage 2), separate from the order path: bars -> backtest script ->
`ledger.Ledger.append` (trial recorded before deflation) -> `gates` V0..V5 ->
verdict in `docs/evidence/`. See [RESEARCH_WORKFLOW.md](../03-methodology/RESEARCH_WORKFLOW.md).

## 4. Trust boundaries

| Boundary | What crosses it | Control |
|---|---|---|
| Owner to system | The literal string `CONFIRM` | `ticket.confirm`, `workflow.execute` (checked twice) |
| System to exchange | Signed order payload | Only `/v5/order/create` with a payload-bound capability; POST path allowlist; Demo environment check |
| Exchange to system | Positions, balances, order status | Treated as the source of truth for reconcile; UID checked against the pin |
| Secrets | API key and secret in `.env` | Loaded by `environment.load_dotenv` without overriding; banner masks to last four characters; `.env` must not be read or committed |
| Process boundary | Kill switch file `HALT`, preflight pass file | Files, so the owner can act from outside the process |
| Research to execution | A candidate becomes tradable | Not automatic: gates and owner decision; `spec.py` hash pin ties tickets to the rules that produced them |

The capability is a guard against accident inside one process, not against hostile
code in the same interpreter (stated in `capability.py`).

## 5. Known structural notes

- `trend_following.scan` returns `(setup, reason)`, while the other strategy `scan`
  functions return a `ScanResult`; `operate.RULES` lists all eight under one
  dispatch table. Whether B1 runs through `runner.py` end to end has not been
  verified here.
- `runner.py` also gates scans to the spec's named windows (`london_open`,
  `us_equity_open`), a scalping-era assumption that does not suit an H4 rule.

MT5 Strategy Tester track (separate from Bybit claims, D25): [MT5_BACKTEST_PROCEDURE.md](../05-operations/MT5_BACKTEST_PROCEDURE.md), code in `src/bybit_ai_exec/mt5_backtest.py` and `mt5/backtest/`.

Last verified against code: 2026-12-02
