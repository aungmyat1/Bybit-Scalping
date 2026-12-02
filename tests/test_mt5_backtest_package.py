"""T-X1 (D25): governed MT5 backtest package. Synthetic fixtures only; no
terminal, no network."""
import json
import shutil
from pathlib import Path

import pytest

from bybit_ai_exec import mt5_backtest as m
from bybit_ai_exec.edgelab.holdout import HoldoutRegistry

ROOT = Path(__file__).resolve().parents[1]
REAL_PKG = ROOT / "mt5" / "backtest"

HIST = [{"status": s, "evidence": f"ev-{s}"} for s in m.GATE_ORDER]


def make_pkg(tmp_path, *, status="DEV_ALLOWED", verdict="ADMIT",
             candidate=None, auth=None, segments=None):
    root = tmp_path / "pkg"
    root.mkdir(parents=True)
    ea = tmp_path / "TestEA.ex5"
    ea.write_bytes(b"synthetic ea bytes")
    adm = tmp_path / "data_admission.csv"
    adm.write_text("source_id,owner_verdict\nSRC1," + verdict + "\n",
                   encoding="utf-8")
    unit = {"unit_id": "U1", "strategy": "synthetic", "symbol": "EURUSD-VIP",
            "timeframe": "H4", "ea_path": "Test\\TestEA.ex5",
            "ea_sha256": m.sha256_file(ea), "data_source_id": "SRC1",
            "parameters": {"Lookback": "20", "Stop": "1.5"}}
    if candidate:
        unit["edgelab_candidate_id"] = candidate
    (root / "registry.json").write_text(json.dumps(
        {"schema": m.SCHEMA_REGISTRY, "units": [unit]}), encoding="utf-8")
    rank = m.GATE_ORDER.index(status)
    (root / "gate_status.json").write_text(json.dumps({
        "schema": m.SCHEMA_GATE, "mt5_launch_allowed": False,
        "units": {"U1": {"status": status, "history": HIST[:rank + 1],
                         "authorization_id": auth}}}), encoding="utf-8")
    (root / "run_matrix.csv").write_text(
        "unit_id,symbol,timeframe,model,deposit,currency,leverage,"
        "execution_delay_ms,status\nU1,EURUSD-VIP,H4,4,10000,USD,100,0,x\n",
        encoding="utf-8")
    segs = segments or [("DEV1", "DEV", "2025.01.01", "2025.06.30"),
                        ("VAL1", "VAL", "2025.07.01", "2025.09.30")]
    (root / "run_segments.csv").write_text(
        "unit_id,segment_id,phase,from_date,to_date,note\n" +
        "".join(f"U1,{a},{b},{c},{d},\n" for a, b, c, d in segs),
        encoding="utf-8")
    (root / "config.json").write_text(json.dumps(
        {"data_admission_csv": str(adm)}), encoding="utf-8")
    shutil.copyfile(REAL_PKG / "edgelab_exposure.json",
                    root / "edgelab_exposure.json")
    return root, ea


def test_real_package_validates_and_b1_is_blocked():
    pkg = m.Package.load(REAL_PKG)
    assert m.validate(pkg) == []
    assert pkg.unit_status("B1")["status"] == m.BLOCKED
    assert pkg.unit("B1")["ea_path"] is None
    with pytest.raises(m.Mt5BacktestError, match="BLOCKED"):
        m.check_phase_allowed(pkg, "B1", "DEV")


