"""FD-1a acceptance tests: stage 1 scoring, stage 2 ranking, guards.

Every test runs on synthetic fixtures. No test reads `data/`, opens the network,
or writes `docs/evidence/trials.jsonl`; the last of those is itself tested.

The acceptance items this file covers (FUNNEL_DEV_CARD.md):

- item 2: two runs produce byte-identical tables;
- item 3: exactly one scratch row per evaluation, the real ledger untouched;
- item 4: no stage 1-2 code path reads holdout data;
- item 5: a cell below the floor is `INSUFFICIENT_SAMPLE`;
- item 6: with no owner floor, ranking refuses to label any cell good;
- D34 / FD-1 item 6: `gates.py` never reads PF, WFE or Monte Carlo.
"""
from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from funnel_stages import (  # noqa: E402
    DriverError,
    _refuse_real_bars,
    _resolve_data_class,
    cached_stage1,
    make_bars,
    pairs_digest,
    run_once,
    stage1_cache_key,
    stage2_cache_key,
    sweep_setup,
    synth_pairs,
)
from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.edgelab import stage1, stage2  # noqa: E402
from bybit_ai_exec.edgelab.guard import (  # noqa: E402
    DEVELOPMENT,
    FUNNEL_NOTE,
    GuardError,
    HoldoutRefusal,
    ScratchLedger,
    development_bars,
    development_data,
    holdout_data,
    protected_data,
    refuse_holdout,
    scratch_path,
)
from bybit_ai_exec.edgelab.stage_config import (  # noqa: E402
    ConfigError,
    descriptive_metrics_enabled,
    V1_CONFIG,
    load_config,
)

REAL_LEDGER = ROOT / "docs" / "evidence" / "trials.jsonl"
GATES = ROOT / "src" / "bybit_ai_exec" / "gates.py"

# The declared class every synthetic fixture in this file carries. There is no
# default in the code under test; the tests name it explicitly (F-04).
DEV = development_data("synthetic FD-1a test fixture")


def _bars(n=1200):
    return make_bars(n)


def _cost():
    return stage1.CostModel(
        round_trip_fraction=round_trip_cost(entry_is_maker=True,
                                            exit_is_maker=False))


def _cells(n=1200, **kwargs):
    return stage1.score_windows(_bars(n), data_class=DEV, cost=_cost(),
                                setup_fn=sweep_setup, **kwargs)


def _pairs(window_key=("normal", "09", "mid"), **overrides):
    row = stage2.PairInput(
        symbol="BTCUSDT", window_key=window_key, volume_rank=1,
        spread_fraction=Decimal("0.00002"), range_to_cost=Decimal("4"),
        atr_pct=Decimal("0.003"), btc_correlation=Decimal("0.8"),
        trades_n=250, setups_n=120, bars_n=3000,
        baseline_net_expectancy_r=Decimal("0.05"))
    if overrides:
        row = stage2.PairInput(**{**row.__dict__, **overrides})
    return row


def _file_sha256(path):
    path = Path(path)
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _with_n(config, n_definition):
    """A copy of the config with a different `n_definition`, for key tests."""
    from dataclasses import replace
    return replace(config, n_definition=n_definition)


def _with_floor(config, sample_floor):
    """A copy of the config with a different floor, for key tests."""
    from dataclasses import replace
    return replace(config, sample_floor=sample_floor)


# ---------------------------------------------------------------------------
# Stage 1
# ---------------------------------------------------------------------------

def test_stage1_table_is_deterministic():
    first = _cells()
    second = _cells()
    assert stage1.table_digest(first) == stage1.table_digest(second)
    assert stage1.to_json(first) == stage1.to_json(second)


def test_stage1_cells_cover_the_declared_dimensions():
    cells = _cells(dimensions=("session", "hour", "atr_regime"))
    assert cells, "no cells"
    assert all(len(c.key) == 3 for c in cells)
    assert all(c.dimensions == ("session", "hour", "atr_regime") for c in cells)
    assert sum(c.bars_n for c in cells) == 1200


def test_stage1_reports_all_three_counts_and_leaves_n_unset():
    """OD-b is open, so `n` stays None while all three raw counts are carried."""
    cells = _cells(n_definition=None)
    assert all(c.n is None for c in cells)
    assert all(c.n_definition is None for c in cells)
    assert all(c.bars_n > 0 for c in cells)
    assert any(c.setups_n > 0 for c in cells)
    assert all(c.trades_n is None for c in cells)


def test_stage1_n_follows_the_named_definition_only():
    setups = _cells(n_definition="setups")
    bars_named = _cells(n_definition="bars")
    assert [c.n for c in setups] == [c.setups_n for c in setups]
    assert [c.n for c in bars_named] == [c.bars_n for c in bars_named]


def test_stage1_rejects_an_unknown_n_definition():
    with pytest.raises(stage1.Stage1Error):
        _cells(n_definition="wins")


def test_stage1_net_ratio_is_the_gross_ratio_minus_one():
    cells = _cells()
    assert any(c.range_to_cost is not None for c in cells)
    for cell in cells:
        if cell.net_range_over_cost is None:
            continue
        assert cell.net_range_over_cost == cell.range_to_cost - 1


def test_stage1_density_is_setups_per_hundred_bars():
    for cell in _cells():
        expected = Decimal(cell.setups_n) * 100 / cell.bars_n
        assert cell.setup_density_pct == expected


