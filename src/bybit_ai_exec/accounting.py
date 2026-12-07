"""Trial accounting for evaluation scripts (T-I7, D41 Card B).

The audit M-EDGE-SOP-OPT-01 finding this module closes: an evaluation script
could score parameter cells and never record them, so the Deflated Sharpe
deflated against a trial count smaller than the search actually run. A gate that
deflates against an incomplete history is too generous, which is the unsafe
direction for an edge claim.

One rule, applied here so every script applies it identically:

Three states, and the distinction between the last two is the point:

- **counted**: the evaluation is a parameter search over data, and a row is
  written when a ledger path is supplied. The B1 baseline, the 27-cell grid, the
  V0 screens, the walk-forward's train-window selection and the FD-1a/1b funnel
  stages are all searches. They are `counted`.
- **unrecorded**: the evaluation *is* a search, but this particular run did not
  write a row because no ledger path was supplied. The header says exactly that:
  the score exists, this run did not record it, and the omission is visible. It
  is **not** a claim that the scoring is not a trial.
- **non_trial**: the scoring is *not* a parameter search at all — report
  assembly from rows already recorded, a shared bar loader, a drill, a data
  integrity check, or an MT5 engineering run already labelled ENGINEERING_ONLY
  by an owner decision.

An earlier version of this module used `non_trial` for selection and
development scoring on the reasoning that "no candidate is frozen yet". That was
wrong: selecting 27 cells on a train window is a search whether or not a
candidate is frozen afterwards, and labelling it non-trial hid the search from
the deflation. Selection and development scoring are now `counted`.
- A caller that can reach the real ledger must be *unable* to do so by default.
  `LedgerSink.refuse_real_ledger()` raises if the resolved path is the tracked
  ledger, so a script cannot append a row by forgetting an argument. Proposal
  and test runs pass a scratch path explicitly; only the two scripts that are
  supposed to record (the baseline and the grid) point at the real file.

Nothing here writes to `docs/evidence/trials.jsonl`. This module has no default
path for it on purpose.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

REAL_LEDGER = Path(__file__).resolve().parents[2] / "docs" / "evidence" / "trials.jsonl"

NON_TRIAL_HEADER = "NON_TRIAL: not counted"
UNRECORDED_HEADER = "UNRECORDED: this search was not written to any ledger"


class AccountingError(ValueError):
    """The accounting configuration would misrepresent the search."""


@dataclass(frozen=True)
class NonTrial:
    """An explicitly-labelled evaluation that is not a trial, with its reason."""

    reason: str

    def __post_init__(self):
        if not str(self.reason).strip():
            raise AccountingError(
                "a non-trial label needs a reason; an unlabelled skip is the "
                "defect this module exists to remove")


def non_trial_header(label: NonTrial) -> str:
    """The header line a non-trial report prints, reason included."""
    return f"{NON_TRIAL_HEADER} - {label.reason}"


def unrecorded_header(reason: str) -> str:
    """The header for a real search whose run did not write a ledger row.

    Different sentence from `non_trial_header` on purpose. "Not a trial" and
    "a trial this run did not record" are different facts, and conflating them
    is how a development search disappears from the deflation.
    """
    if not str(reason).strip():
        raise AccountingError("an unrecorded run must state why it was not written")
    return f"{UNRECORDED_HEADER} - {reason}"


def _is_real(path) -> bool:
    try:
        return Path(path).resolve() == REAL_LEDGER.resolve()
    except OSError:  # pragma: no cover - a path that cannot be resolved
        return False


class LedgerSink:
    """The counted path: build `Trial` rows and append them where told.

    B-2 asks for a hook "writing to a path the caller passes, default the real
    ledger". `row()` builds one row; `append()` writes it. Keeping the two apart
    lets the proposal generator emit rows without appending, while a CLI that is
    supposed to record does both.

    Two guards, for two different hazards:

    * `refuse_real_ledger` is for the proposal path, where writing to the
      historical evidence is never wanted.
    * `refuse_under_test` is for every appending CLI. A test that reaches the
      default `--ledger` would append evidence nobody reviewed; the Maker's own
      smoke run did exactly that during the Card B rework and it was restored by
      hash. Recovery is not a design.
    """

    def __init__(self, path):
        self.path = Path(path)
        if not str(self.path).strip():
            raise AccountingError("a ledger sink needs a path")

    @property
    def is_real_ledger(self) -> bool:
        return _is_real(self.path)

    def refuse_real_ledger(self, *, why):
        if self.is_real_ledger:
            raise AccountingError(
                f"refusing to write to the tracked trial ledger: {why}")

    def refuse_under_test(self, *, why):
        """Fail closed when a test run resolves to the tracked ledger.

        Keyed on `PYTEST_CURRENT_TEST`, which pytest sets for the duration of
        each test. A production run is unaffected; a test run that forgot a
        temporary `--ledger` raises instead of writing historical evidence.
        """
        if os.environ.get("PYTEST_CURRENT_TEST") and self.is_real_ledger:
            raise AccountingError(
                f"refusing to write to the tracked trial ledger from a test "
                f"run: {why}")

    def append(self, row):
        """Append one `Trial` to `path`, creating the parent directory."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row.canonical(), sort_keys=True,
                                    separators=(",", ":")) + "\n")
        return row

    def row(self, **fields):
        """Build one `Trial`. Import here so the module stays dependency-free."""
        from .ledger import Trial
        return Trial(**fields)


