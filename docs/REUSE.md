# Reuse map — donor code for P1–P6

Owner GitHub account: **aungmyat1**. All repos below are the owner's own code, so porting is licence-free.

Rule: port the specific function, adapt to this repo's fail-closed style, cite the source in a comment. Never copy a module wholesale.

## Primary donor: `aungmyat1/simple-smc-ag-trading-bot`

Bybit BTCUSDT 15m SMC bot. Closest structural match to this project — same exchange, same propose-only philosophy, same `PROPOSE-ONLY` module headers.

| Donor file | Ports to | Phase | What to take |
|---|---|---|---|
| `smc_bot/fee_gate.py` | `src/bybit_ai_exec/costs.py` | **P3** | `fee_in_r()`, `net_ev_r()`, `evaluate()`, `FeeVerdict`. Fee expressed in R, not currency — the correct unit for a stop-distance-sized scalp. `max_fee_r=0.15` is the fee floor. |
| `smc_bot/session_range.py` | `src/bybit_ai_exec/strategy/session_range.py` | **P4** | `_most_recent_completed_box()`, `classify_session()`, `detect_sweep_in_session()`, `build_session_signal()`. Asian-session box → sweep → signal. Pure functions, injectable `now_utc`, no I/O. |
| `smc_bot/alerts.py` | `src/bybit_ai_exec/alert.py` | **P5** | Telegram sink pattern: fire-and-forget, never re-raise, silently drop when env unset. Replace `requests` with `urllib` to avoid a new dependency. |
| `smc_bot/structure.py` | `src/bybit_ai_exec/strategy/structure.py` | P4 | `get_bias()` — swing-based 4H bias. Needed by `session_range`. |
| `smc_bot/tp_engine.py` | `src/bybit_ai_exec/strategy/tp_engine.py` | P4 | `build_plan()` — BSL/SSL pool target with R fallback. |
| `smc_bot/_util.py` | `src/bybit_ai_exec/strategy/_util.py` | P4 | `atr()` series helper. |
| `tests/test_session_range.py` | `tests/test_strategy_session_range.py` | P4 | Fixture style for deterministic bar frames. |
| `tests/test_forex_cost.py` | `tests/test_costs.py` | P3 | Fee-floor assertions. |
| `tests/test_ast_guard.py` | `tests/test_import_guard.py` | P4 | AST guard proving strategy modules import no executor/network. Worth copying — it is the mechanism that keeps P4 pure. |

**Not to port:** `bot.py`, `executor.py`, `data.py`, `confirmation.py`, `risk.py`. This repo already has stronger equivalents (`workflow.py`, `transport.py`, `risk/engine.py`).

## Secondary donor: `aungmyat1/session-smc-trading-bot`

Large, sprawling. Use only for reference, not porting.

| Area | Use |
|---|---|
| `execution_gate.py` | Compare against `workflow.py` — do not port |
| `strategy_validation_matrix.yaml` | Reference for R2 conformance matrix shape |
| `PROJECT_GAP_ANALYSIS.md` | Read once for failure modes to avoid |

## Tertiary: `aungmyat1/ag-edgelab`

Research/backtest lab. Relevant only if Objective A work resumes. Not needed for P1–P7.

## External open-source donors (public GitHub)

These are **not** the owner's code. Porting requires checking the licence first. Listed because they solve problems this repo has not solved yet.

### `Bill9417/crypto-trading-bot` — "Wolf Scanner"

Self-hosted Bybit/Binance futures scanner + executor + Telegram + Flask dashboard. ~180 modules in `app/`. The closest public match to this project's missing half.

| Donor file | Ports to | Phase | What to take |
|---|---|---|---|
| `app/trade_costs.py` | `costs.py` (extend) | **P3** | **Slippage and the maker/taker split.** Current `costs.py` has fees only. This adds `SLIPPAGE` per side, `limit_cost_r()` (maker in / taker out), and `MIN_STOP_FRAC` clamping — a stop too tight is *clamped*, never waived. Also `net_r()`: cost always subtracts, never halves on losers. |
| `app/alert_ledger.py` | `journal.py` (extend) | **P2/P6** | **Hash-chained tamper-evident ledger.** `hash = sha256(prev_hash + "\n" + data)`, one JSON line per event, `verify()` walks the chain. This is the mechanism that makes R3's "reproducible from the journal alone" actually provable. Also `gap` records — a failed append is written into the chain, not silently lost. |
| `app/watch_setups.py` | `scan.py` | **P2** | **Watch-list tiering.** `fire` / `near` / `watch` / `far` / `slide` / `out` / `broken`, ranked by measured odds, with `basis: "live" \| "close"` so a board with no live price is *labelled*, not blank. Directly answers "which pairs, when". |
| `app/strategy7.py` | `strategy/` | P4 | Reference for a single-rule strategy with published backtest controls. |
| `app/forward_record.py` | `report.py` | **P6** | Forward-vs-backtest comparison with CI and verdict. |

**Licence check required before porting.** Read `LICENSE` first.

### `byttrade/free-crypto-trading-bot`

4 backtested 4h trend strategies, reproducible backtest, MCP server, 11 exchanges. Smaller and cleaner than Wolf Scanner.

| Area | Use |
|---|---|
| `trend4h/backtest.py` | Reference for reproducible backtest harness (Objective A only) |
| `trend4h/integrity.py` | Data-integrity checks before a run |
| `trend4h/specs/` | Strategy spec format — useful shape for R2 conformance |

### `Mtemi/Bybit-Trading-Bot-Integrated-with-TradingView-Webhook-Alerts` (528★)

TradingView webhook → Bybit orders, with Telegram. **Do not port** — it is an autonomous order placer, the opposite of this project's owner-confirm model. Useful only as a reference for Bybit order payload shapes.

### `CryptoGnome/Bybit-Futures-Bot` (122★)

Liquidation hunting + DCA + position control. **Do not port** — DCA/averaging-down is explicitly forbidden by [OBJECTIVE.md](./OBJECTIVE.md) §5.

## Gap analysis — what no donor covers

| Phase | Deliverable | Donor coverage |
|---|---|---|
| P1 | `session.py` — Session + WatchItem + tables | **none** — write new |
| P2 | `scan.py` — Decision enum + DecisionRecord + table | partial — `watch_setups.py` tiering |
| P6 | `report.py` — decision-quality report | partial — `forward_record.py` |

P1 is the only fully new module. P2 and P6 have partial donors.

## Port checklist

For each ported function:

1. Copy the function body, not the file.
2. Replace `pandas` with plain lists/dicts unless the strategy genuinely needs it — `pandas` is not a current dependency.
3. Replace `requests` with `urllib.request`.
4. Add a header comment: `# Ported from aungmyat1/simple-smc-ag-trading-bot smc_bot/<file>.py`.
5. Add a test that would fail without the port.
6. Run `pytest tests -q`.