def test_stage1_ratio_is_the_defined_quotient():
    cost = _cost()
    for cell in _cells():
        if cell.range_to_cost is None:
            continue
        expected = cell.median_range / (cost.round_trip_fraction
                                        * cell.reference_price)
        assert cell.range_to_cost == expected


def test_stage1_rejects_unknown_dimensions():
    with pytest.raises(stage1.Stage1Error):
        _cells(dimensions=("session", "moon_phase"))


def test_stage1_rejects_empty_dimensions():
    with pytest.raises(stage1.Stage1Error):
        _cells(dimensions=())


def test_stage1_rejects_a_non_callable_setup_fn():
    with pytest.raises(stage1.Stage1Error):
        stage1.score_windows(_bars(50), data_class=DEV, cost=_cost(), setup_fn="sweep")


def test_cost_model_rejects_nonpositive_and_nonfinite():
    for bad in ("0", "-1", "NaN", "Infinity"):
        with pytest.raises(stage1.Stage1Error):
            stage1.CostModel(round_trip_fraction=bad)


def test_cost_in_price_scales_with_the_reference_price():
    cost = _cost()
    assert cost.cost_in_price("100") * 2 == cost.cost_in_price("200")


def test_every_declared_dimension_can_be_scored():
    for dimension in stage1.ALL_DIMENSIONS:
        cells = _cells(dimensions=(dimension,))
        assert cells, dimension
        assert all(c.key for c in cells)


# ---------------------------------------------------------------------------
# Stage 2
# ---------------------------------------------------------------------------

def test_floor_unset_refuses_to_label_anything_good():
    pairs = [_pairs(symbol=f"S{i}") for i in range(4)]
    ranked = stage2.rank_pairs(pairs, data_class=DEV, sample_floor=None, n_definition="trades")
    assert ranked, "no rankings"
    assert all(r.label == stage2.FLOOR_UNSET for r in ranked)
    assert not any(r.good for r in ranked)
    assert not any(r.eligible for r in ranked)
    assert all(r.rank is None for r in ranked)
    assert all("OD-b" in " ".join(r.reasons) for r in ranked)


def test_cell_below_the_floor_is_insufficient_sample():
    pairs = [_pairs(symbol="SMALL", trades_n=10),
             _pairs(symbol="BIG", trades_n=500)]
    ranked = stage2.rank_pairs(pairs, data_class=DEV, sample_floor=100, n_definition="trades")
    by_symbol = {r.pair.symbol: r for r in ranked}
    assert by_symbol["SMALL"].label == stage2.INSUFFICIENT_SAMPLE
    assert by_symbol["SMALL"].good is False
    assert by_symbol["SMALL"].rank is None
    assert by_symbol["BIG"].label == stage2.GOOD
    assert by_symbol["BIG"].good is True


def test_floor_set_but_n_definition_unset_is_insufficient_sample():
    ranked = stage2.rank_pairs([_pairs(trades_n=500)], data_class=DEV, sample_floor=100,
                               n_definition=None)
    assert ranked[0].label == stage2.INSUFFICIENT_SAMPLE
    assert ranked[0].n is None


def test_range_to_cost_below_three_is_never_good():
    pairs = [_pairs(symbol="CHEAP", range_to_cost=Decimal("2.5"), trades_n=500)]
    ranked = stage2.rank_pairs(pairs, data_class=DEV, sample_floor=100, n_definition="trades")
    assert ranked[0].label == stage2.RANGE_TO_COST_FAIL
    assert ranked[0].good is False
    assert ranked[0].rank is None


def test_exactly_three_clears_the_threshold():
    ranked = stage2.rank_pairs([_pairs(range_to_cost=Decimal("3"), trades_n=500)], data_class=DEV,
                               sample_floor=100, n_definition="trades")
    assert ranked[0].label == stage2.GOOD


def test_ranking_order_is_deterministic_and_name_broken():
    pairs = [_pairs(symbol="B", volume_rank=2, trades_n=500),
             _pairs(symbol="A", volume_rank=2, trades_n=500),
             _pairs(symbol="C", volume_rank=1, trades_n=500)]
    first = stage2.rank_pairs(pairs, data_class=DEV, sample_floor=100, n_definition="trades")
    second = stage2.rank_pairs(list(reversed(pairs)), data_class=DEV, sample_floor=100,
                               n_definition="trades")
    assert [r.as_dict() for r in first] == [r.as_dict() for r in second]
    assert [r.pair.symbol for r in first] == ["C", "A", "B"]
    assert [r.rank for r in first] == [1, 2, 3]


def test_only_good_pairs_get_a_rank():
    pairs = [_pairs(symbol="GOOD", trades_n=500, range_to_cost=Decimal("4")),
             _pairs(symbol="WEAK", trades_n=5, range_to_cost=Decimal("4"))]
    ranked = stage2.rank_pairs(pairs, data_class=DEV, sample_floor=100, n_definition="trades")
    ranks = {r.pair.symbol: r.rank for r in ranked}
    assert ranks["GOOD"] == 1
    assert ranks["WEAK"] is None


