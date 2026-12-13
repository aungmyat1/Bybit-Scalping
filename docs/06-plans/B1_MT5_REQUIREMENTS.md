# B1 on MT5: requirements to run a backtest

Status: **prepared 2026-12-03 by the Planner.** This lists what is needed. It
authorises nothing and starts no run (D25: the owner runs the Tester).
General inputs come first from [MT5_OWNER_INPUT_PACK.md](./MT5_OWNER_INPUT_PACK.md).
Procedure: [MT5_BACKTEST_PROCEDURE.md](../05-operations/MT5_BACKTEST_PROCEDURE.md).

## 1. What an MT5 backtest can and cannot change

B1 is `INSUFFICIENT_EVIDENCE` / `DEV_SCREENED` because of
[B1_EDGELAB_DIAGNOSIS.md](../evidence/B1_EDGELAB_DIAGNOSIS.md):
149 trades (< 200), one symbol (symbol axis not evaluable), thin years, and
tail dependence (`RARE_LARGE_WINNER`).

| Question | Answer |
|---|---|
| Can an MT5 run change the **Bybit** B1 spec's status? | **No.** MT5 results are claims about a broker contract (D25); no Bybit gate row is written from them. B1's only route to `EDGE_VERIFIED` on Bybit is the forward window. |
| Can it create a **separate MT5 unit** that leaves `INSUFFICIENT_EVIDENCE`? | Yes, in two stages, below. |
| Can historical MT5 data give `EDGE_VERIFIED`? | Only on a VAL/HOLD window that is genuinely unseen **for these rules**. All BTC (and the fetched ETH/SOL) H4 history since 2020-07 has been read by B1's rules, so those dates are SEEN on any venue. |

**Stage A (reachable): pre-OOS gate PASS or FAIL.** Run B1's rules unchanged
on several broker symbols so the gate's blocking axes become evaluable
(>= 200 pooled trades, >= 2 symbols, >= 3 years with >= 20 trades each). That
moves the MT5 unit from `INSUFFICIENT_EVIDENCE` to a decision: `DEV_REJECTED`
or `FROZEN_FOR_OOS`. It is DEV evidence on seen dates, not an edge claim.

**Stage B (later): edge verification.** A frozen unit plus an unseen window
(forward time after the freeze, registered UNSEEN, opened once), friction
authority, and a VAL/HOLD run. Only this can give `EDGE_VERIFIED`.

A FAIL at Stage A is a valid, reportable result.

## 1a. Facts from `mt5-1144985` (local zip, 2026-11-08 snapshot; read only)

The owner's MT5 repo already answers some inputs, and blocks B1-MT5 on crypto.

| Item | Source | What it says | Effect on B1-MT5 |
|---|---|---|---|
| VT `BTCUSD` | `claude/data_admission/data_admission.csv` | **REJECT** (DATA_FAIL: 2.64% unexplained gaps, 2,881-minute run, no ticks 2025-11-08/09) | **Blocker.** No VT BTC run. Reopen only with a written VT crypto schedule or a new export that passes D0 |
| VT `ETHUSD` | same | **EXCLUDED** (header-only export) | **Blocker.** Needs an approved re-export and qualification |
| Binance `BTCUSDT` 1m | same | ADMIT, research only, 2024-01 to 2026-10 UTC; final validation on VT | Dates are SEEN by B1's rules; cannot serve VAL/HOLD |
| VT `EURUSD-VIP`, `GBPUSD-VIP`, `USDJPY-VIP`, `XAUUSD-VIP` | same | ADMIT for counts and DEV research only, 2025-01-02 to 2026-09-01 | About 20 months: under the 3-year axis, and too short to seed EMA(200) on H4 from B1's 2020 start. B1 rules on FX/gold would be a new transfer spec, not B1 |
| Server clock | same, `time_basis` | VT C2 server: UTC+2, UTC+3 during US DST | Answers owner input 2.3 for VT, subject to date checks on DST transitions |
| Commission | same, `commission` | **OPEN** for every row: no written account terms | Blocker for any net-R claim. Counts and DEV only |
| DEV/VAL/HOLD dates | same, `scope` | Not selected (owner L296) | Must be preregistered after checking prior exposure |
| `P1144985_TesterProbe.mq5` | `MQL5/Experts/P1144985/research/` | Tester-only EA that never trades; records ticks and spread per day | Reuse (owner runs it) to measure tick coverage and spread on any candidate symbol before admission |
| `P1144985_D0_RawTickExport*.mq5` | `MQL5/Scripts/P1144985/` | Raw tick export for D0 | The route to a new BTC/ETH export that could pass D0 |
| `d0-tester-reconciliation-v1.csv` | `claude/drafts/M-20261106-18/` | Every S1-S3 unit is still `BLOCKED_D0` | No MT5 unit in that repo has run either |

