# MT5 backtest procedure (T-X1, D25)

A governed procedure for MetaTrader 5 Strategy Tester runs, modelled on the
owner's `mt5-1144985` `engineering/backtest_package` and on ag-edgelab's
evidence and verdict rules. Decision: [D25](../01-charter/DECISIONS.md).

**Agents never launch `terminal64.exe`, MetaEditor or the Strategy Tester.**
The owner runs the Tester, or approves a named mission. The tooling here is
offline: it prepares frozen inputs before a run and checks evidence after it.

**MT5 results and Bybit claims are separate.** An MT5 run is a claim about a
broker contract (for example VT Markets `BTCUSD`) inside the Tester. It is
never evidence about Bybit perpetuals, and no Bybit gate row is written from it.

## Files

| Path | Role |
|---|---|
| `mt5/backtest/registry.json` | Units: strategy x symbol x timeframe x EA path and sha256, frozen parameters, D0 data source, optional EdgeLab candidate id |
| `mt5/backtest/gate_status.json` | Each unit's gate status and its ordered history with evidence; `mt5_launch_allowed` is always `false` |
| `mt5/backtest/run_matrix.csv` | Per unit: model (must be `4`), deposit, currency, leverage, execution delay |
| `mt5/backtest/run_segments.csv` | DEV / VAL / HOLD windows per unit; no overlap, DEV before VAL before HOLD |
| `mt5/backtest/config.json` | `data_admission_csv` (read-only path to the owner's `data_admission.csv`), `holdout_registry` |
| `mt5/backtest/edgelab_exposure.json` | Snapshot of ag-edgelab's candidate ledger: rejected candidates and consumed OOS windows, with the source sha256 |
| `mt5/backtest/manifest.json` | sha256 of every input above plus `ini/`, `sets/`, `frozen/` |
| `mt5/backtest/tools/mt5bt.py` | CLI: `validate`, `build-manifest`, `readiness`, `generate`, `register-window`, `collect` |
| `src/bybit_ai_exec/mt5_backtest.py` | The library behind the CLI |

Candidate strategies and what each needs before a DEV run: [MT5_STRATEGY_DATABASE.md](MT5_STRATEGY_DATABASE.md).

## What was taken from the source package

| Source (`mt5-1144985` `engineering/backtest_package`) | Here | Why |
|---|---|---|
| `registry.json`, `gate_status.json`, `run_matrix.csv`, `run_segments.csv` | Ported | Same roles. Gate history must be in strict order, and segments carry a DEV/VAL/HOLD phase |
| `.ini`/`.set` generation with sha256 | Ported | Freeze records added, so `validate` reports edits made after freeze |
| `build_manifest.py`, `validate_package.py` | Ported | One library plus the `mt5bt.py` CLI |
| `stage_minus2_readiness.py` | Adapted | Checks gate, D0, frozen inputs, EdgeLab ledger, unseen window and freeze record. The source's readiness check against EA source inputs is **not ported**: no EA exists here yet |
| `collect_run.py` | Adapted | Collection **parses the Tester report** (HTML/XML deals table and Total Net Profit) **instead of the source's EA-written CSVs**. Reconciliation is exact, and partial closes are rebuilt into trades |
| Per-segment `server_utc_offset` | Ported (optional column) | Copied into the run record and used for `executed_at` when the owner does not pass an offset |
| `combine_runs` and boundary positions | Not ported | They exist for runs split across segments. Here a position open at the end of a run refuses the run |
| Funnel / simlimits CSVs | Not ported | They are written by the source EAs' own instrumentation. No EA here writes them |
| Tester log (journal header) check | Not ported | The report header plus the freeze record give the identity (symbol, period, dates, inputs) |
| `launch_engineering.ps1` | Not ported | Agents never launch MT5 |
| WFB audit tool | Not ported | Outside D25's scope; verdicts use this repo's gate |

## Current units

`B1` is **BLOCKED**: there is no MT5 EA. Before any run it needs an EA and
trade-for-trade parity with `scripts/backtest_trend.py` on the same bars. No
EA path, hash or result is recorded for it.

## Gate order

`E0_PREREG -> D0_ADMITTED -> R_RESEARCH -> DEV_ALLOWED -> DEV_DONE -> FROZEN ->
VAL_AUTHORIZED -> VAL_DONE -> HOLD_AUTHORIZED -> HOLD_DONE`, or `BLOCKED` with a
reason. A unit's history must list these in order, one step at a time, each
with evidence. DEV runs are allowed from `DEV_ALLOWED` until `FROZEN`. A VAL
run needs status `VAL_AUTHORIZED` and an owner `authorization_id`; HOLD the
same with `HOLD_AUTHORIZED`. `validate` refuses any other order.

## Steps

1. **Exact strategy.** Write the rules down so they can be coded twice. Register
   the unit (status `E0_PREREG`, evidence = the preregistration).
2. **Data admission (D0).** The unit's `data_source_id` must be a row of the
   owner's `data_admission.csv` with `owner_verdict = ADMIT`. The path comes
   from `config.json` and the file is only read. A missing path, a missing row
   or any other verdict refuses; D0-rejected data is never used.
3. **Fidelity check.** Compile the EA (owner). Record `ea_path` and
   `ea_sha256`. For a strategy that also exists in Python, run both on the same
   bars and compare trade for trade (entry time, side, exit time, exit reason).
   Any difference is fixed before a DEV run. This is B1's blocker.
4. **DEV backtest.** Add a DEV segment. `mt5bt.py generate UNIT SEG` writes
   `ini/UNIT_SEG.ini`, `sets/UNIT_SEG.set` and `frozen/UNIT_SEG.json` with
   sha256. It refuses unless the gate allows the phase, data is admitted, every
   input is frozen (no `TBD`, no empty value, no optimisation flag `Y`), the
   model is `4`, the EA file matches its hash and the EdgeLab ledger does not
   reject the candidate. Then `build-manifest`, `validate`, `readiness`. The
   owner runs the Tester with that `.ini`.
5. **Diagnose.** DEV results are research. Change the rules as often as needed,
   but each change is a new freeze record (frozen files are never regenerated)
   and a new trial row under this repo's ledger rules.
6. **Freeze.** Move the unit to `FROZEN` with evidence (the final freeze
   record hash). Parameters and EA hash are fixed; `validate` reports any later
   edit to the registry, a set or an ini.
7. **Authorized VAL / HOLD run.** The owner sets `VAL_AUTHORIZED` (or
   `HOLD_AUTHORIZED`) and an `authorization_id`. Register the window UNSEEN
   (`mt5bt.py register-window UNIT SEG --initial UNSEEN`) in the holdout
   registry (`src/bybit_ai_exec/edgelab/holdout.py`). `generate` refuses a
   window that is SEEN or OPENED, one that overlaps any SEEN/OPENED window of the
   same unit, one inside a registry `protected_periods` entry, and one that
   overlaps an OOS window EdgeLab's ledger marks CONSUMED.
8. **Import.** `mt5bt.py collect RUN_ID UNIT SEG --report ReportTester.html
   --ea-file PATH`. Accepts the Tester's HTML (UTF-16) or SpreadsheetML XML.
   It refuses on: an existing run folder, a missing freeze record, an invalid
   package, an EA hash mismatch, a symbol / timeframe / dates / inputs
   mismatch with the freeze record, a position still open at the end, a
   `Total Deals` count mismatch, or a net profit that does not reconcile. For
   VAL/HOLD it opens the window in the holdout registry; a second collect of
   the same window is refused. Output: `evidence/runs/RUN_ID/run.json`
   (schema `BYBIT_MT5_RUN_EVIDENCE_V1`), the report copy and `MANIFEST.sha256`.
9. **Recompute.** Deals are rebuilt into strategy trades by netting per
   symbol: a trade opens when the position leaves zero and closes when it
   returns to zero, so partial closes stay in one trade; `in/out` closes and
   reverses. Sum of profit + commission + swap over trading deals, and over
   trades, must equal the report's Total Net Profit exactly (Decimal, as
   printed). One cent off is a refusal.