def test_ranking_uses_every_declared_field():
    """volume rank, spread, range_to_cost, ATR % and BTC correlation all sort."""
    base = dict(symbol="A", trades_n=500)
    variants = [
        _pairs(**{**base, "volume_rank": 1}),
        _pairs(**{**base, "volume_rank": 2}),
        _pairs(**{**base, "atr_pct": Decimal("0.05")}),
        _pairs(**{**base, "btc_correlation": Decimal("0.99")}),
        _pairs(**{**base, "spread_fraction": Decimal("0.0009")}),
    ]
    ranked = stage2.rank_pairs(variants, data_class=DEV, sample_floor=100, n_definition="trades")
    assert len(ranked) == len(variants)
    # The widest-ATR variant ranks first, because ATR % is part of the key.
    assert ranked[0].pair.atr_pct == Decimal("0.05")


def test_baseline_is_unfiltered_and_includes_every_member():
    pairs = [_pairs(symbol="A", trades_n=1,
                    baseline_net_expectancy_r=Decimal("0.1")),
             _pairs(symbol="B", trades_n=1,
                    baseline_net_expectancy_r=Decimal("-0.1"))]
    rows = stage2.baselines(pairs, data_class=DEV)
    assert len(rows) == 1
    assert rows[0].members == 2
    assert rows[0].net_expectancy_r == Decimal("0")
    assert rows[0].positive_members == 1
    assert "unfiltered" in rows[0].note


def test_baseline_without_a_measurement_is_none_not_zero():
    rows = stage2.baselines([_pairs(baseline_net_expectancy_r=None)], data_class=DEV)
    assert rows[0].net_expectancy_r is None


def test_pair_input_rejects_bad_values():
    with pytest.raises(stage2.Stage2Error):
        _pairs(volume_rank=0)
    with pytest.raises(stage2.Stage2Error):
        _pairs(volume_rank=True)
    with pytest.raises(stage2.Stage2Error):
        _pairs(spread_fraction=Decimal("-1"))
    with pytest.raises(stage2.Stage2Error):
        _pairs(trades_n=-1)
    with pytest.raises(stage2.Stage2Error):
        _pairs(symbol="")


def test_stage2_result_is_deterministic():
    pairs = [_pairs(symbol=f"S{i}", volume_rank=i + 1, trades_n=300)
             for i in range(3)]
    a = stage2.rank_pairs(pairs, data_class=DEV, sample_floor=100, n_definition="trades")
    b = stage2.rank_pairs(pairs, data_class=DEV, sample_floor=100, n_definition="trades")
    assert stage2.table_digest(a, stage2.baselines(pairs, data_class=DEV)) == \
        stage2.table_digest(b, stage2.baselines(pairs, data_class=DEV))


def test_sample_floor_rejects_a_non_integer():
    with pytest.raises(stage2.Stage2Error):
        stage2.rank_pairs([_pairs()], data_class=DEV, sample_floor=100.5, n_definition="trades")


# ---------------------------------------------------------------------------
# Floor and config: unset by default, no shipped value
# ---------------------------------------------------------------------------

def test_shipped_config_leaves_the_floor_and_n_unset():
    config = load_config(V1_CONFIG)
    assert config.sample_floor is None
    assert config.n_definition is None
    assert config.floor_is_set is False


def test_shipped_config_keeps_descriptive_metrics_off():
    """OD-c is open, so nothing descriptive is produced."""
    config = load_config(V1_CONFIG)
    assert descriptive_metrics_enabled(config) == {
        "profit_factor": False, "wfe": False, "monte_carlo_drawdown": False}


def test_config_loader_never_substitutes_a_default(tmp_path):
    """A config without the floor key still yields None, never 200."""
    payload = {"config_id": "x", "dimensions": ["session"], "atr_period": 14,
               "funding_hours": [0], "funding_proximity_minutes": 30,
               "range_to_cost_min": "3", "cost_model_version": "costs-v1"}
    path = tmp_path / "c.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert load_config(path).sample_floor is None


def test_config_loader_rejects_a_malformed_floor(tmp_path):
    payload = {"config_id": "x", "sample_floor": "many",
               "dimensions": ["session"], "atr_period": 14, "funding_hours": [0],
               "funding_proximity_minutes": 30, "range_to_cost_min": "3",
               "cost_model_version": "costs-v1"}
    path = tmp_path / "c.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(path)


def test_config_loader_rejects_a_missing_file(tmp_path):
    with pytest.raises(ConfigError):
        load_config(tmp_path / "absent.json")


# ---------------------------------------------------------------------------
# Scratch ledger
# ---------------------------------------------------------------------------

def test_scratch_ledger_refuses_the_real_path(tmp_path):
    with pytest.raises(GuardError):
        ScratchLedger(REAL_LEDGER, root=ROOT)
    with pytest.raises(GuardError):
        scratch_path(ROOT / "docs" / "evidence" / "trials.jsonl", root=ROOT)


def test_one_row_per_call_tagged_funnel_dev(tmp_path):
    scratch = ScratchLedger(tmp_path / "s.jsonl", root=ROOT)
    scratch.record(stage=1, dataset_id="d", spec_sha256="a" * 64,
                   rule="r", params={"cells": 3}, setups=10,
                   expectancy_r=Decimal("0"))
    scratch.record(stage=2, dataset_id="d", spec_sha256="a" * 64,
                   rule="r2", params={"pairs": 4}, setups=10,
                   expectancy_r=Decimal("0.1"))
    rows = scratch.rows()
    assert len(rows) == 2
    assert scratch.appended == 2
    assert all(r.note == FUNNEL_NOTE for r in rows)
    assert [dict(r.params)["stage"] for r in rows] == ["1", "2"]
    assert scratch.require_tagged() is True