def test_generate_dev_writes_frozen_files_and_validate_detects_edits(tmp_path):
    root, ea = make_pkg(tmp_path)
    pkg = m.Package.load(root)
    rec = m.generate(pkg, "U1", "DEV1", ea_file=ea)
    ini = (root / "ini" / "U1_DEV1.ini").read_text(encoding="utf-8")
    assert "Model=4" in ini and "FromDate=2025.01.01" in ini
    assert "Optimization=0" in ini
    assert "Lookback=20||20||0||20||N" in (root / "sets" / "U1_DEV1.set").read_text()
    assert len(rec["freeze_sha256"]) == 64
    m.build_manifest(pkg)
    assert m.validate(m.Package.load(root)) == []
    with pytest.raises(m.Mt5BacktestError, match="never regenerated"):
        m.generate(pkg, "U1", "DEV1", ea_file=ea)
    (root / "sets" / "U1_DEV1.set").write_text("Lookback=21||21||0||21||N\n")
    problems = m.validate(m.Package.load(root))
    assert any("edited after freeze" in p for p in problems)
    assert any("manifest stale" in p for p in problems)


@pytest.mark.parametrize("params,match", [
    ({"Lookback": "TBD"}, "not frozen"), ({"Lookback": ""}, "not frozen")])
def test_generate_refuses_unfrozen_inputs(tmp_path, params, match):
    root, ea = make_pkg(tmp_path)
    reg = json.loads((root / "registry.json").read_text())
    reg["units"][0]["parameters"] = params
    (root / "registry.json").write_text(json.dumps(reg))
    with pytest.raises(m.Mt5BacktestError, match=match):
        m.generate(m.Package.load(root), "U1", "DEV1")


def test_set_with_optimisation_flag_is_not_frozen():
    with pytest.raises(m.Mt5BacktestError, match="optimise"):
        m.parse_set("Lookback=20||10||1||30||Y\n")


def test_wrong_ea_hash_refused(tmp_path):
    root, ea = make_pkg(tmp_path)
    ea.write_bytes(b"changed")
    with pytest.raises(m.Mt5BacktestError, match="EA file hash"):
        m.generate(m.Package.load(root), "U1", "DEV1", ea_file=ea)


def test_d0_rejected_or_missing_data_refused(tmp_path):
    root, _ = make_pkg(tmp_path, verdict="REJECT")
    with pytest.raises(m.Mt5BacktestError, match="not admitted"):
        m.generate(m.Package.load(root), "U1", "DEV1")


def test_d0_unset_path_refused(tmp_path):
    root, _ = make_pkg(tmp_path)
    (root / "config.json").write_text("{}")
    with pytest.raises(m.Mt5BacktestError, match="data_admission_csv"):
        m.generate(m.Package.load(root), "U1", "DEV1")


def test_gate_order_violation_refused(tmp_path):
    root, _ = make_pkg(tmp_path)
    gate = json.loads((root / "gate_status.json").read_text())
    gate["units"]["U1"]["history"] = [HIST[0], HIST[2], HIST[3]]
    (root / "gate_status.json").write_text(json.dumps(gate))
    pkg = m.Package.load(root)
    assert any("gate order" in p for p in m.validate(pkg))
    with pytest.raises(m.Mt5BacktestError, match="gate order"):
        m.generate(pkg, "U1", "DEV1")


def test_val_needs_authorization_and_gate(tmp_path):
    root, _ = make_pkg(tmp_path)  # DEV_ALLOWED
    with pytest.raises(m.Mt5BacktestError, match="VAL_AUTHORIZED"):
        m.generate(m.Package.load(root), "U1", "VAL1")
    root2, _ = make_pkg(tmp_path / "b", status="VAL_AUTHORIZED")
    with pytest.raises(m.Mt5BacktestError, match="authorization_id"):
        m.generate(m.Package.load(root2), "U1", "VAL1")


def test_val_window_exposure_refusals(tmp_path):
    root, ea = make_pkg(tmp_path, status="VAL_AUTHORIZED", auth="OWNER-1")
    pkg = m.Package.load(root)
    hold = HoldoutRegistry(tmp_path / "windows.jsonl")
    with pytest.raises(m.Mt5BacktestError, match="not registered"):
        m.generate(pkg, "U1", "VAL1", holdout=hold)
    seg = pkg.segment("U1", "VAL1")
    hold.register(m.window_id("U1", seg), initial="SEEN")
    with pytest.raises(m.Mt5BacktestError, match="SEEN"):
        m.generate(pkg, "U1", "VAL1", holdout=hold)