10. **Verdict.** `gate_verdict()` maps the run onto EdgeLab's `TradeOutcome`
    (mapping version `MT5_RUN_TO_EDGELAB_TRADEOUTCOME_V1`) and calls this
    repo's existing gate, `edgelab.robustness.evaluate`. Output uses EdgeLab's
    two axes: `edge_status` (`EDGE_VERIFIED` / `NO_EDGE` /
    `INSUFFICIENT_EVIDENCE`) and `lifecycle` (`DEV_SCREENED`, `DEV_REJECTED`,
    `FROZEN_FOR_OOS`, `OOS_REJECTED`, `EDGE_VERIFIED`). The owner supplies
    `money_per_r` (risk sizing is owner-managed), a regime classifier, a
    per-trade `market_state_sha256` source and the
    server UTC offset; any missing one leaves a required EdgeLab field unmapped
    and gives `INSUFFICIENT_EVIDENCE`. `EDGE_VERIFIED` needs a VAL/HOLD run, a
    robustness PASS and friction authority.

## EdgeLab field mapping (`MT5_RUN_TO_EDGELAB_TRADEOUTCOME_V1`)

| EdgeLab field | Required | MT5 source |
|---|---|---|
| `trade_id` | yes | `run_id:index` |
| `executed_at` | yes | trade open time (server) minus `server_utc_offset_hours` |
| `r` | yes | trade net (profit + commission + swap) / owner `money_per_r` |
| `regime` | yes | owner classifier; MT5 has none |
| `market_state_sha256` | yes | owner-supplied sha256 per trade; MT5 has none |
| `gross_r` | no | trade profit / `money_per_r` |
| `spread_cost_r`, `slippage_cost_r` | no | none: in the deal price / modelled |
| `commission_cost_r`, `funding_cost_r` | no | none: commission and swap stay signed cash flows inside `r` (credits allowed); EdgeLab requires these fields >= 0 |