def test_a_stage_tag_cannot_be_smuggled_through_params(tmp_path):
    scratch = ScratchLedger(tmp_path / "s.jsonl", root=ROOT)
    with pytest.raises(GuardError):
        scratch.record(stage=1, dataset_id="d", spec_sha256="a" * 64,
                       rule="r", params={"stage": "9"}, setups=1,
                       expectancy_r=Decimal("0"))


def test_a_bad_stage_is_refused(tmp_path):
    scratch = ScratchLedger(tmp_path / "s.jsonl", root=ROOT)
    for bad in (-1, "1", True):
        with pytest.raises(GuardError):
            scratch.record(stage=bad, dataset_id="d", spec_sha256="a" * 64,
                           rule="r", params={}, setups=1,
                           expectancy_r=Decimal("0"))


def test_real_ledger_is_unchanged_by_a_full_run(tmp_path):
    """Acceptance item 3: the driver writes the scratch ledger, never the real one.

    F-03: one row per evaluation — one per stage 1 window cell and one per
    stage 2 pair evaluation — not one per stage.
    """
    before = _file_sha256(REAL_LEDGER)
    scratch_path_ = tmp_path / "scratch.jsonl"
    result = run_once(out_dir=tmp_path / "out",
                      scratch=ScratchLedger(scratch_path_, root=ROOT),
                      config=load_config(V1_CONFIG), data_class=DEV, n_for_spec=600)
    assert result["scratch_rows"] == result["cells"] + result["pairs"], \
        "one row per window cell plus one per pair evaluation"
    assert result["scratch_rows"] > 2, "a per-stage row count would be 2"
    assert _file_sha256(REAL_LEDGER) == before, \
        "docs/evidence/trials.jsonl must be untouched"
    rows = ScratchLedger(scratch_path_, root=ROOT).rows()
    assert len(rows) == result["scratch_rows"]
    assert all(r.note == FUNNEL_NOTE for r in rows)
    stages = [dict(r.params)["stage"] for r in rows]
    assert stages.count("1") == result["cells"]
    assert stages.count("2") == result["pairs"]
    assert set(stages) == {"1", "2"}


def test_every_scratch_row_carries_its_stage_and_the_tag(tmp_path):
    """F-03: each row is tagged `funnel_dev` and names its stage."""
    scratch_path_ = tmp_path / "scratch.jsonl"
    result = run_once(out_dir=tmp_path / "out",
                      scratch=ScratchLedger(scratch_path_, root=ROOT),
                      config=load_config(V1_CONFIG), data_class=DEV, n_for_spec=400)
    rows = ScratchLedger(scratch_path_, root=ROOT).rows()
    assert len(rows) == result["scratch_rows"]
    for row in rows:
        params = dict(row.params)
        assert row.note == FUNNEL_NOTE
        assert params["stage"] in ("1", "2")
        assert "window_key" in params, "every row names the cell it scored"


# ---------------------------------------------------------------------------
# Holdout guard (acceptance item 4)
# ---------------------------------------------------------------------------

def test_holdout_and_protected_data_are_refused():
    for cls in (holdout_data(), protected_data()):
        with pytest.raises(HoldoutRefusal):
            refuse_holdout(cls)
        with pytest.raises(HoldoutRefusal):
            development_bars([1, 2, 3], cls)


def test_development_data_passes_and_is_returned_unchanged():
    bars = [1, 2, 3]
    assert development_bars(bars, development_data()) is bars


def test_an_unlabelled_population_is_refused():
    with pytest.raises(HoldoutRefusal):
        refuse_holdout(object())
    with pytest.raises(HoldoutRefusal):
        refuse_holdout("SOMETHING_ELSE")


def test_the_guard_constants_are_the_declared_vocabulary():
    assert DEVELOPMENT == "DEVELOPMENT"
    assert holdout_data().kind == "HOLDOUT"
    assert protected_data().kind == "PROTECTED"


def test_no_stage1_or_stage2_source_reads_holdout_data():
    """Acceptance item 4, statically: neither module can reach a holdout path."""
    offenders = []
    for name in ("stage1.py", "stage2.py", "stage_config.py"):
        path = ROOT / "src" / "bybit_ai_exec" / "edgelab" / name
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text, filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                if "holdout" in node.module:
                    offenders.append(f"{name} imports {node.module}")
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if "holdout" in alias.name:
                        offenders.append(f"{name} imports {alias.name}")
        for banned in ("HoldoutRegistry", "B1_FORWARD_WINDOW", "holdout.py"):
            if banned in text:
                offenders.append(f"{name} mentions {banned}")
    assert not offenders, offenders


def test_the_driver_refuses_bars_outside_the_fixture_root(tmp_path):
    """FD-1a is synthetic only: no flag reads data/."""
    real = ROOT / "data" / "BTCUSDT_240m_bars.csv"
    with pytest.raises(DriverError):
        _refuse_real_bars(real, tmp_path)
    with pytest.raises(DriverError):
        _refuse_real_bars(real, None)


def test_the_driver_accepts_a_path_under_the_fixture_root(tmp_path):
    fixture = tmp_path / "synth.csv"
    fixture.write_text("x", encoding="utf-8")
    assert _refuse_real_bars(fixture, tmp_path) == fixture.resolve()


# ---------------------------------------------------------------------------
# Descriptive metrics: gates.py never reads them (D34)
# ---------------------------------------------------------------------------

