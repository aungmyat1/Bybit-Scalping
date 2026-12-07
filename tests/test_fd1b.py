"""FD-1b correctness on synthetic data and explicit temporary accounting only."""
import hashlib
import json
import importlib.util
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

import pytest

from bybit_ai_exec.accounting import AccountingError, LedgerSink
from bybit_ai_exec.dataset_identity import identity_of
from bybit_ai_exec.edgelab import fd1b, stage1
from bybit_ai_exec.edgelab.stage_config import load_config
from bybit_ai_exec.ledger import Ledger
from bybit_ai_exec.seal import SEAL_CUTOFF_UTC, SealRefusal
from bybit_ai_exec.strategy.opening_range_fade import Bar


def bars(n=400):
    # Alternating trends force both long and short resolved trades.
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    out = []
    for i in range(n):
        close = D(1000 + (i % 140 if (i // 140) % 2 == 0 else 140 - i % 140) * 10)
        out.append(Bar(start + timedelta(hours=4*i), close, close+2, close-2, close))
    return out


def manifest(data=b"synthetic", n=400):
    m = {"identity_schema": "dataset-identity/1", "symbol": "BTCUSDT",
         "interval": "240", "source": "synthetic", "source_id": "synthetic",
         "venue": "bybit", "market_category": "linear", "rows": n,
         "csv_sha256": hashlib.sha256(data).hexdigest(), "raw_pages": 1,
         "raw_pages_sha256": hashlib.sha256(b"").hexdigest(),
         "parser_name": "test_fd1b.fixture", "parser_version": "1",
         "transform": {"columns": ["bar_open_utc", "open", "high", "low", "close", "volume", "turnover"],
                       "decimal_places": {k: 8 for k in ("open", "high", "low", "close", "volume", "turnover")},
                       "drop_unclosed_final_bar": True}}
    m["dataset_identity"] = identity_of(m)
    return m


def run(tmp_path, *, data=None, config=None, cells=((40, 10, 150),), m=None):
    sink = LedgerSink(tmp_path / "proposal.jsonl")
    rows = []
    result = fd1b.evaluate(bars() if data is None else data,
                           manifest=m or manifest(), config=config or load_config(),
                           cost=stage1.CostModel(D("0.0008")), code_identity={"head": "fixture"},
                           sink=sink, on_population=rows.append, cells=cells)
    return result, rows


def test_records_direction_arithmetic_membership(tmp_path):
    data = bars(1100)
    result, rows = run(tmp_path, data=data)
    trades = result["trades"]
    assert {t["side"] for t in trades} == {"Buy", "Sell"}
    for t in trades:
        assert t["gross_r"] - t["cost_r"] == t["net_r"]
        move = t["exit_price"] - t["entry"]
        assert t["gross_r"] == (move if t["side"] == "Buy" else -move) / t["risk"]
        assert t["entry_utc"] == data[t["entry_index"]].open_utc
        assert t["exit_utc"] == data[t["exit_index"]].open_utc
        assert t["bars_held"] == t["exit_index"] - t["entry_index"]
        assert t["exit_utc"] - t["entry_utc"] == timedelta(hours=4*t["bars_held"])
    windows = result["populations"][1:]
    assert sum(p["trades_n"] for p in windows) == len(trades)
    for p, row in zip(result["populations"], rows):
        assert p["trades_n"] == len(p["trade_ids"]) == row.setups
        if p["stage1"]:
            assert p["stage1"]["trades_n"] == p["trades_n"]
        assert p["descriptive_not_gates"]["wfe"] is None
        assert "no authorized IS/OOS" in p["undefined_reasons"]["wfe"]


@pytest.mark.parametrize("n,expected", [(0, "INSUFFICIENT_SAMPLE"), (29, "INSUFFICIENT_SAMPLE"),
                                       (30, "GOOD"), (31, "GOOD")])
def test_floor_from_recorded_population(n, expected):
    data = bars(40)
    records = [{"entry_index": i, "exit_index": i+1,
                "entry_utc": data[i].open_utc, "exit_utc": data[i+1].open_utc,
                "bars_held": 1} for i in range(n)]
    cells = stage1.score_windows(data, data_class="DEVELOPMENT",
                                cost=stage1.CostModel(D("0.00001")),
                                setup_fn=lambda *_: False, dimensions=("atr_regime",),
                                atr_period=100, n_definition="trades", trade_records=records,
                                causal_atr=True)
    assert len(cells) == 1
    assert cells[0].n == cells[0].trades_n == n
    assert fd1b.sample_outcome(cells[0], load_config()) == expected


def test_causal_windows_ignore_future():
    data = bars(400)
    opts = dict(data_class="DEVELOPMENT", dimensions=("session", "hour", "atr_regime"), causal_atr=True)
    prefix = stage1.dimension_values(data[:200], **opts)
    changed = data[:200] + [replace(b, high=b.high*100) for b in data[200:]]
    assert prefix == stage1.dimension_values(changed, **opts)[:200]


def test_all_27_cells_including_zero_are_accounted(tmp_path):
    flat = [replace(b, open=D(100), high=D(101), low=D(99), close=D(100)) for b in bars()]
    result, rows = run(tmp_path, data=flat, cells=None)
    assert len({p["cell_id"] for p in result["populations"]}) == 27
    assert len(rows) == len(result["populations"])
    assert not result["trades"]
    assert all(p["evaluation"] == "EVALUATED" and p["trades_n"] == 0
               and p["label"] == "INSUFFICIENT_SAMPLE" for p in result["populations"])
    assert all(r.setups == 0 for r in rows)


def test_diagnostics_never_change_stage_outcomes(tmp_path):
    enabled, _ = run(tmp_path)
    config = replace(load_config(), descriptive_metrics={"profit_factor": False,
                     "wfe": False, "monte_carlo_drawdown": False})
    disabled, _ = run(tmp_path, config=config)
    assert [(p["cell_id"], p["window"], p["label"]) for p in enabled["populations"]] == [
        (p["cell_id"], p["window"], p["label"]) for p in disabled["populations"]]


def test_reconcile_reruns_and_changed_inputs(tmp_path):
    _, first = run(tmp_path)
    _, again = run(tmp_path)
    ledger = Ledger(tmp_path / "trial.jsonl")
    # Explicit copied provenance location (empty synthetic history).
    (tmp_path / "trial_provenance.jsonl").write_text("")
    for r in first:
        ledger.append(r)
    assert {ledger.identity_of(r) for r in again} == ledger.identities()
    _, changed = run(tmp_path, m=manifest(b"changed"))
    assert not ledger.identities() & {ledger.identity_of(r) for r in changed}
    config = replace(load_config(), atr_period=15)
    _, changed_config = run(tmp_path, config=config)
    assert not ledger.identities() & {ledger.identity_of(r) for r in changed_config}


@pytest.mark.parametrize("cell", [(41, 10, 150), (40, 11, 150), (40, 10, 151)])
def test_outside_grid_refused(tmp_path, cell):
    with pytest.raises(fd1b.FD1bRefusal, match="frozen"):
        run(tmp_path, cells=(cell,))


def test_sealed_data_refused(tmp_path):
    data = [replace(bars(1)[0], open_utc=SEAL_CUTOFF_UTC)]
    with pytest.raises(SealRefusal):
        run(tmp_path, data=data)


def test_real_ledger_refused_even_without_pytest_marker(monkeypatch):
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    from bybit_ai_exec.accounting import REAL_LEDGER
    with pytest.raises(AccountingError, match="tracked trial ledger"):
        fd1b.evaluate([], manifest={}, config=load_config(), cost=stage1.CostModel(D(".01")),
                       code_identity={}, sink=LedgerSink(REAL_LEDGER), on_population=lambda _: None)


def test_no_identity_refused_before_opening_bars(tmp_path):
    m = tmp_path / "manifest.json"
    m.write_text(json.dumps({"symbol": "BTCUSDT", "interval": "240"}))
    with pytest.raises(fd1b.FD1bRefusal, match="01A"):
        fd1b.load_development(tmp_path / "does-not-exist.csv", m)


@pytest.mark.parametrize("symbol,interval", [("ETHUSDT", "240"), ("SOLUSDT", "240"), ("BTCUSDT", "60")])
def test_outside_population_refused(tmp_path, symbol, interval):
    m = manifest()
    m.update(symbol=symbol, interval=interval)
    with pytest.raises(fd1b.FD1bRefusal, match="scope"):
        run(tmp_path, m=m)


def test_missing_bars_not_zero_evaluation(tmp_path):
    with pytest.raises(fd1b.FD1bRefusal, match="missing evaluation"):
        run(tmp_path, data=[])


def test_loader_validates_bytes_and_rejects_manifest_seal(tmp_path):
    data = (b"bar_open_utc,open,high,low,close,volume,turnover\r\n"
            b"2024-01-01T00:00:00Z,100,101,99,100,1,100\r\n")
    m = manifest(data, n=1)
    m["last_bar_utc"] = "2024-01-01T00:00:00Z"
    csv_path, m_path = tmp_path / "bars.csv", tmp_path / "manifest.json"
    csv_path.write_bytes(data)
    m_path.write_text(json.dumps(m))
    loaded, _ = fd1b.load_development(csv_path, m_path)
    assert len(loaded) == 1
    m["last_bar_utc"] = SEAL_CUTOFF_UTC.isoformat()
    m_path.write_text(json.dumps(m))
    csv_path.unlink()
    with pytest.raises(fd1b.FD1bRefusal, match="bars not opened"):
        fd1b.load_development(csv_path, m_path)


def test_driver_copied_accounting_proposal_and_determinism(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "fd1b_driver_test", Path(__file__).resolve().parents[1] / "scripts/fd1b_development.py")
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    data = (b"bar_open_utc,open,high,low,close,volume,turnover\r\n"
            b"2024-01-01T00:00:00Z,100,101,99,100,1,100\r\n")
    csv_path = tmp_path / "bars.csv"
    csv_path.write_bytes(data)
    m = manifest(data, n=1)
    m["last_bar_utc"] = "2024-01-01T00:00:00Z"
    m_path = tmp_path / "manifest.json"
    m_path.write_text(json.dumps(m))
    baseline, provenance = tmp_path / "baseline.jsonl", tmp_path / "provenance.jsonl"
    baseline.write_text("")
    provenance.write_text("")
    for directory in ("first", "second"):
        assert driver.main(["--data", str(csv_path), "--manifest", str(m_path),
                            "--baseline-ledger", str(baseline),
                            "--baseline-provenance", str(provenance),
                            "--out", str(tmp_path / directory)]) == 0
    first = json.loads((tmp_path / "first/run.json").read_text())
    assert first["accounting"]["proposed_rows"] == 54  # 27 full + one window each
    assert first["accounting"]["after"]["all_n"] == 54
    assert first["accounting"]["before"]["all_n"] == 0
    assert baseline.read_bytes() == provenance.read_bytes() == b""
    assert (tmp_path / "first/run.json").read_bytes() == (tmp_path / "second/run.json").read_bytes()
    assert (tmp_path / "first/accounting/trial_provenance.jsonl").read_bytes() == b""


def test_misleading_manifest_never_reads_sealed_ohlc(tmp_path, monkeypatch):
    import io
    data = b"bar_open_utc,open,high,low,close,volume,turnover\n2026-12-07T00:00:00Z,SECRET"
    m = manifest(data, n=1)
    m["last_bar_utc"] = "2024-01-01T00:00:00Z"
    m_path, csv_path = tmp_path / "manifest.json", tmp_path / "bars.csv"
    m_path.write_text(json.dumps(m))
    class Watched(io.BytesIO):
        def readline(self, *args):
            assert self.tell() == 0, "sealed OHLC must not be consumed"
            return super().readline(*args)
    original_open = Path.open
    def guarded_open(path, *args, **kwargs):
        if path == csv_path:
            return Watched(data)
        return original_open(path, *args, **kwargs)
    monkeypatch.setattr(Path, "open", guarded_open)
    with pytest.raises(fd1b.FD1bRefusal, match="OHLC not read"):
        fd1b.load_development(csv_path, m_path)
