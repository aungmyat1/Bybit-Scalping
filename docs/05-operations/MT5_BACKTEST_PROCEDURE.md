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

Companion guidance: [MT5_FAST_VALIDATION.md](MT5_FAST_VALIDATION.md) reviews
fast screening, real-tick fidelity, search bias and stress testing. Its optional
screening stages do not change this package's model-4, fixed-settings rules.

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

## Caveats

- **Every tick based on real ticks** (model 4) can generate ticks where M1 bars
  exist without tick history. Real-tick bid/ask spreads can vary within a minute;
  inspect coverage, the Tester journal and configured cost/contract assumptions.
  Current settings do not establish historical execution costs.
- **The Tester's forward partition is still history.** It can be unused
  historical evidence only when the exposure record supports that status and
  authorization precedes access. Selecting candidates from its results consumes
  it as validation evidence; it is not also a final untouched holdout.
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