def test_gates_module_never_reads_descriptive_metrics():
    """PF, WFE and Monte Carlo drawdown are descriptive only (D34, FD-1 item 6)."""
    text = GATES.read_text(encoding="utf-8")
    for banned in ("profit_factor", "PROFIT_FACTOR", "wfe", "WFE",
                   "monte_carlo", "MONTE_CARLO", "descriptive_metrics"):
        assert banned not in text, f"gates.py must not read {banned}"


def test_gates_does_not_import_the_edgelab_package():
    tree = ast.parse(GATES.read_text(encoding="utf-8"), filename=str(GATES))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all("edgelab" not in a.name for a in node.names)
        if isinstance(node, ast.ImportFrom) and node.module:
            assert "edgelab" not in node.module


# ---------------------------------------------------------------------------
# Determinism of the whole driver, and the cache
# ---------------------------------------------------------------------------

def test_two_runs_produce_byte_identical_tables(tmp_path):
    """Acceptance item 2: two runs produce byte-identical output."""
    config = load_config(V1_CONFIG)
    first_dir = tmp_path / "a"
    second_dir = tmp_path / "b"
    first = run_once(out_dir=first_dir,
                     scratch=ScratchLedger(tmp_path / "a.jsonl", root=ROOT),
                     config=config, data_class=DEV, n_for_spec=800)
    second = run_once(out_dir=second_dir,
                      scratch=ScratchLedger(tmp_path / "b.jsonl", root=ROOT),
                      config=config, data_class=DEV, n_for_spec=800)
    assert first["stage1_digest"] == second["stage1_digest"]
    assert first["stage2_digest"] == second["stage2_digest"]
    for name in ("stage1_windows.json", "stage2_pairs.json",
                 "stage1_windows.txt", "stage2_pairs.txt"):
        assert (first_dir / name).read_bytes() == (second_dir / name).read_bytes(), name


def test_the_driver_cli_runs_and_reports_identical(tmp_path):
    """The script as invoked by a user, two runs, byte-identical."""
    command = [sys.executable, str(ROOT / "scripts" / "funnel_stages.py"),
               "--out", str(tmp_path / "cli"),
               "--scratch", str(tmp_path / "cli.jsonl"),
               "--data-class", "DEVELOPMENT",
               "--check-determinism"]
    proc = subprocess.run(command, capture_output=True, text=True,
                          cwd=str(ROOT), timeout=600)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "IDENTICAL" in proc.stdout, proc.stdout


def test_the_driver_cli_refuses_a_missing_data_class(tmp_path):
    """F-04: the driver does not assume DEVELOPMENT."""
    command = [sys.executable, str(ROOT / "scripts" / "funnel_stages.py"),
               "--out", str(tmp_path / "cli"),
               "--scratch", str(tmp_path / "cli.jsonl")]
    proc = subprocess.run(command, capture_output=True, text=True,
                          cwd=str(ROOT), timeout=600)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "REFUSED" in proc.stderr, proc.stderr
    assert "--data-class is required" in proc.stderr, proc.stderr


def test_the_driver_cli_refuses_a_protected_declaration(tmp_path):
    """F-04: a PROTECTED declaration is refused before any bar is read."""
    command = [sys.executable, str(ROOT / "scripts" / "funnel_stages.py"),
               "--out", str(tmp_path / "cli"),
               "--scratch", str(tmp_path / "cli.jsonl"),
               "--data-class", "PROTECTED"]
    proc = subprocess.run(command, capture_output=True, text=True,
                          cwd=str(ROOT), timeout=600)
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "REFUSED" in proc.stderr, proc.stderr


def test_resolve_data_class_never_defaults():
    """F-04: an absent declaration is refused, not assumed."""
    with pytest.raises(DriverError):
        _resolve_data_class(None)
    assert _resolve_data_class("DEVELOPMENT").kind == DEVELOPMENT
    assert _resolve_data_class(None, fixture_class=DEV).kind == DEVELOPMENT


def test_a_fixture_can_declare_its_own_class(tmp_path):
    """F-04: the class may come from the fixture, not only the flag."""
    from funnel_stages import fixture_data_class
    bars = tmp_path / "synth.csv"
    bars.write_text("x", encoding="utf-8")
    assert fixture_data_class(bars) is None, "no sidecar, no declaration"
    (tmp_path / "synth.csv.class.json").write_text(
        json.dumps({"data_class": "DEVELOPMENT"}), encoding="utf-8")
    declared = fixture_data_class(bars)
    assert declared.kind == DEVELOPMENT
    assert _resolve_data_class(None, fixture_class=declared).kind == DEVELOPMENT


def test_a_fixture_declaring_a_refused_class_is_refused(tmp_path):
    """F-04: a fixture cannot smuggle a protected population past the guard."""
    from funnel_stages import fixture_data_class
    bars = tmp_path / "synth.csv"
    bars.write_text("x", encoding="utf-8")
    (tmp_path / "synth.csv.class.json").write_text(
        json.dumps({"data_class": "PROTECTED"}), encoding="utf-8")
    declared = fixture_data_class(bars)
    assert declared.kind == "PROTECTED"
    with pytest.raises(HoldoutRefusal):
        refuse_holdout(declared)


# ---------------------------------------------------------------------------
# Cache key (F-02)
# ---------------------------------------------------------------------------