def sweep_rows(series_by_cell, *, dataset_id, data_sha256, spec_sha256, rule,
               cost_model_version="costs-v1", note):
    """One row per evaluated cell of a scan, including empty/below-floor cells.

    B-2: a sweep evaluates every cell it visits. Whether a cell is *eligible to
    be selected* (a sample floor, a minimum setup count) is a separate question
    from whether it was evaluated, and the two must not be conflated: filtering
    the rows erases the search from the deflation while the selection still
    counted on it.

    `series_by_cell` maps a params tuple to that cell's per-trade R list. An
    empty list is recorded as `setups=0, expectancy_r=0`, which is the truthful
    value for a cell that produced nothing.
    """
    from bybit_ai_exec.report import trade_moments

    rows = []
    for params, series in sorted(series_by_cell.items(),
                                 key=lambda kv: tuple(kv[0])):
        # Normalise to Decimal: a caller may hand over floats from a scan, and
        # mixing the two types makes `sum` raise rather than coerce.
        values = [v if isinstance(v, Decimal) else Decimal(str(v))
                  for v in series]
        moments = trade_moments(values) if values else None
        rows.append(cell_search_row(
            dataset_id=dataset_id,
            params=tuple(params),
            setups=len(values),
            expectancy_r=(sum(values, Decimal("0")) / Decimal(len(values))
                          if values else Decimal("0")),
            sharpe_r=(None if moments is None else moments["sharpe"]),
            data_sha256=data_sha256,
            note=note,
            spec_sha256=spec_sha256,
            rule=rule,
            cost_model_version=cost_model_version,
        ))
    return rows


def cell_search_row(*, dataset_id, params, setups, expectancy_r, data_sha256,
                     note, spec_sha256, rule, sharpe_r=None,
                     cost_model_version="costs-v1", sink=None):
    """One ledger row for a scanned parameter cell (FX calibrators, B-2).

    Separate from `b1_walkforward.cell_evaluation_row` because the walk-forward
    grid and the FX calibrators have different parameter shapes and different
    moments. What they share is the obligation: a search writes a row to the
    path its caller names.
    """
    sink = sink or LedgerSink(REAL_LEDGER)
    return sink.row(
        dataset_id=dataset_id,
        spec_sha256=spec_sha256,
        cost_model_version=cost_model_version,
        rule=rule,
        params=params,
        setups=int(setups),
        expectancy_r=expectancy_r,
        sharpe_r=sharpe_r,
        data_sha256=data_sha256,
        note=note,
    )


def file_sha256(path) -> str:
    """Content hash of a file, for a trial's `data_sha256`."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def population_sha256(data_dir, *, pattern="*_m15_bars.csv") -> str:
    """Hash the actual sorted OHLC populations used by a directory sweep.

    The result is the `data_sha256` for a multi-file population. The legacy
    mechanism's rule applies: use content, not a directory name or file stem.
    """
    root = Path(data_dir)
    paths = sorted((p for p in root.glob(pattern) if p.is_file()),
                   key=lambda p: p.name)
    if not paths:
        raise AccountingError(f"no data populations matched {pattern} in {root}")
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode("utf-8"))
        digest.update(b"\0")
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(65536), b""):
                digest.update(chunk)
        digest.update(b"\0")
    return digest.hexdigest()


def rows_to_jsonl(rows) -> str:
    """Canonical JSON Lines for a list of `Trial`s, using the ledger's own form."""
    return "\n".join(
        json.dumps(row.canonical(), sort_keys=True, separators=(",", ":"))
        for row in rows)