Additional requirements taken from
`claude/drafts/ag-profit-trading-assit-mt5-backtest-requirements-v1.md`,
added to section 2:
- Capture per symbol: point, digits, tick size and value, contract and profit
  currency, volume limits, stops and freeze level, filling mode.
- Preregister a slippage assumption and a fixed adverse cost stress; report
  both. A one-day spread snapshot is never historical cost evidence.
- Save the full Tester log as well as the report, and record non-fills,
  rejected entries and open positions.
- A fast screen with fewer than 30 trades is INCONCLUSIVE, and a screen pass
  only reaches `FROZEN_FOR_VERIFICATION`. Do not mix those labels with this
  repo's gates.

**Consequence.** With today's admissions, B1-MT5 Stage A cannot run on VT
crypto. Options, in order:
1. A new VT BTCUSD/ETHUSD tick export that passes D0, or a written VT crypto
   schedule that explains the gaps (owner mission in `mt5-1144985`).
2. Accept that B1's Bybit route (the forward window) is the only evidence path
   for B1, and use MT5 for the EA-bearing candidates instead.
3. A separate B1-rules transfer spec on admitted FX/gold. This is a new
   strategy, limited to about 20 months of data, and it fails the 3-year axis
   unless more history is admitted.

## 2. Requirements checklist

### 2.1 Owner inputs (general pack, sections 2.1-2.5)

- [ ] `data_admission.csv` path, with an `ADMIT` row for each broker symbol's history
- [ ] money per R (reporting conversion only)
- [ ] broker server UTC offset and DST rule (date-specific, verified on session boundaries)
- [ ] market-condition definition (recommended: calendar year)
- [ ] one real Tester report (any result) for parser confidence

### 2.2 Owner decisions specific to B1

- [ ] **Broker and symbols.** Which broker, and which symbols carry B1's rules
      unchanged. Proposal: the broker's BTC and ETH CFDs plus at least one more
      liquid symbol with 4-hour history since 2020. Every symbol is a trial
      row, failures included (transfer-check rule).
- [ ] **Which variant.** B1-C only (fill at signal close). B1-L's strict limit
      fill depends on intrabar order and is not reproducible in the Tester
      without real ticks; leave it out of MT5.
- [ ] **Cost source.** Tester costs are labelled `MODEL`. State the broker
      commission; swap is taken from the symbol spec. Missing values are listed
      as blockers, never guessed.
- [ ] **Unseen-window decision for Stage B.** Recommended: forward time after
      the MT5 unit's freeze. Any other window must be shown unread by B1's
      rules in this repo's ledger and `edgelab_exposure.json`.
- [ ] **Approve a new unit**, e.g. `B1-MT5`, as a separate spec and trial
      family. It is not `b1-btcusdt-h4-v1`, whose `no_tuning_clause` makes any
      venue or symbol change a new spec.

### 2.3 Build work (Maker card, after owner decisions)