def test_val_window_overlapping_used_window_refused(tmp_path):
    root, _ = make_pkg(tmp_path, status="VAL_AUTHORIZED", auth="OWNER-1")
    pkg = m.Package.load(root)
    hold = HoldoutRegistry(tmp_path / "windows.jsonl")
    hold.register(m.window_id("U1", pkg.segment("U1", "VAL1")))
    hold.register("MT5:U1:OLD:2025.09.01..2025.12.31", initial="SEEN")
    with pytest.raises(m.Mt5BacktestError, match="overlaps used window"):
        m.check_exposure(pkg, "U1", pkg.segment("U1", "VAL1"), hold)


def test_overlapping_or_misordered_segments_refused(tmp_path):
    root, _ = make_pkg(tmp_path, segments=[
        ("DEV1", "DEV", "2025.01.01", "2025.06.30"),
        ("VAL1", "VAL", "2025.06.01", "2025.09.30")])
    assert any("overlap" in p for p in m.validate(m.Package.load(root)))
    root2, _ = make_pkg(tmp_path / "b", segments=[
        ("VAL1", "VAL", "2024.01.01", "2024.06.30"),
        ("DEV1", "DEV", "2025.01.01", "2025.06.30")])
    assert any("must end before" in p for p in m.validate(m.Package.load(root2)))


def test_edgelab_rejected_candidate_refused(tmp_path):
    root, _ = make_pkg(tmp_path, candidate="TARGET_POLICY_C3_V1")
    with pytest.raises(m.Mt5BacktestError, match="EdgeLab candidate"):
        m.generate(m.Package.load(root), "U1", "DEV1")


def test_edgelab_consumed_oos_window_refused(tmp_path):
    root, _ = make_pkg(tmp_path, status="VAL_AUTHORIZED", auth="OWNER-1",
                       segments=[("DEV1", "DEV", "2017.01.01", "2017.06.30"),
                                 ("VAL1", "VAL", "2017.10.01", "2017.10.31")])
    pkg = m.Package.load(root)
    with pytest.raises(m.Mt5BacktestError, match="EdgeLab consumed OOS"):
        m.check_edgelab_exposure(pkg, pkg.unit("U1"), pkg.segment("U1", "VAL1"))


def test_readiness_reports_each_check(tmp_path):
    root, ea = make_pkg(tmp_path)
    pkg = m.Package.load(root)
    m.generate(pkg, "U1", "DEV1", ea_file=ea)
    m.build_manifest(pkg)
    res = m.readiness(m.Package.load(root), "U1", "DEV1")
    assert res["ready"], res
    res = m.readiness(m.Package.load(REAL_PKG), "B1", "NONE")
    assert not res["ready"]


def test_protected_period_refused(tmp_path):
    root, _ = make_pkg(tmp_path, status="VAL_AUTHORIZED", auth="OWNER-1")
    reg = json.loads((root / "registry.json").read_text())
    reg["protected_periods"] = [{"from": "2025.08.01", "to": "2025.08.31",
                                 "reason": "owner protected"}]
    (root / "registry.json").write_text(json.dumps(reg))
    pkg = m.Package.load(root)
    hold = HoldoutRegistry(tmp_path / "w.jsonl")
    seg = pkg.segment("U1", "VAL1")
    hold.register(m.window_id("U1", seg))
    with pytest.raises(m.Mt5BacktestError, match="protected period"):
        m.check_exposure(pkg, "U1", seg, hold)
    reg["protected_periods"][0].update(**{"from": "2026.01.01", "to": "2026.02.01"})
    (root / "registry.json").write_text(json.dumps(reg))
    m.check_exposure(m.Package.load(root), "U1", seg, hold)  # no overlap: allowed