# The registry of evaluation entry points and their accounting state (B-1).
#
# `counted` scripts write a ledger row per evaluation. `non_trial` scripts score
# something that is not strategy search, and print the reason. A script that is
# absent from this table and calls `_simulate`, `backtest`, `evaluate` or
# `calibrate` is exactly the defect T-I7 exists to remove, so the table is
# asserted against the scripts directory by the test suite rather than trusted.
#
# The reason strings are the labels printed in report headers. A label that
# reads like an excuse ("internal helper") is what the card forbids, so each one
# names *what* is scored and *why* it is not a candidate trial.
ENTRY_POINTS = {
    "fd1b_development.py": (
        "counted", "FD-1b BTC H4 B1 full-cell and entry-window populations; "
        "every evaluated population including empty cells uses LedgerSink and "
        "identity reconciliation on copied ledger and copied provenance. New "
        "identities go to an external proposal, never the real ledger"),
    "backtest_trend.py": (
        "counted", "B1 baseline: one ledger row per run, --no-ledger prints "
        "the non-trial header instead"),
    "b1_grid.py": (
        "counted", "B1 27-cell grid: one ledger row per cell, deduplicated by "
        "identity"),
    "scalping_feasibility.py": (
        "counted", "retired scalping family V0 screen: rows written when the "
        "ledger is enabled"),
    "three_methods_v0.py": (
        "counted", "three-methods V0 screen: rows written when the ledger is "
        "enabled"),
    "b1_walkforward.py": (
        "counted", "walk-forward re-selects 27 cells on every train window, "
        "which is a parameter search. The CLI records one row per (fold, cell) "
        "through `cell_evaluation_row` to its --ledger (default the tracked "
        "ledger) and prints RECORDED with the count and path; --no-ledger "
        "scores without recording and prints NON_TRIAL: not counted with the "
        "reason"),
    "walk_forward.py": (
        "counted", "rolling-split selection over BOX_BARS x TARGETS is a "
        "parameter search. The CLI records one row per (fold, box, target) "
        "through the on_evaluation hook to its --ledger (default the tracked "
        "ledger) and prints RECORDED; --no-ledger prints NON_TRIAL: not "
        "counted with the reason. Every evaluated cell is recorded, including "
        "those below the 5-trade selection floor; eligibility is stated in the "
        "note, not used to drop the row"),
    "calibrate_ema_pullback.py": (
        "counted", "scans a parameter set over FX bars to produce a stop/target "
        "distribution, one row per (pair, target) cell. The CLI records to its "
        "--ledger (default the tracked ledger) and prints RECORDED; "
        "--no-ledger prints NON_TRIAL: not counted with the reason"),
    "calibrate_opening_range.py": (
        "counted", "sweeps 3 session windows x 3 range lengths, each scored "
        "against 4 targets. The CLI records one row per (variant, pair, "
        "target) cell to its --ledger (default the tracked ledger) and prints "
        "RECORDED; --no-ledger prints NON_TRIAL: not counted with the reason"),
    "rework3_grid_evidence.py": (
        "non_trial", "parity evidence generator: it re-runs an existing grid in "
        "a scratch directory to compare engines, and appends nothing anywhere"),
    "b1_edgelab_report.py": (
        "counted", "the EdgeLab diagnosis CLI. It appends one ledger row per "
        "searched cell: the 55/20/200 reference cell AND the EMA-gate-off "
        "counterfactual, which is a distinct evaluated variant over the "
        "rejected setups (kept separate from the taken trades and never "
        "pooled). The reference row uses the ESTABLISHED identity fields "
        "(`spec_sha256='b1-trend-following-v1'`, params entry/exit/EMA only), "
        "the same ones `b1_grid.py` and `backtest_trend.py` write, so an "
        "identical evaluation reuses the historical identity instead of "
        "manufacturing a new trial. Its remaining evaluation events are "
        "labelled `NON_TRIAL: not counted` with their relationship and do not "
        "raise N: the funnel replay (identity reused), the two robustness "
        "passes (the same R series re-scored), the causality attacks and the "
        "diagnosis labels (diagnostic). The saved report reconciles every "
        "population from the actual run and measures the identities actually "
        "added. --no-ledger prints the exact non-trial header and writes no "
        "row"),
    "reality_check.py": (
        "counted", "`collect` sweeps session windows x range lengths x targets "
        "over every pair, then `reality_check` selects the maximum observed "
        "expectancy and bootstraps it. That is a search and a selection"),
    "b1_mt5_parity.py": (
        "non_trial", "MT5 engineering parity under D25/D28/D29; every result is "
        "ENGINEERING_ONLY and never feeds a gate or the ledger"),
    "b1_signal_scan.py": (
        "non_trial", "operational forward signal scan (D40); its output is the "
        "signal log, never research or selection"),
    "stop_distribution.py": (
        "non_trial", "mixed module: `load_bars` is a cached bar loader, while "
        "`collect_stops` replays the opening-range setup at a fixed "
        "range_bars=1/target=2 to measure stop distance. It reports one "
        "distribution per symbol for the cost model, fixes no parameter in "
        "search of a result, and selects nothing, so it is descriptive. The "
        "loader shares this file, so the label names both halves"),
    "rework3_mutation_check.py": (
        "non_trial", "mutation harness over existing tests; it scores no "
        "parameter cell"),
    "mt5_monte_carlo.py": (
        "non_trial", "MT5 engineering diagnostic under D28/D29; ENGINEERING_ONLY"),
    "rule_harness.py": (
        "counted", "`collect_cells` sweeps hour x range length x pair x target "
        "for the named rule, and `--sweep` then takes the maximum observed mean "
        "cell and deflates it. That is a strategy calibration search, not a "
        "fixture harness"),
    "funnel_stages.py": (
        "counted", "FD-1a/1b funnel stages score a window and rank pairs for "
        "development. That is a search, so it is counted; writes go to a "
        "ScratchLedger by default, so the scratch rows are never the tracked "
        "ledger and the run states where they went "
        "against the tracked ledger rather than claiming to be a non-trial"),
}


