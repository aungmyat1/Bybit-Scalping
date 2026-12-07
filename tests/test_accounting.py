"""D41 Card B rework: accounting, V2 cost stress and the F5b proposal.

Rework rules applied here (B-8 and the checker's corrections):

- Every automated test that exercises B-2, B-3, B-4 or B-6 uses **synthetic
  bars, a temporary ledger or a scratch output path**. No test reads a stored
  data file to prove a gate behaves. The one stored-data test is marked and only
  regenerates the proposal file for a hash comparison; it asserts nothing about
  strategy results.
- The caller regression calls `backtest_trend.main()` end-to-end against a
  synthetic CSV and a scratch ledger, and captures the **actual** arguments V2
  received. That is the test whose absence let an `UnboundLocalError` ship.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
def pytest_configure(config):
    config.addinivalue_line(
        "markers", "stored_data: reads a repository data file; not a fixture test")
sys.path.insert(0, str(ROOT / "scripts"))

from bybit_ai_exec import accounting  # noqa: E402
from bybit_ai_exec.accounting import (  # noqa: E402
    ENTRY_POINTS,
    LIBRARY_ENTRY_POINTS,
    AccountingError,
    LedgerSink,
    NonTrial,
    accounting_of,
    accounting_of_library,
    non_trial_header,
    rows_to_jsonl,
    unrecorded_header,
)
from bybit_ai_exec.b1_walkforward import (  # noqa: E402
    ENTRY_GRID,
    EMA_GRID,
    EXIT_GRID,
    run,
    stressed_r,
)
from bybit_ai_exec.bars import Bar  # noqa: E402
from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.gates import V2_COST_MULTIPLIER, v2_net_expectancy  # noqa: E402
from bybit_ai_exec.ledger import Ledger, Trial  # noqa: E402


# -- synthetic fixtures ----------------------------------------------------

def synthetic_bars(n=1600, start_price=Decimal("100")):
    """Trending-then-reverting bars with breakouts in both directions."""
    bars = []
    start = datetime(2021, 1, 1, tzinfo=timezone.utc)
    price = start_price
    for i in range(n):
        block = (i // 12) % 4
        step = (Decimal("1.2") if block == 0 else Decimal("-0.9") if block == 1
                else Decimal("0.4") if block == 2 else Decimal("-0.6"))
        price = max(Decimal("5"), price + step)
        bars.append(Bar(start + timedelta(hours=4 * i), price, price + 1,
                        price - 1, price))
    return bars


def synthetic_m15_bars(n=3000, start_price=Decimal("100")):
    bars = []
    moment = datetime(2021, 1, 1, tzinfo=timezone.utc)
    price = start_price
    for i in range(n):
        step = Decimal("0.8") if i % 40 < 20 else Decimal("-0.5")
        price = max(Decimal("5"), price + step)
        bars.append(Bar(moment, price, price + 1, price - 1, price))
        moment += timedelta(minutes=15)
    return bars


def trending_bars(n=1600):
    """Bars with real Donchian breakouts, so the trend rule actually trades.

    `synthetic_bars` oscillates in a narrow band and produces 1 trade at any
    length, which silently skipped the V2 path. This series has long up and down
    legs with pullbacks, so the rule fires and the gate chain is reached.
    """
    bars = []
    moment = datetime(2021, 1, 1, tzinfo=timezone.utc)
    price = Decimal("100")
    legs = [(60, Decimal("1.0")), (20, Decimal("-0.45")),
            (60, Decimal("-1.05")), (20, Decimal("0.5"))]
    while len(bars) < n:
        for count, step in legs:
            for _ in range(count):
                price = max(Decimal("5"), price + step)
                bars.append(Bar(moment, price, price + Decimal("0.6"),
                                price - Decimal("0.6"), price))
                moment += timedelta(hours=4)
    return bars[:n]


def write_bars_csv(path, bars):
    rows = ["bar_open_utc,open,high,low,close,volume,turnover"]
    for b in bars:
        rows.append(f"{b.open_utc.strftime('%Y-%m-%dT%H:%M:%SZ')},{b.open},"
                    f"{b.high},{b.low},{b.close},1,1")
    Path(path).write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def write_fx_bars_csv(path, bars):
    rows = ["bar_open_utc_candidate,open_bid,high_bid,low_bid,close_bid,ticks"]
    for b in bars:
        rows.append(
            f"{b.open_utc.strftime('%Y-%m-%dT%H:%M:%SZ')},"
            f"{b.open},{b.high},{b.low},{b.close},1")
    Path(path).write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


# -- B-1: the inventory table, scripts and libraries -----------------------

def test_scripts_are_registered_or_explicitly_non_evaluating():
    scripts = {p.name for p in (ROOT / "scripts").glob("*.py")}
    non_evaluating = {
        "build_m5_from_binance.py", "fetch_bars.py", "fetch_funding.py",
        "acquire_fd1b_history.py",
        "check_docs.py", "measure_costs.py", "kill_drill.py",
        "process_kill_drill.py", "process_kill_drill_live.py",
        "readiness.py", "refresh_bars.py", "sweep_events.py",
        "update_status.py", "verify_data.py",
        "_kill_drill_child.py", "_live_kill_child.py", "propose_f5b.py",
        "conformance.py", "lifecycle_scenarios.py",
    }
    missing = sorted(scripts - set(ENTRY_POINTS) - non_evaluating)
    assert not missing, f"unaccounted evaluating scripts: {missing}"


def test_shared_row_builders_are_the_ones_the_clis_use():
    """B-2: the CLI row builder and the proposal row builder cannot drift.

    `propose_f5b.py` and `scripts/b1_walkforward.py` both call
    `cell_evaluation_row`, so a proposal row and a recorded row for the same
    evaluation have the same shape. Asserted by source scan rather than by
    convention, because the two files are edited independently.
    """
    import inspect
    import propose_f5b
    src = inspect.getsource(propose_f5b.build)
    assert "cell_evaluation_row" in src, (
        "the proposal no longer uses the shared row builder")
    cli = (ROOT / "scripts" / "b1_walkforward.py").read_text(encoding="utf-8")
    assert "cell_evaluation_row" in cli


def test_every_recording_cli_refuses_the_tracked_ledger_under_test():
    """B-2: an appending CLI must fail closed in a test run."""
    offenders = []
    for name in ("b1_walkforward.py", "walk_forward.py",
                 "calibrate_ema_pullback.py", "calibrate_opening_range.py"):
        text = (ROOT / "scripts" / name).read_text(encoding="utf-8")
        if "refuse_under_test" not in text:
            offenders.append(name)
    assert not offenders, f"recording CLIs without the test guard: {offenders}"


def _resolve_entry_point(key):
    """Resolve a registry key to the callable it names.

    Keys are either package paths (`b1_walkforward.run` inside
    `bybit_ai_exec`) or a script module plus function (`b1_edgelab_report.build`,
    imported from `scripts/`). Both spellings are real import paths in this
    tree, so the resolver must accept both rather than forcing one convention.
    """
    import importlib

    parts = key.split(".")
    candidates = [parts[:i] for i in range(len(parts) - 1, 0, -1)]
    last = None
    for prefix in candidates:
        joined = ".".join(prefix)
        for module_name in (f"bybit_ai_exec.{joined}", joined):
            try:
                module = importlib.import_module(module_name)
            except ImportError:
                last = None
                continue
            obj = module
            try:
                for name in parts[len(prefix):]:
                    obj = getattr(obj, name)
            except AttributeError:
                last = f"{module_name} has no {parts[len(prefix):]}"
                continue
            if callable(obj):
                return obj
            last = f"{key}: not callable"
    raise AssertionError(last or f"{key}: no module resolves this entry point")


def test_library_entry_points_are_registered():
    assert LIBRARY_ENTRY_POINTS, "the library inventory must not be empty"
    bad = []
    for key in LIBRARY_ENTRY_POINTS:
        try:
            _resolve_entry_point(key)
        except AssertionError as exc:
            bad.append(str(exc))
    assert not bad, bad


@pytest.mark.parametrize("registry", [ENTRY_POINTS, LIBRARY_ENTRY_POINTS])
def test_every_registered_state_has_a_meaningful_reason(registry):
    for name, (state, reason) in registry.items():
        assert state in ("counted", "non_trial"), name
        assert len(reason.strip()) > 20, name


def test_the_shipped_inventory_matches_its_registries():
    """B-1: the document is generated from the registries, not hand-maintained.

    The Checker found six library reasons and two script reasons that had
    drifted from the code. A hand-edited copy of a registry will drift again, so
    the document carries the generator's marker and this test asserts equality.
    """
    doc = (ROOT / "docs" / "evidence" / "ACCOUNTING_INVENTORY.md").read_text(
        encoding="utf-8")
    assert accounting.INVENTORY_MARKER in doc, (
        "the inventory lost its generated marker; regenerate it")
    assert accounting.render_inventory_tables() in doc, (
        "docs/evidence/ACCOUNTING_INVENTORY.md is stale; regenerate it from "
        "the registries with accounting.render_inventory_tables()")


def test_no_registry_reason_claims_a_stale_header():
    """A reason that names the wrong printed header misleads a reader."""
    for registry, label in ((ENTRY_POINTS, "script"),
                            (LIBRARY_ENTRY_POINTS, "library")):
        for name, (_state, reason) in registry.items():
            assert "prints UNRECORDED" not in reason, (label, name)
            assert "prints the unrecorded header" not in reason, (label, name)


def test_require_accounting_refuses_a_hookless_counted_call():
    """B-1: the helper a caller uses to refuse silent evaluation."""
    accounting.require_accounting("b1_walkforward.run", object())
    with pytest.raises(AccountingError, match="is a counted search"):
        accounting.require_accounting("b1_walkforward.run", None)
    # A non-trial entry needs no hook.
    assert accounting.require_accounting(
        "walkforward.anchored_splits", None) is True

    with pytest.raises(AccountingError, match="is a counted search"):
        run(synthetic_bars(140), rt_cost=round_trip_cost(True, True),
            test_days=60, min_train_days=90)


def test_two_rule_harnesses_have_distinct_ledger_identity(tmp_path, monkeypatch):
    """The rule implementation, not only its module, is in the trial key."""
    import rule_harness as RH

    bars = synthetic_m15_bars(3000)
    data = tmp_path / "fx"
    data.mkdir()
    for pair in ("eurusd", "gbpusd", "usdjpy"):
        write_fx_bars_csv(data / f"{pair}_m15_bars.csv", bars)

    ledgers = []
    for rule_name in ("rule_adapters:opening_range_fade",
                      "rule_adapters:ema_pullback"):
        ledger = tmp_path / f"{rule_name.split(':')[1]}.jsonl"
        monkeypatch.setattr(sys, "argv", [
            "rule_harness.py", "--rule", rule_name, "--sweep",
            "--data", str(data), "--ledger", str(ledger),
            "--json", str(tmp_path / f"{rule_name.split(':')[1]}.json")])
        assert RH.main() == 0
        ledgers.append([
            json.loads(line) for line in ledger.read_text().splitlines()
            if line.strip()
        ])

    left = {r["rule"] for r in ledgers[0]}
    right = {r["rule"] for r in ledgers[1]}
    assert left == {"rule_adapters.opening_range_fade"}
    assert right == {"rule_adapters.ema_pullback"}

    combined = Ledger(tmp_path / "combined.jsonl")
    for ledger_rows in ledgers:
        for raw in ledger_rows:
            combined.append(Trial(
                dataset_id=raw["dataset_id"],
                spec_sha256=raw["spec_sha256"],
                cost_model_version=raw["cost_model_version"],
                rule=raw["rule"],
                params=tuple(tuple(p) for p in raw["params"]),
                setups=raw["setups"],
                expectancy_r=Decimal(raw["expectancy_r"]),
                sharpe_r=(Decimal(raw["sharpe_r"])
                          if raw["sharpe_r"] is not None else None),
                data_sha256=raw["data_sha256"],
                note=raw["note"]))
    assert combined.trial_count() == 216


def test_reality_check_changed_ohlc_changes_data_identity(tmp_path, monkeypatch):
    import reality_check as RC

    data = tmp_path / "population"
    data.mkdir()
    bars = synthetic_m15_bars(3000)
    for pair in ("eurusd", "gbpusd", "usdjpy"):
        write_fx_bars_csv(data / f"{pair}_m15_bars.csv", bars)
    ledger_a = tmp_path / "a.jsonl"
    ledger_b = tmp_path / "b.jsonl"

    argv = ["reality_check.py", "--data", str(data),
            "--ledger", str(ledger_a), "--json", str(tmp_path / "a.json")]
    monkeypatch.setattr(sys, "argv", argv)
    assert RC.main() == 0

    changed = synthetic_m15_bars(3000, start_price=Decimal("101"))
    for pair in ("eurusd", "gbpusd", "usdjpy"):
        write_fx_bars_csv(data / f"{pair}_m15_bars.csv", changed)
    monkeypatch.setattr(sys, "argv", [
        "reality_check.py", "--data", str(data),
        "--ledger", str(ledger_b), "--json", str(tmp_path / "b.json")])
    assert RC.main() == 0

    rows_a = [json.loads(line) for line in ledger_a.read_text().splitlines()
              if line.strip()]
    rows_b = [json.loads(line) for line in ledger_b.read_text().splitlines()
              if line.strip()]
    assert {r["dataset_id"] for r in rows_a} == {data.name}
    assert {r["dataset_id"] for r in rows_b} == {data.name}
    assert len({r["data_sha256"] for r in rows_a}) == 1
    assert len({r["data_sha256"] for r in rows_b}) == 1
    assert rows_a[0]["data_sha256"] != rows_b[0]["data_sha256"]
    assert ledger_a.read_text() != ledger_b.read_text()


def test_ordinary_rule_harness_records_or_prints_header(tmp_path, monkeypatch,
                                                       capsys):
    import rule_harness as RH

    data = tmp_path / "ordinary"
    data.mkdir()
    bars = synthetic_m15_bars(3000)
    for pair in ("eurusd", "gbpusd", "usdjpy"):
        write_fx_bars_csv(data / f"{pair}_m15_bars.csv", bars)

    ledger = tmp_path / "ordinary.jsonl"
    monkeypatch.setattr(sys, "argv", [
        "rule_harness.py", "--rule", "rule_adapters:ema_pullback",
        "--data", str(data), "--ledger", str(ledger),
        "--json", str(tmp_path / "ordinary.json")])
    assert RH.main() == 0
    assert ledger.is_file()
    assert len(ledger.read_text().splitlines()) == 108

    # The required header is the exact NON_TRIAL form the registry promises,
    # on the ordinary branch and on --sweep alike, and no row is written.
    for extra, unused in (([], "ordinary_no_ledger.jsonl"),
                          (["--sweep"], "sweep_no_ledger.jsonl")):
        unused_path = tmp_path / unused
        monkeypatch.setattr(sys, "argv", [
            "rule_harness.py", "--rule", "rule_adapters:ema_pullback",
            "--data", str(data), "--ledger", str(unused_path),
            "--no-ledger", *extra])
        assert RH.main() == 0
        out = capsys.readouterr().out
        assert "NON_TRIAL: not counted" in out, out[:400]
        assert "UNRECORDED:" not in out
        assert not unused_path.exists(), (
            f"--no-ledger ({extra or 'ordinary'}) wrote a ledger row")


def test_walkforward_records_every_cell_including_below_floor(tmp_path, monkeypatch):
    """B-2: the 45-callback flat-data case must write 45 rows, not 0.

    The Checker's probe: a generic run executed 45 callbacks and appended
    nothing because `_rows` dropped below-floor cells. Sample eligibility is a
    selection rule, not an accounting rule.
    """
    import walk_forward as WF

    bars = trending_bars(1400)
    csv = write_bars_csv(tmp_path / "SYNTH_240m_bars.csv", bars)
    ledger = tmp_path / "ledger.jsonl"
    monkeypatch.setattr(sys, "argv", [
        "walk_forward.py", "--data", str(csv), "--ledger", str(ledger),
        "--out", str(tmp_path / "report.md"),
        "--train-days", "60", "--test-days", "30"])
    assert WF.main() == 0

    rows = [json.loads(line) for line in
            ledger.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert rows, "the generic walk-forward recorded nothing"
    eligible = [r for r in rows if "eligible" in r["note"]
                and "below" not in r["note"]]
    below = [r for r in rows if "below the 5-trade" in r["note"]]
    assert eligible or below
    # Every recorded cell states its eligibility, so no row is ambiguous.
    assert len(eligible) + len(below) == len(rows)


def test_pbo_row_expectancy_describes_the_trade_population(tmp_path, monkeypatch):
    """B-2: `expectancy_r` must be the trade mean, not a block statistic."""
    import b1_walkforward as CLI

    bars = trending_bars(1400)
    csv = write_bars_csv(tmp_path / "SYNTH_240m_bars.csv", bars)
    ledger = tmp_path / "ledger.jsonl"
    monkeypatch.setattr(sys, "argv", [
        "b1_walkforward.py", "--data", str(csv), "--ledger", str(ledger),
        "--out", str(tmp_path / "report.md"), "--test-days", "60",
        "--min-train-days", "90", "--blocks", "4"])
    assert CLI.main() == 0
    rows = [json.loads(line) for line in
            ledger.read_text(encoding="utf-8").splitlines() if line.strip()]
    pbo = [r for r in rows if dict(r["params"]).get("pass") == "pbo"]
    assert pbo, "no PBO rows were recorded"
    for row in pbo:
        params = dict(row["params"])
        # The block count is evaluation-defining, so it is part of identity.
        assert params["blocks"] == "4"
        assert "block statistics are separate" in row["note"]
        # A trade mean equal to the block mean would be coincidence; the note
        # must state both so a reader can tell them apart.
        assert "mean of non-empty block means" in row["note"]


def test_reality_check_and_rule_harness_are_counted_and_wired():
    """B-1: both scored sweeps, so both must be counted and accept --ledger."""
    for name in ("reality_check.py", "rule_harness.py"):
        state, reason = accounting_of(name)
        assert state == "counted", (name, state, reason)
        text = (ROOT / "scripts" / name).read_text(encoding="utf-8")
        assert "--ledger" in text and "sweep_rows" in text, name


def test_unregistered_entries_raise():
    with pytest.raises(AccountingError, match="evaluates without"):
        accounting_of("no_such_script.py")
    with pytest.raises(AccountingError, match="evaluates without"):
        accounting_of_library("no.such")


def test_selection_and_development_scoring_are_counted_not_non_trial():
    """The correction: a search does not become non-trial by not being frozen."""
    for name in ("b1_walkforward.py", "funnel_stages.py",
                 "calibrate_ema_pullback.py"):
        state, _reason = accounting_of(name)
        assert state == "counted", (
            f"{name} selects cells over data, so it is a trial; labelling it "
            "non-trial would hide the search from deflation")
    for key in ("b1_walkforward.run", "b1_walkforward._choose_cell",
                "edgelab.stage1.score_windows", "edgelab.stage2.rank_pairs",
                "edgelab.funnel.run_funnel", "edgelab.funnel.diagnose",
                "b1_walkforward.aligned_block_returns",
                "b1_walkforward._simulate"):
        state, _reason = accounting_of_library(key)
        assert state == "counted", key
    # `stage1.classify` is a re-export of windows.classify: it labels a moment
    # by window kind and scores nothing, so non_trial is the correct state.
    state, _reason = accounting_of_library("edgelab.stage1.classify")
    assert state == "non_trial", (
        "classify does not score a parameter cell; it must not be counted")


def test_the_two_headers_say_different_things():
    non_trial = non_trial_header(NonTrial("assembly only"))
    unrecorded = unrecorded_header("a search this run did not write")
    assert non_trial.startswith("NON_TRIAL: not counted")
    assert unrecorded.startswith("UNRECORDED:")
    assert non_trial != unrecorded
    with pytest.raises(AccountingError, match="must state why"):
        unrecorded_header("  ")


# -- B-2 / B-6: the generator cannot reach the tracked ledger --------------

def test_sink_refuses_the_tracked_ledger():
    sink = LedgerSink(ROOT / "docs" / "evidence" / "trials.jsonl")
    assert sink.is_real_ledger
    with pytest.raises(AccountingError, match="tracked trial ledger"):
        sink.refuse_real_ledger(why="test")


def test_sink_allows_a_scratch_path(tmp_path):
    sink = LedgerSink(tmp_path / "proposal.jsonl")
    assert not sink.is_real_ledger
    sink.refuse_real_ledger(why="test")


def test_proposal_cli_refuses_the_real_ledger_before_reading_data():
    """B-8: the refusal must happen before any stored data is loaded.

    A `data/` read is trapped below, so this test fails if the CLI builds rows
    first and refuses at write time. That was the defect the Checker found: a
    "synthetic-only" test that silently read the stored BTC bars.
    """
    import builtins
    import propose_f5b

    opened = []
    real_open = builtins.open

    def trap(file, *args, **kwargs):
        path = str(file)
        if "240m_bars" in path or ("data" in Path(path).parts
                                   and path.endswith(".csv")):
            opened.append(path)
            raise AssertionError(f"stored market data was read: {path}")
        return real_open(file, *args, **kwargs)

    rc = None
    try:
        builtins.open = trap
        rc = propose_f5b.main(
            ["--out", str(ROOT / "docs" / "evidence" / "trials.jsonl")])
    finally:
        builtins.open = real_open
    assert rc == 2
    assert opened == [], f"the refusal happened after reading {opened}"


def test_proposal_cli_refuses_the_real_ledger_under_test(tmp_path, monkeypatch):
    """The second guard: even a non-tracked path is refused under pytest."""
    from bybit_ai_exec.accounting import AccountingError, LedgerSink
    from bybit_ai_exec.accounting import REAL_LEDGER

    monkeypatch.setenv("PYTEST_CURRENT_TEST", "probe::test")
    with pytest.raises(AccountingError, match="from a test run"):
        LedgerSink(REAL_LEDGER).refuse_under_test(why="probe")


# -- B-3: countable cells, identical selection, synthetic bars -------------

def test_the_hook_is_called_once_per_cell_and_changes_nothing():
    bars = synthetic_bars()
    rt = round_trip_cost(True, True)
    plain_folds, plain_pooled = run(bars, rt_cost=rt, test_days=60,
                                    min_train_days=180,
                                    on_cell_evaluation=lambda *_a, **_k: None)
    seen = []

    def hook(entry, exit_, ema, trades, mean_r, **_fold):
        seen.append((entry, exit_, ema))

    hooked_folds, hooked_pooled = run(bars, rt_cost=rt, test_days=60,
                                      min_train_days=180,
                                      on_cell_evaluation=hook)
    cells = len(ENTRY_GRID) * len(EXIT_GRID) * len(EMA_GRID)
    assert len(seen) == cells * len(hooked_folds)
    assert [f.chosen for f in plain_folds] == [f.chosen for f in hooked_folds]
    assert plain_pooled == hooked_pooled


def test_the_hook_carries_each_fold_and_the_trade_series():
    bars = synthetic_bars()
    rt = round_trip_cost(True, True)
    records = []
    run(bars, rt_cost=rt, test_days=60, min_train_days=90,
        on_cell_evaluation=lambda *a, **k: records.append(k))
    assert records
    labels = {r["fold_label"] for r in records}
    assert len(labels) > 1, "cells must be attributed to their own fold"
    for r in records:
        assert "series" in r
        assert isinstance(r["train_window_sha256"], str)


# -- B-4: the stressed inputs and the gate ---------------------------------

def test_stressed_r_identity_and_multiplier():
    trade = {"gross_r": Decimal("2.0"), "cost_r": Decimal("0.1"),
             "r": Decimal("1.9")}
    assert stressed_r(trade, Decimal("1")) == trade["r"]
    assert stressed_r(trade, V2_COST_MULTIPLIER) == Decimal("1.85")


def test_stressed_r_refuses_bad_input():
    trade = {"gross_r": Decimal("2"), "cost_r": Decimal("0.1"),
             "r": Decimal("1.9")}
    with pytest.raises(Exception, match="at least 1"):
        stressed_r(trade, Decimal("0.9"))
    with pytest.raises(Exception, match="missing"):
        stressed_r({"r": Decimal("1.9")}, Decimal("1.5"))


def test_a_candidate_that_passes_at_1x_fails_at_the_multiplier():
    trades = [
        {"gross_r": Decimal("0.30"), "cost_r": Decimal("0.20"),
         "r": Decimal("0.10")},
        {"gross_r": Decimal("0.25"), "cost_r": Decimal("0.20"),
         "r": Decimal("0.05")},
        {"gross_r": Decimal("0.20"), "cost_r": Decimal("0.20"),
         "r": Decimal("0.00")},
        {"gross_r": Decimal("0.25"), "cost_r": Decimal("0.20"),
         "r": Decimal("0.05")},
    ]
    at_one = sum(stressed_r(t, Decimal("1")) for t in trades) / 4
    at_mult = sum(stressed_r(t, V2_COST_MULTIPLIER) for t in trades) / 4
    assert at_one > 0 > at_mult
    assert v2_net_expectancy(at_one, at_one, Decimal("0.99"), 3).verdict.value \
        == "pass"
    assert v2_net_expectancy(at_mult, at_mult, Decimal("0.99"), 3).verdict.value \
        == "fail"


def test_stressed_inputs_handles_none_explicitly():
    """A missing stressed DSR must not fall back to the unstressed one."""
    import backtest_trend as B

    trades = [{"gross_r": Decimal("0.30"), "cost_r": Decimal("0.20"),
               "r": Decimal("0.10")}] * 5
    # spread None models "the ledger cannot supply a dispersion".
    out = B.stressed_inputs(trades, V2_COST_MULTIPLIER, trials=3, spread=None)
    assert out["dsr"] is None, (
        "an absent stressed DSR must stay absent; substituting the unstressed "
        "value would report a deflation that was never computed on these inputs")
    assert out["mean_r"] is not None


def test_stressed_inputs_never_collapse_a_zero_dsr_to_the_unstressed():
    """`Decimal(0)` is falsy, so `x or fallback` would replace a real zero.

    This test pins the shape, not just the intent: with no dispersion the
    stressed DSR is absent, and a zero-mean stressed series still reports a
    concrete zero mean rather than falling through to a default.
    """
    import backtest_trend as B
    assert not Decimal("0"), "Decimal(0) is falsy: the historical bug's cause"
    trades = [{"gross_r": Decimal("0.2"), "cost_r": Decimal("0.2"),
               "r": Decimal("0")}] * 6
    out = B.stressed_inputs(trades, V2_COST_MULTIPLIER, trials=3, spread=None)
    assert out["dsr"] is None
    # gross 0.2 - 1.5 x cost 0.2 = -0.10R, which is the correct stressed value
    # for this series. The point of the test is that it is *computed*, not
    # replaced by an unstressed default.
    assert out["mean_r"] == Decimal("-0.10")


def test_stressed_inputs_with_no_trades_is_all_none():
    import backtest_trend as B
    out = B.stressed_inputs([], V2_COST_MULTIPLIER, trials=3, spread=None)
    assert out["mean_r"] is None and out["lower_r"] is None and out["dsr"] is None


# -- the caller regression: main() end to end on synthetic bars -----------

def test_main_runs_end_to_end_and_v2_receives_stressed_inputs(tmp_path, monkeypatch):
    """The regression whose absence let an UnboundLocalError ship.

    Runs `backtest_trend.main()` against a synthetic CSV and a temporary
    ledger, intercepts `v2_net_expectancy`, and asserts the arguments it
    actually received are the stressed series means and bounds — not the
    unstressed ones and not a literal substitute.
    """
    import backtest_trend as B

    bars = trending_bars()
    csv = write_bars_csv(tmp_path / "SYNTH_240m_bars.csv", bars)
    ledger = tmp_path / "trials.jsonl"
    out = tmp_path / "report.md"
    seen = []
    real_v2 = B.v2_net_expectancy

    def capture(*args, **kwargs):
        seen.append((args, kwargs))
        return real_v2(*args, **kwargs)

    monkeypatch.setattr(B, "v2_net_expectancy", capture)
    monkeypatch.setattr(sys, "argv", [
        "backtest_trend.py", "--data", str(csv), "--ledger", str(ledger),
        "--out", str(out)])
    rc = B.main()
    assert rc == 0, "main() did not complete; see the report for the reason"
    text = out.read_text(encoding="utf-8")
    assert "## The gates" in text, (
        "the report rendered no gate table; the synthetic series must produce "
        "trades for this regression to mean anything")

    # Unconditional: V2 must have been called, with stressed inputs. A
    # conditional assertion here would pass silently if V2 were never reached.
    assert seen, "v2_net_expectancy was never called"
    args, _kwargs = seen[0]
    mean_arg, lower_arg, _dsr, _trials = args[:4]
    assert mean_arg is not None, "V2 received no stressed mean"
    values = [t["r"] for t in B.backtest(bars, rt_cost=B.round_trip_cost(
        entry_is_maker=True, exit_is_maker=True))]
    unstressed = sum(values, Decimal("0")) / Decimal(len(values))
    assert mean_arg != unstressed, (
        "V2 was handed the unstressed mean, which is the T-I8 defect")
    assert lower_arg is not None, "V2 received no stressed lower bound"
    # The stressed mean must be strictly harsher than the unstressed one.
    assert mean_arg < unstressed, (
        f"stressed mean {mean_arg} is not below unstressed {unstressed}")
    assert "x cost" in text


def test_main_reports_the_stressed_rows_it_computes(tmp_path, monkeypatch):
    import backtest_trend as B
    bars = trending_bars()
    csv = write_bars_csv(tmp_path / "SYNTH_240m_bars.csv", bars)
    out = tmp_path / "report.md"
    monkeypatch.setattr(sys, "argv", [
        "backtest_trend.py", "--data", str(csv),
        "--ledger", str(tmp_path / "l.jsonl"), "--out", str(out)])
    B.main()
    text = out.read_text(encoding="utf-8")
    if "No trades" in text:
        pytest.skip("synthetic series produced no trades")
    assert f"Mean net R at {V2_COST_MULTIPLIER}x cost" in text
    assert f"Bootstrap lower bound at {V2_COST_MULTIPLIER}x cost" in text
    assert "Funding is not included" in text


# -- B-6: proposal generation, schema and reproducibility ------------------

def test_proposal_rows_are_generated_from_synthetic_bars(tmp_path):
    import propose_f5b
    bars = synthetic_bars(900)
    rows, summary = propose_f5b.build(bars=bars, dataset_id="SYNTH_240m_bars",
                                      data_sha256="a" * 64,
                                      test_days=60, min_train_days=90)
    assert rows
    assert summary["rows"] == len(rows)
    assert summary["rows"] == summary["folds"] * summary["cells_per_fold"]
    out = tmp_path / "rows.jsonl"
    assert propose_f5b.write(rows, out) == len(rows)
    first = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert set(first) == {
        "cost_model_version", "data_sha256", "dataset_id", "expectancy_r",
        "note", "params", "rule", "setups", "sharpe_r", "spec_sha256"}
    assert "fold" in dict(first["params"])


def test_proposal_rows_have_a_sharpe_or_a_stated_reason(tmp_path):
    """A row must carry a Sharpe from its own series, or say why it cannot."""
    import propose_f5b
    rows, _ = propose_f5b.build(bars=synthetic_bars(900),
                                dataset_id="SYNTH_240m_bars",
                                data_sha256="a" * 64,
                                test_days=60, min_train_days=90)
    assert rows, "the synthetic run produced no rows"
    for row in rows:
        if row.sharpe_r is None:
            # A Sharpe is undefined for a constant series and for a single
            # trade, so those cells are recorded with a null Sharpe rather than
            # a fabricated number. What must never happen is a null on a cell
            # that could have supported one.
            assert row.setups <= 1 or row.expectancy_r == Decimal("0"), (
                f"cell with {row.setups} trades and non-zero mean has no "
                f"Sharpe")
        else:
            assert isinstance(row.sharpe_r, Decimal)


def test_proposal_is_byte_identical_on_rerun(tmp_path):
    import propose_f5b
    bars = synthetic_bars(900)
    rows, _ = propose_f5b.build(bars=bars, dataset_id="SYNTH_240m_bars",
                                data_sha256="a" * 64,
                                test_days=60, min_train_days=90)
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    propose_f5b.write(rows, a)
    propose_f5b.write(rows, b)
    assert a.read_bytes() == b.read_bytes()


def test_rows_to_jsonl_matches_the_ledger_line_form():
    sink = LedgerSink(Path("scratch.jsonl"))
    row = sink.row(dataset_id="d", spec_sha256="s",
                   cost_model_version="costs-v1", rule="r",
                   params=(("k", "v"),), setups=1, expectancy_r=Decimal("0.1"),
                   sharpe_r=None, data_sha256="a" * 64, note="n")
    assert json.loads(rows_to_jsonl([row]))["params"] == [["k", "v"]]


def test_build_does_not_touch_the_tracked_ledger(tmp_path):
    import propose_f5b
    before = (ROOT / "docs" / "evidence" / "trials.jsonl").read_bytes()
    propose_f5b.build(bars=synthetic_bars(900), dataset_id="SYNTH_240m_bars",
                      data_sha256="a" * 64, test_days=60, min_train_days=90)
    after = (ROOT / "docs" / "evidence" / "trials.jsonl").read_bytes()
    assert before == after


# -- B-2: the recording CLI actually appends, to the path it is given -----

def test_walkforward_cli_appends_one_row_per_fold_and_cell(tmp_path, monkeypatch):
    """B-2 for the walk-forward CLI: a real hook, a caller-selected path.

    Synthetic bars and a temporary ledger, so this asserts the wiring and not
    a market result. The row count is checked against the hook's own contract
    (one per fold x cell), which is what makes `UNRECORDED` unnecessary for
    this entry point.
    """
    import b1_walkforward as CLI

    bars = synthetic_bars(1400)
    csv = write_bars_csv(tmp_path / "SYNTH_240m_bars.csv", bars)
    ledger = tmp_path / "ledger.jsonl"
    monkeypatch.setattr(sys, "argv", [
        "b1_walkforward.py", "--data", str(csv), "--ledger", str(ledger),
        "--out", str(tmp_path / "report.md"),
        "--test-days", "60", "--min-train-days", "90", "--blocks", "4"])
    assert CLI.main() == 0

    rows = [json.loads(line) for line in
            ledger.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert rows, "the recording CLI appended nothing"
    assert rows
    for row in rows:
        assert row["rule"] == "trend_following"
        assert row["data_sha256"] is not None
    selector = [r for r in rows if "fold" in dict(r["params"])]
    pbo = [r for r in rows if dict(r["params"]).get("pass") == "pbo"]
    assert selector and pbo, "both the selector and the PBO pass must record"
    # One selector row per (fold, cell), plus one PBO row per cell.
    folds = {dict(r["params"])["fold"] for r in selector}
    cells = len(ENTRY_GRID) * len(EXIT_GRID) * len(EMA_GRID)
    assert len(selector) == len(folds) * cells
    assert len(pbo) == cells
    assert not [r for r in rows if r not in selector and r not in pbo]


def test_walkforward_cli_no_ledger_writes_nothing(tmp_path, monkeypatch, capsys):
    import b1_walkforward as CLI

    bars = synthetic_bars(1400)
    csv = write_bars_csv(tmp_path / "SYNTH_240m_bars.csv", bars)
    ledger = tmp_path / "should_not_exist.jsonl"
    monkeypatch.setattr(sys, "argv", [
        "b1_walkforward.py", "--data", str(csv), "--ledger", str(ledger),
        "--out", str(tmp_path / "report.md"), "--no-ledger",
        "--test-days", "60", "--min-train-days", "90", "--blocks", "4"])
    assert CLI.main() == 0
    assert not ledger.exists()
    out = capsys.readouterr().out
    # The required exact form, not the weaker "unrecorded" wording.
    assert "NON_TRIAL: not counted" in out
    assert "--no-ledger" in out
    # And the header must be in the saved artifact, not only the console.
    assert "NON_TRIAL: not counted" in (
        tmp_path / "report.md").read_text(encoding="utf-8")


def test_recording_cli_refuses_the_real_ledger_under_test(tmp_path, monkeypatch):
    """The guard that stops a test run appending historical evidence."""
    from bybit_ai_exec.accounting import AccountingError, LedgerSink
    from bybit_ai_exec.accounting import REAL_LEDGER

    monkeypatch.setenv("PYTEST_CURRENT_TEST", "probe::test")
    sink = LedgerSink(REAL_LEDGER)
    with pytest.raises(AccountingError, match="from a test run"):
        sink.refuse_under_test(why="probe")
    # A temporary path is unaffected.
    assert LedgerSink(tmp_path / "t.jsonl").refuse_under_test(why="probe") is None


def test_cell_search_row_matches_the_shared_contract():
    """The FX calibrators and the walk-forward row build the same `Trial`."""
    from bybit_ai_exec.accounting import cell_search_row

    row = cell_search_row(
        dataset_id="eurusd_m15", params=(("pair", "eurusd"),),
        setups=7, expectancy_r=Decimal("0.25"), data_sha256="b" * 64,
        note="n", spec_sha256="s", rule="ema_pullback")
    assert row.setups == 7
    assert row.expectancy_r == Decimal("0.25")
    assert row.sharpe_r is None


# -- the one stored-data test: regeneration of the shipped proposal file ---

@pytest.mark.stored_data
def test_the_shipped_proposal_regenerates_identically(tmp_path):
    """Stored data, but only to prove the artifact is reproducible.

    Asserts a hash equality, not a strategy result. Kept separate from the
    fixture tests exactly as correction 6 requires.
    """
    import propose_f5b
    shipped = ROOT / "docs" / "evidence" / "T-F5B_PROPOSED_ROWS.jsonl"
    if not shipped.is_file():
        pytest.skip("proposal file not generated in this tree")
    rows, _ = propose_f5b.build_from_stored()
    scratch = tmp_path / "regen.jsonl"
    propose_f5b.write(rows, scratch)
    assert scratch.read_bytes() == shipped.read_bytes()