## Development search, transfer checks and multi-symbol EAs (added 2026-12-03, external guidance)

Taken from two external reviews and the "Strategy Edge Validation" notes
(pages 11–14: transfer checks and multi-symbol sync), adjusted to this
repo's rules. They add working practice around steps 4–10. They do not change
the gates, thresholds or criteria.

Overall order: exact rules -> admitted data -> development screening ->
execution verification -> freeze -> unused validation -> reconciliation and
independent review -> authorized Demo observation. The outcome is a verdict
for one strategy on one market (`EDGE_VERIFIED`, `NO_EDGE` or
`INSUFFICIENT_EVIDENCE`). Execution qualification is reported separately.

**Pilot unit.** Run the first MT5 pass on one unit only: one strategy, one EA
build, one broker symbol, one timeframe. Before DEV, complete its rules,
admitted data, commission assumptions and its DEV/VAL/HOLD windows. B1 is not
eligible until it has an EA and trade-for-trade parity (see Current units).

**Development search.**
- Declare the search before running it, and record every cell as a trial
  row. Coarse steps reduce search size; they do not prevent overfitting.
- Prefer a complete declared grid to the genetic optimiser: it is easier to
  audit. For B1 that is the existing 27-cell grid.
- An optimiser run, if ever used, is owner-run. `generate` refuses
  optimisation flags by design; supporting them would need a new card.
- Exits stay as the strategy defines them. A new stop, target or time limit is
  a new strategy variant.
- Owner-managed sizing and loss limits are never optimisation inputs.
- Rules of thumb such as PF > 1.3, 150–300 trades or walk-forward efficiency
  > 0.5 are not gates here. Acceptance stays with `gate_verdict()` and the
  frozen gate, which also account for uncertainty and trade dependence.

**Porting an ag-edgelab candidate to an EA** (checked against
`ag-edgelab-main.zip`, 2026-12-03; read-only, nothing copied or run).
- Take rules from the candidate's `strategy_contract.json` /
  `canonical_contract.json` and `preregistration.json`: entry trigger, stop,
  target, session window. Write them down before editing any `.mq5` file, and
  hard-code them. Fields marked `frozen: true` / `optimized_in_this_mission:
  false` are never EA inputs.
- Session hours follow `data_authority_r1/timezone_authority.json` (corpus
  resolved to UTC+0, per-symbol session contracts). The EA converts using the
  owner-supplied server UTC offset (step 10).
- Friction: `friction_authority_r1` is **blocked** (venue identity and symbol
  contract fields missing). Until it clears, Tester costs carry the `MODEL`
  label and cannot give friction authority, so `EDGE_VERIFIED` is unavailable.
- Neighbourhood: EdgeLab's `parameter_neighborhood.json` states "no neighbour
  may be promoted; the frozen value is never replaced by a better-scoring
  one". Neighbourhood checks test the stability of a frozen value. They are not
  a way to select a better plateau after the freeze.
- Status: the referenced candidate (`TARGET_POLICY_C3_V1`) is
  `INSUFFICIENT_EVIDENCE` with no OOS window authorized. Porting it to MQL5
  does not change that; MT5 results stay a separate claim.

**Requirements for every MT5 unit** (all strategies, not only the pilot).
This process tests whether a strategy has an edge; it cannot create one. Each
unit ends as a reproducible package with explicit PASS, FAIL, BLOCKED or
`INSUFFICIENT_EVIDENCE` findings, including missing costs and failed tests,
never a winning preset alone.
1. **One candidate, pinned source.** Record the source repo, commit and
   contract file hash. Never merge rules from two contracts into one EA; a
   combination is a new strategy with its own registration.
2. **Rule-mapping sheet** before coding: contract field -> MQL5 function ->
   verification case. It must cover entry timing, signal expiry, stop/target
   priority when both hit in one bar, partial exits, session boundaries and
   trades still open at the data boundary. An ambiguous rule stops the work
   until the owner resolves it.
3. **Declared search, then freeze.** Declare allowed inputs, grid and
   selection rule before DEV. About 2–3 optimised inputs is the starting
   discipline, not a hard cap; other inputs (logging, symbol mapping) may be
   exposed but stay out of the search. Structural stops/targets are not
   replaced by ATR examples unless registered as a new variant.
4. **Fidelity before optimisation.** Compare signals, rejection reasons and
   individual trades with the reference implementation. A clean compile
   proves only that the code builds.