# Library entry points (correction 4: the inventory must not stop at scripts).
# These are importable functions that score parameter cells against data. A
# caller reaching them from a notebook, a REPL or a future script inherits the
# same obligation as a script does.
LIBRARY_ENTRY_POINTS = {
    "edgelab.fd1b_wfe.evaluate": (
        "counted", "D45 evaluates all fixed-cell IS/test populations, including "
        "empty ones, through on_population; fold plan is persisted first; no selection"),
    "edgelab.fd1b_wfe.simulate_window": (
        "counted", "one flat-start, causally warmed chronological population; "
        "requires on_evaluation, returns completed trades and unresolved setup IDs"),
    "edgelab.fd1b.evaluate": (
        "counted", "FD-1b evaluates frozen B1 parameter cells and causal "
        "entry-window populations; a required on_population hook receives "
        "each exact-schema Trial, including zero-trade cells. Descriptive "
        "replays are not additional trials"),
    "b1_walkforward.run": (
        "counted", "re-selects 27 cells per train window and emits every one "
        "through `on_cell_evaluation`. A hook IS the accounting: with one, every "
        "cell is reported and the caller writes rows; without one the call is "
        "the caller's unrecorded measurement, and `require_accounting` exists to "
        "refuse that at the boundary a caller controls"),
    "b1_walkforward._choose_cell": (
        "counted", "the 27-cell selection itself; scores all 27 per fold"),
    "b1_walkforward.aligned_block_returns": (
        "counted", "re-simulates all 27 cells with consumer='pbo' to build the "
        "CSCV block returns: a second full pass over the same grid, so a search. "
        "`scripts/b1_walkforward.py` records all 27 through `on_pbo_evaluation`, "
        "carrying the block count in the trial identity and the trade-series "
        "mean as `expectancy_r`. A hook-less direct call is the caller's "
        "unrecorded measurement"),
    "b1_walkforward._simulate": (
        "counted", "the single-cell simulation every caller above is built on. "
        "Reaching it directly evaluates one grid cell"),
    "b1_edgelab_report.build": (
        "counted", "the EdgeLab diagnosis. It re-simulates the 55/20/200 base "
        "cell, replays the frozen rule, runs the A1/A2/A3 causality attacks, "
        "re-scores the reference trades under both robustness modes, evaluates "
        "the EMA-rejected breakouts with the alignment gate off, and computes "
        "the per-rule diagnosis. It emits every event through "
        "`on_evaluation(unit, setups=, values=, mode=, treatment=, "
        "relationship=, note=, extra=)`. Two events are `treatment='trial'`: "
        "the reference cell and the EMA-gate-off counterfactual, a distinct "
        "evaluated variant. The rest are explicitly non-trial. A hookless call "
        "is refused before the first bar is scored"),
    "edgelab.stage1.score_windows": (
        "counted", "FD-1a stage 1 scores every window against the dimensions "
        "and cost. It returns a cell table rather than appending rows: the "
        "caller (scripts/funnel_stages.py) writes one scratch row per "
        "evaluation through its ScratchLedger"),
    "edgelab.stage1.dimension_values": (
        "counted", "computes the dimension values `score_windows` scores on"),
    "edgelab.stage1.classify": (
        "non_trial", "a re-export of `windows.classify`: it labels a moment by "
        "weekend/macro window kind. It reads no bars and scores no cell"),
    "edgelab.stage2.rank_pairs": (
        "counted", "ranks the pairs stage 1 produced, choosing an order for "
        "development. That is a selection over data"),
    "edgelab.funnel.run_funnel": (
        "counted", "replays the frozen B1 rule over bars and returns candidates "
        "and trades, which `b1_edgelab_report.build` scores"),
    "edgelab.funnel.diagnose": (
        "counted", "scores a candidate against the frozen B1 rule and returns a "
        "diagnosis; it is a rule evaluation over data"),
    "walkforward.anchored_splits": (
        "non_trial", "splits bars by date; it scores nothing"),
    "gates.evaluate_all": (
        "non_trial", "evaluates already-computed gate results; it scores no "
        "parameter cell and reads no data"),
    "report.trade_moments": (
        "non_trial", "descriptive moments of a supplied trade series; it "
        "selects nothing"),
    "ledger.Ledger.trial_count": (
        "non_trial", "counts distinct trials in a ledger; it evaluates nothing"),
    "costs.round_trip_cost": (
        "non_trial", "a cost model, not a search"),
}