- [x] **Rule-mapping sheet** from `specs/b1-btcusdt-h4-v1.json` `rules`.
  Filled by the Maker (T-X7, reworked by T-X7b for D29). The MQL5 column names
  the function in `mt5/strategies/B1/B1_Trend_EA.mq5` that implements the row
  and, for the D29 cell, the input. **Not yet verified against a compile or a
  Tester run** — no MT5 was opened (D28), so this sheet records intent, not
  proof. Codex checks it against the spec rows; the parity run is what proves it.

  | Spec field | MQL5 behaviour to verify | MQL5 implementation |
  |---|---|---|
  | `bars` | act once on each new closed H4 bar; never bar 0 | `OnTick()`: `static datetime lastBar` guard on `rates[count-1].time`; every read uses `count-2` (the last *closed* bar), never `count-1` (the forming bar); `CopyRates` return count checked against `Bars()`, and `SERIES_SYNCHRONIZED` checked first, else the tick is skipped and logged |
  | `signal_long` / `signal_short` | close vs prior `InpEntry`-bar high/low, signal bar excluded | `Channel(rates, signalIndex, InpEntry, upper, lower)` scans `shift+1 .. shift+InpEntry`; compared against `rates[signalIndex].close` |
  | `filter`, `ema_history` | EMA(`InpEma`) seeded from the first bar of the same history start; a later start is a different EMA | `EmaAt(shift)`: seeds `rates[0].close`, walks forward with `alpha = 2/(InpEma+1)`, never re-seeds |
  | `min_history_bars` | no signal before `max(InpEntry, InpEma) + 10` | `const int firstScanIndex = MathMax(InpEntry, InpEma) + WARMUP_MARGIN; if(signalIndex < firstScanIndex) return;` (210 for the frozen cell) |
  | `entry_reference` | entry at signal bar close (B1-C) | `g_reference = rates[signalIndex].close`; the market order fills on the next tick, so the reference is logged separately in `B1_trades_<symbol>.csv` |
  | `stop` | opposite `InpEntry` channel, fixed at entry | `stop = lower` for a long, `upper` for a short, set once in `OnTick()` and never moved |
  | `exit` | stop first if touched; else close beyond prior `InpExit`-bar low/high, exit at close; both in one bar -> stop | `OnTick()` position block: the `low <= g_stop` / `high >= g_stop` test precedes the `Channel(rates, signalIndex, InpExit, ...)` close test, so the stop wins |
  | `positions` | one position per symbol; next signal from the bar after exit | `g_inPosition` guard; `CloseTrade()` clears it on the exit bar, and the next `OnTick()` is the following bar |
  | `open_at_data_end` | marked at last close, never dropped | `OnDeinit()`: if `g_inPosition`, `WriteTrade(rates[1].time, rates[1].close, "END")` |
  | `r_definition` | computed offline from deals, not in the EA | not implemented in the EA; `scripts/b1_mt5_parity.py` compares trades, and R is computed from the exported trades |
  | `skipped_in_position` | a signal on the exit bar itself is skipped | the `g_inPosition` guard returns before the signal block, so a signal on the exit bar is not taken |
  | `stop_filter` | none in the rule | no filter in the EA; `min_stop_frac` is a schema floor, not a trade filter |
  | funnel export (D29) | one first-reject rule id per scanned bar | `LogFunnel()` writes `B1_funnel_<symbol>.csv` (`bar_time, phase_reached, reject_rule`) with the EDGELAB_PORT §1 ids (`FLAT_V1`, `HISTORY_READY_V1`, `DONCHIAN55_BREAKOUT_V1`, `EMA200_ALIGNED_V1`, `STOP_POSITIVE_V1`, `FILL_AT_SIGNAL_CLOSE_V1`) or `PASS`; `scripts/b1_mt5_parity.py --funnel` compares per-bar ids and per-phase counts with `edgelab/funnel.py` |
  | cell inputs (D29) | only entry/exit/EMA are inputs; lot is the owner's, never optimised | `InpEntry` 55, `InpExit` 20, `InpEma` 200 (the frozen cell), `InpLots`; no other input |
  Broker H4 bars must open at UTC 00, 04, ... after the server offset is
  applied; if the broker's H4 grid is offset, that is a blocker, not a shift.
- [ ] **EA** written from the sheet, with sizing as an input the owner sets,
      never optimised. No optimisation inputs: B1 is frozen, there is no search.
- [ ] **Parity test.** Export the broker's BTC H4 bars, run
      `scripts/backtest_trend.py` on them and the EA in the Tester, and compare
      trade for trade (entry time, side, exit time, exit reason). Zero
      differences before any DEV run. Record `ea_sha256`.
- [ ] **Registry entries** in `mt5/backtest/registry.json`: unit, symbols,
      segments, preregistration as `E0_PREREG` evidence.

### 2.4 Run (owner)

- [ ] `generate` per symbol segment; the owner runs each `.ini`
      (model 4, real ticks), one symbol at a time, identical settings.
- [ ] `collect` each report; deals must reconcile to the cent.
- [ ] `gate_verdict()` on the pooled run: Stage A result.

## 3. Recommended order

1. Finish the trial-accounting rework (checks 2 and 3). Multi-symbol trials
   feed the same ledger.
2. Prove the MT5 pipeline on `EMAPULLBACK-EA-ONLY` first (general pack 3.2):
   it needs one rule text, B1 needs a whole EA.
3. Owner answers 2.1 and 2.2.
4. B1-MT5 build card (2.3), Checker on parity.
5. Owner runs Stage A. Report PASS, FAIL or BLOCKED as found.
6. If `FROZEN_FOR_OOS`: register the forward window UNSEEN; Stage B later.

## 4. Agent runs expected

One Maker card (rule sheet, EA, parity) and one Checker round, after the
owner's answers. The Tester runs are the owner's.