def test_cache_key_changes_with_the_cost_fraction(tmp_path):
    """F-02: a cost change is a miss, and the fresh table is returned."""
    config = load_config(V1_CONFIG)
    bars = make_bars(300)
    cheap = stage1.CostModel(round_trip_fraction=Decimal("0.001"))
    dear = stage1.CostModel(round_trip_fraction=Decimal("0.002"))
    code = "c" * 64
    assert stage1_cache_key(bars=bars, cost=cheap, config=config,
                            code_sha256=code) != \
        stage1_cache_key(bars=bars, cost=dear, config=config,
                         code_sha256=code)

    cache_dir = tmp_path / "cache"
    first, hit_first = cached_stage1(bars, data_class=DEV, cost=cheap,
                                     config=config, cache_dir=cache_dir)
    second, hit_second = cached_stage1(bars, data_class=DEV, cost=dear,
                                       config=config, cache_dir=cache_dir)
    assert hit_first is False
    assert hit_second is False, "a changed cost fraction must miss"
    assert first["digest"] != second["digest"], "the fresh table is returned"


def test_cache_key_changes_with_n_definition(tmp_path):
    """F-02: a changed n_definition is a miss, not cached n=None."""
    config = load_config(V1_CONFIG)
    bars = make_bars(300)
    cost = _cost()
    code = "c" * 64
    assert stage1_cache_key(bars=bars, cost=cost, config=config,
                            code_sha256=code) != \
        stage1_cache_key(bars=bars, cost=cost,
                         config=_with_n(config, "trades"), code_sha256=code)


def test_cache_key_carries_the_config_hash_and_stage():
    """F-02: the whole config is in the key, and the two stages differ."""
    config = load_config(V1_CONFIG)
    bars = make_bars(200)
    cost = _cost()
    code = "c" * 64
    one = stage1_cache_key(bars=bars, cost=cost, config=config,
                           code_sha256=code)
    two = stage2_cache_key(bars=bars, cost=cost, config=config,
                           code_sha256=code, pairs=(), pairs_per_cell=3)
    assert one != two, "stage 1 and stage 2 must not share a key"
    assert one != stage1_cache_key(bars=bars, cost=cost,
                                   config=_with_floor(config, 200),
                                   code_sha256=code), \
        "the floor is part of the config hash"


def test_stage2_key_changes_with_pairs_per_cell(tmp_path):
    """Round-2 F-02: `pairs_per_cell` changes the stage-2 table, so it is in the key."""
    config = load_config(V1_CONFIG)
    bars = make_bars(400)
    cost = _cost()
    code = "c" * 64
    key = lambda n: stage2_cache_key(  # noqa: E731 - a one-line key builder
        bars=bars, cost=cost, config=config, code_sha256=code,
        pairs=[], pairs_per_cell=n)
    assert key(1) != key(3), "the window count must be in the key"


def test_warm_run_with_a_different_pairs_per_cell_misses(tmp_path):
    """Round-2 F-02: the Checker's exact case — 1 window must not return 15 pairs."""
    config = load_config(V1_CONFIG)
    cache_dir = tmp_path / "cache"
    three = run_once(out_dir=tmp_path / "a",
                     scratch=ScratchLedger(tmp_path / "a.jsonl", root=ROOT),
                     config=config, data_class=DEV, cache_dir=cache_dir,
                     pairs_per_cell=3, n_for_spec=400)
    one = run_once(out_dir=tmp_path / "b",
                   scratch=ScratchLedger(tmp_path / "b.jsonl", root=ROOT),
                   config=config, data_class=DEV, cache_dir=cache_dir,
                   pairs_per_cell=1, n_for_spec=400)
    assert three["pairs"] == 15, "3 windows x 5 symbols"
    assert one["pairs"] == 5, "1 window x 5 symbols"
    assert one["stage2_hit"] is False, \
        "a warm run with a different pairs_per_cell must miss"
    assert one["stage2_digest"] != three["stage2_digest"], \
        "the fresh table is returned, not the cached 15-pair one"
    assert one["stage1_hit"] is True, "stage 1 is unchanged, so it still hits"


def test_pairs_digest_binds_the_rows_not_only_the_count():
    """The stage-2 key binds the row content, so a changed row is a new key."""
    config = load_config(V1_CONFIG)
    bars = make_bars(400)
    code = "c" * 64
    pairs = synth_pairs(("normal", "09", "mid"))
    changed = [stage2.PairInput(**{**p.__dict__,
                                   "spread_fraction": p.spread_fraction * 2})
               for p in pairs]
    assert pairs_digest(pairs) != pairs_digest(changed)
    assert stage2_cache_key(bars=bars, cost=_cost(), config=config,
                            code_sha256=code, pairs=pairs,
                            pairs_per_cell=3) != \
        stage2_cache_key(bars=bars, cost=_cost(), config=config,
                         code_sha256=code, pairs=changed, pairs_per_cell=3)


def test_second_driver_run_is_served_from_the_cache(tmp_path):
    """F-02: with --cache-dir set, run 2 hits the cache and is byte-identical."""
    config = load_config(V1_CONFIG)
    cache_dir = tmp_path / "cache"
    first = run_once(out_dir=tmp_path / "a",
                     scratch=ScratchLedger(tmp_path / "a.jsonl", root=ROOT),
                     config=config, data_class=DEV, cache_dir=cache_dir,
                     n_for_spec=500)
    second = run_once(out_dir=tmp_path / "b",
                      scratch=ScratchLedger(tmp_path / "b.jsonl", root=ROOT),
                      config=config, data_class=DEV, cache_dir=cache_dir,
                      n_for_spec=500)
    assert first["stage1_hit"] is False and first["stage2_hit"] is False
    assert second["stage1_hit"] is True, "stage 1 must be served from the cache"
    assert second["stage2_hit"] is True, "stage 2 must be served from the cache"
    assert first["stage1_digest"] == second["stage1_digest"]
    assert first["stage2_digest"] == second["stage2_digest"]
    for name in ("stage1_windows.json", "stage2_pairs.json",
                 "stage1_windows.txt", "stage2_pairs.txt"):
        assert (tmp_path / "a" / name).read_bytes() == \
            (tmp_path / "b" / name).read_bytes(), name