5. **Broker clock and costs.** A dataset's UTC proof does not prove the MT5
   server clock. Verify date-specific server offsets (including DST changes)
   against session boundaries. A max-spread filter is not cost accounting:
   spread, commission, swap and execution assumptions are each recorded, and
   any that are missing are listed as blockers, not filled with guesses.
6. **Full evidence package.** Contract, EA source and `ea_sha256`, `.set`,
   `.ini`, broker symbol, data identity, costs, dates and the complete
   selection history. A `.set` file alone is insufficient.

ag-edgelab is research-only: its artifacts are requirements, not permission
to trade. Bybit and MT5 broker evidence stay separate.

**Screening and detailed testing.**
- The evidence package requires model `4` (every tick based on real ticks). Fast
  `1 minute OHLC` screening is outside current scope. It would need its own
  card, which must first show the fast and real-tick runs produce compatible
  trades.
- Before freezing, reconcile entries, exits, costs and individual trades
  (steps 3, 8 and 9).
- Check real-tick coverage. Gaps in tick history are still filled with
  generated ticks; read `History Quality` and record it.

**Tester Forward partition.** The Forward split is later history, not unseen
data. If Forward results are looked at while choosing a candidate, record that
exposure. Those dates are SEEN and can never be registered UNSEEN for VAL/HOLD.

**Transfer checks.**
- Run the same frozen `.set` on other symbols or timeframes without
  re-optimising. Record every run as a trial, including failures.
- A failed transfer narrows the claim's scope; it does not by itself refute an
  instrument-specific edge.
- Transfer results are reported separately from the original strategy claim.
- Keep test settings identical across transfer runs: one saved `.set` with
  optimisation off, and the same timeframe, dates, modelling mode and delay.
  Run one symbol at a time, so a weak symbol is not hidden inside a basket.
  Use multi-currency mode only when the signal itself reads another symbol.
- Before transferring, confirm the EA expresses distances in ATR multiples or
  point-aware units, not hard-coded pips. Check digits, tick size, spread
  profile and trading hours per symbol, so orders and stops place correctly.
- Report per symbol: expectancy, trade count and drawdown. If the result
  comes from one symbol while others fail, label the strategy
  symbol-dependent. Combined exposure across correlated symbols is the
  owner's call.

**Monte Carlo.** Report drawdown percentiles from simulation under stated
assumptions, not a worst case. Use block or regime-preserving resampling
where losses cluster in time. Reshuffling trade order does not show an edge.
Comparison with capital or loss limits is the owner's.

**Multi-symbol EA checklist** (for any EA that reads more than one symbol):
- Secondary symbols are selected (`SymbolSelect(sym, true)`) in `OnInit()`,
  and `SeriesInfoInteger(sym, tf, SERIES_SYNCHRONIZED)` is true before a read.
- Every data request (`CopyRates`, `CopyTime`, `CopyBuffer` and similar) checks
  it returned the full count requested. A short return or `-1` means no
  decision on that bar, never a read of stale array slots.
- Bars are matched across symbols by open time, not by index. Use closed bars
  only (shift >= 1 with `ArraySetAsSeries` true), never the forming bar 0, and
  set `ArraySetAsSeries` consistently. Log the matched timestamps so a
  reviewer can check them.
- Indicators are ready (`BarsCalculated` covers the lookback) before use.
- A signal is acted on once per bar; duplicate signals are prevented.
- The Tester's synchronisation flags do not prove each input was available at
  decision time. `OnTimer()` changes scheduling but does not repair missing or
  stale data.

**Not adopted.**
- Micro-live, cent-account or `0.01`-lot live checks, and capital scaling.
  This project is Demo only.
- Execution differences are assessed in a separately authorized Demo
  observation. Neither elapsed weeks nor a fixed trade count establishes
  readiness.

## Caveats

- **Every tick based on real ticks** (model 4) still generates ticks where the
  broker's history has gaps, and uses the terminal's current symbol spec for
  spread, commission and swap. Check `History Quality` in the report.
- **The Tester's forward partition is still history.** It is never an unseen
  window; only dates registered UNSEEN and opened once count.
- **Tester costs are a model.** The record carries the label
  `MODEL: historical Strategy Tester costs`. Measured VT Markets friction comes
  from ag-edgelab's read-only capture (`scripts/capture_vtmarkets_friction.py`,
  procedure in its `docs/friction_authority_capture.md`). It attaches to the
  owner's logged-in terminal, so the owner runs it; agents do not.
- **Re-run dates are not unseen.** Any window read by any earlier run, in this
  repo or in EdgeLab, is refused for VAL/HOLD.
- `edgelab_exposure.json` is a snapshot. Re-take it with
  `snapshot_edgelab_ledger()` when the EdgeLab ledger changes, then rebuild the
  manifest.