def require_accounting(name, on_evaluation, *, non_trial=None):
    """Refuse a counted library evaluation that has nowhere to report.

    B-1: a `counted` registry entry is a claim *about* a function, not
    accounting *performed by* it. A caller that reaches `run`, `_choose_cell`
    or `aligned_block_returns` from a notebook with no hook evaluates a search
    that nothing can record. This makes that call fail closed instead of
    silently, and it costs an ordinary caller one argument.

    `name` is the registry key, so the error names the obligation.
    """
    if on_evaluation is None and non_trial is None:
        state, reason = accounting_of_library(name)
        if state == "counted":
            raise AccountingError(
                f"{name} is a counted search; pass an evaluation hook "
                f"(on_evaluation=...) so the evaluations can be recorded. "
                f"Registered reason: {reason}")
    if non_trial is not None:
        print(non_trial_header(non_trial))
    return True


INVENTORY_MARKER = "<!-- generated from the registries; do not hand-edit -->"


def render_inventory_tables():
    """The two registry tables, rendered from the registries themselves.

    B-1: a hand-maintained copy of a registry drifts. This function is the only
    producer of the tables, and the test suite asserts that the shipped document
    matches its output, so a registry edit without regeneration fails the build
    rather than silently leaving a stale claim in the evidence file.
    """
    def table(title, registry, first_col):
        lines = [f"### {title}", "",
                 f"| {first_col} | State | Reason |", "|---|---|---|"]
        for name in sorted(registry):
            state, reason = registry[name]
            lines.append(f"| `{name}` | {state} | {reason} |")
        lines.append("")
        return "\n".join(lines)

    return "\n".join([
        INVENTORY_MARKER,
        "",
        table("Script entry points", ENTRY_POINTS, "Script"),
        table("Library entry points", LIBRARY_ENTRY_POINTS, "Entry point"),
    ])


def accounting_of_library(name):
    """`(state, reason)` for a library entry point, or raise if unregistered."""
    entry = LIBRARY_ENTRY_POINTS.get(name)
    if entry is None:
        raise AccountingError(
            f"{name} evaluates without an accounting state; register it as "
            "counted or non-trial with a reason (T-I7)")
    return entry


def accounting_of(script_name):
    """`(state, reason)` for a script, or raise if it is unregistered."""
    entry = ENTRY_POINTS.get(script_name)
    if entry is None:
        raise AccountingError(
            f"{script_name} evaluates without an accounting state; register it "
            "as counted or non-trial with a reason (T-I7)")
    return entry