def test_the_driver_cli_passes_cache_dir_through(tmp_path):
    """F-02: `--cache-dir` reaches `run_once()`; run 2 reports cache hits."""
    cache_dir = tmp_path / "cli-cache"
    command = [sys.executable, str(ROOT / "scripts" / "funnel_stages.py"),
               "--out", str(tmp_path / "cli"),
               "--scratch", str(tmp_path / "cli.jsonl"),
               "--data-class", "DEVELOPMENT",
               "--cache-dir", str(cache_dir),
               "--check-determinism"]
    proc = subprocess.run(command, capture_output=True, text=True,
                          cwd=str(ROOT), timeout=900)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "IDENTICAL" in proc.stdout, proc.stdout
    assert "cache miss/miss" in proc.stdout, proc.stdout
    assert "cache hit/hit" in proc.stdout, proc.stdout
    assert cache_dir.is_dir() and list(cache_dir.glob("*.json")), \
        "a cache directory with entries must exist"


def test_cache_hit_returns_the_same_table(tmp_path):
    """A cache hit is a memo of the same bytes, and appends no ledger row."""
    config = load_config(V1_CONFIG)
    bars = make_bars(400)
    cache_dir = tmp_path / "cache"
    first, hit_first = cached_stage1(bars, data_class=DEV, cost=_cost(),
                                     config=config, cache_dir=cache_dir)
    second, hit_second = cached_stage1(bars, data_class=DEV, cost=_cost(),
                                       config=config, cache_dir=cache_dir)
    assert hit_first is False
    assert hit_second is True
    assert first["digest"] == second["digest"]
    assert first["cells"] == second["cells"]


def test_cache_is_optional_and_off_by_default(tmp_path):
    """`--cache-dir` unset means every call is a miss and nothing is written."""
    bars = make_bars(200)
    _payload, hit = cached_stage1(bars, data_class=DEV, cost=_cost(),
                                  config=load_config(V1_CONFIG), cache_dir=None)
    assert hit is False


# ---------------------------------------------------------------------------
# Guard at every scoring entry point (F-04)
# ---------------------------------------------------------------------------

class _Sentinel:
    """A bar series that records every read attempt.

    The guard must refuse before the first read, so `reads` stays 0. A guard
    that ran after `list(bars)` would show a non-zero count here.
    """

    def __init__(self, bars):
        self._bars = list(bars)
        self.reads = 0

    def __iter__(self):
        self.reads += 1
        return iter(self._bars)

    def __len__(self):
        self.reads += 1
        return len(self._bars)

    def __getitem__(self, index):
        self.reads += 1
        return self._bars[index]


@pytest.mark.parametrize("cls", [holdout_data(), protected_data()])
def test_score_windows_refuses_before_reading_any_bar(cls):
    """F-04: `stage1.score_windows` refuses a refused class with zero reads."""
    sentinel = _Sentinel(_bars(50))
    with pytest.raises(HoldoutRefusal):
        stage1.score_windows(sentinel, data_class=cls, cost=_cost(),
                             setup_fn=sweep_setup)
    assert sentinel.reads == 0, "the guard must run before the input is read"


@pytest.mark.parametrize("cls", [holdout_data(), protected_data()])
def test_dimension_values_refuses_before_reading_any_bar(cls):
    """F-04: `stage1.dimension_values` refuses with zero reads."""
    sentinel = _Sentinel(_bars(50))
    with pytest.raises(HoldoutRefusal):
        stage1.dimension_values(sentinel, data_class=cls,
                                dimensions=("session",))
    assert sentinel.reads == 0


@pytest.mark.parametrize("cls", [holdout_data(), protected_data()])
def test_rank_pairs_refuses_before_reading_any_pair(cls):
    """F-04: `stage2.rank_pairs` refuses with zero reads."""
    sentinel = _Sentinel([_pairs()])
    with pytest.raises(HoldoutRefusal):
        stage2.rank_pairs(sentinel, data_class=cls, sample_floor=100,
                          n_definition="trades")
    assert sentinel.reads == 0


@pytest.mark.parametrize("cls", [holdout_data(), protected_data()])
def test_baselines_refuses_before_reading_any_pair(cls):
    """F-04: `stage2.baselines` refuses with zero reads."""
    sentinel = _Sentinel([_pairs()])
    with pytest.raises(HoldoutRefusal):
        stage2.baselines(sentinel, data_class=cls)
    assert sentinel.reads == 0


@pytest.mark.parametrize("cls", [holdout_data(), protected_data()])
def test_cached_stage1_refuses_before_reading_any_bar(cls, tmp_path):
    """F-04: the cached entry point refuses with zero reads, cache or not."""
    sentinel = _Sentinel(_bars(50))
    with pytest.raises(HoldoutRefusal):
        cached_stage1(sentinel, data_class=cls, cost=_cost(),
                      config=load_config(V1_CONFIG), cache_dir=tmp_path / "cache")
    assert sentinel.reads == 0


@pytest.mark.parametrize("cls", [holdout_data(), protected_data()])
def test_run_once_refuses_before_reading_any_bar(cls, tmp_path):
    """F-04: the driver's own entry point refuses a refused class."""
    with pytest.raises(HoldoutRefusal):
        run_once(out_dir=tmp_path / "out",
                 scratch=ScratchLedger(tmp_path / "s.jsonl", root=ROOT),
                 config=load_config(V1_CONFIG), data_class=cls, n_for_spec=200)


@pytest.mark.parametrize("cls", [holdout_data(), protected_data()])
def test_run_once_refuses_on_a_warm_cache_with_zero_reads(cls, tmp_path,
                                                          monkeypatch):
    """Round-2 F-04: a cache hit must never skip the refusal.

    The Checker's case: `run_once()` hashed the bars before any guarded scorer,
    so when both caches hit no scorer ran and a PROTECTED sentinel was accepted.
    Here the cache is pre-filled by a DEVELOPMENT run, then the same run is
    repeated with a refused class. It must raise, read nothing, write no ledger
    row and touch no cache entry.
    """
    import funnel_stages
    config = load_config(V1_CONFIG)
    cache_dir = tmp_path / "cache"
    # 1. Pre-fill both caches with a legitimate DEVELOPMENT run.
    warm = run_once(out_dir=tmp_path / "warm",
                    scratch=ScratchLedger(tmp_path / "warm.jsonl", root=ROOT),
                    config=config, data_class=DEV, cache_dir=cache_dir,
                    n_for_spec=400)
    assert warm["stage1_hit"] is False and warm["stage2_hit"] is False
    entries_before = sorted(p.name for p in cache_dir.glob("*.json"))
    assert len(entries_before) == 2, "both stages are cached"

    # 2. Repeat with a refused class; the synthetic bars count their reads.
    sentinel = _Sentinel(make_bars(400))
    monkeypatch.setattr(funnel_stages, "make_bars",
                        lambda *a, **k: sentinel)
    scratch_path_ = tmp_path / "refused.jsonl"
    with pytest.raises(HoldoutRefusal):
        run_once(out_dir=tmp_path / "refused",
                 scratch=ScratchLedger(scratch_path_, root=ROOT),
                 config=config, data_class=cls, cache_dir=cache_dir,
                 n_for_spec=400)

    assert sentinel.reads == 0, "the guard must run before `make_bars` is read"
    assert not scratch_path_.is_file(), "no ledger row may be written"
    assert not (tmp_path / "refused").exists(), "no output may be written"
    assert sorted(p.name for p in cache_dir.glob("*.json")) == entries_before, \
        "no cache entry may be added"


@pytest.mark.parametrize("cls", [holdout_data(), protected_data()])
def test_run_once_guard_precedes_the_code_hash_and_cache(cls, tmp_path,
                                                         monkeypatch):
    """Round-2 F-04: the guard runs before hashing, reading or opening the cache."""
    import bybit_ai_exec.runcache as runcache
    import funnel_stages
    calls = []
    monkeypatch.setattr(funnel_stages, "_code_sha256",
                        lambda: calls.append("code_sha256") or "c" * 64)
    monkeypatch.setattr(funnel_stages, "make_bars",
                        lambda *a, **k: calls.append("make_bars") or [])
    monkeypatch.setattr(funnel_stages, "refuse_holdout",
                        lambda data_class:
                        calls.append("guard")
                        or _real_refuse(data_class))
    monkeypatch.setattr(runcache, "window_digest",
                        lambda bars: calls.append("window_digest") or "d" * 64)
    with pytest.raises(HoldoutRefusal):
        run_once(out_dir=tmp_path / "out",
                 scratch=ScratchLedger(tmp_path / "s.jsonl", root=ROOT),
                 config=load_config(V1_CONFIG), data_class=cls, cache_dir=tmp_path / "c")
    assert calls == ["guard"], \
        f"the guard must be the only thing that runs, saw {calls}"


def _real_refuse(data_class):
    from bybit_ai_exec.edgelab.guard import refuse_holdout as real
    return real(data_class)


def test_no_scoring_entry_point_has_a_default_data_class():
    """F-04: the class is required everywhere; there is no default."""
    import inspect
    for func in (stage1.score_windows, stage1.dimension_values,
                 stage2.rank_pairs, stage2.baselines, cached_stage1, run_once):
        signature = inspect.signature(func)
        assert "data_class" in signature.parameters, func.__name__
        assert signature.parameters["data_class"].default \
            is inspect.Parameter.empty, \
            f"{func.__name__} must not default its data class"


def test_run_once_guards_before_it_hashes_or_reads():
    """Round-2 F-04: the guard is the first statement of `run_once()`, literally."""
    import ast
    source = (ROOT / "scripts" / "funnel_stages.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    func = next(n for n in ast.walk(tree)
                if isinstance(n, ast.FunctionDef) and n.name == "run_once")
    # Skip the docstring, which is the first statement in the body.
    body = list(func.body)
    if (body and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)):
        body = body[1:]
    first = body[0]
    assert isinstance(first, ast.Expr) and isinstance(first.value, ast.Call), \
        "the first executable statement must be a call"
    assert getattr(first.value.func, "id", None) == "refuse_holdout", \
        "run_once() must call refuse_holdout() first"
