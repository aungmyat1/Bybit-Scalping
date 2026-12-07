"""D39-IMPL: OD-b/OD-c values (stage config v2) and the OD-3 seal.

Synthetic fixtures only. Tests that read real repository files read them only,
and say so. No network; the refresh is driven with an injected fetch.
"""
from __future__ import annotations

import ast
import json
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from bybit_ai_exec import seal  # noqa: E402
from bybit_ai_exec.edgelab import descriptive, stage2  # noqa: E402
from bybit_ai_exec.edgelab.guard import development_data  # noqa: E402
from bybit_ai_exec.edgelab.holdout import HoldoutError, HoldoutRegistry  # noqa: E402
from bybit_ai_exec.edgelab.stage_config import (  # noqa: E402
    DEFAULT_CONFIG, V1_CONFIG, V2_CONFIG, descriptive_metrics_enabled, load_config)
from bybit_ai_exec.strategy.opening_range_fade import Bar  # noqa: E402

UTC = timezone.utc
DEV = development_data("synthetic D39 fixture")
SPEC = "a" * 64


def _bars(start, count, minutes=240):
    out = []
    for i in range(count):
        p = Decimal(100 + i)
        out.append(Bar(start + timedelta(minutes=minutes * i), p, p + 1, p - 1, p))
    return out


# -- item 1: config v2 (OD-b) ----------------------------------------------

def test_v2_is_the_default_and_carries_the_d39_values():
    config = load_config()
    assert DEFAULT_CONFIG == V2_CONFIG
    assert config.config_id == "stage-config-v2"
    assert config.n_definition == "trades"
    assert config.sample_floor == 30
    assert descriptive_metrics_enabled(config) == {
        "profit_factor": True, "wfe": True, "monte_carlo_drawdown": True}


def test_v1_is_unchanged():
    config = load_config(V1_CONFIG)
    assert config.config_id == "stage-config-v1"
    assert config.sample_floor is None and config.n_definition is None
    assert not any(descriptive_metrics_enabled(config).values())


def _pair(symbol, trades):
    return stage2.PairInput(
        symbol=symbol, window_key=("normal", "09", "mid"), volume_rank=1,
        spread_fraction=Decimal("0.00002"), range_to_cost=Decimal("4"),
        atr_pct=Decimal("0.003"), btc_correlation=Decimal("0.8"),
        trades_n=trades, setups_n=500, bars_n=5000,
        baseline_net_expectancy_r=Decimal("0.05"))


def test_floor_boundary_29_vs_30_under_v2():
    config = load_config()
    ranked = stage2.rank_pairs([_pair("A", 29), _pair("B", 30)],
                               data_class=DEV, sample_floor=config.sample_floor,
                               n_definition=config.n_definition)
    by = {r.pair.symbol: r for r in ranked}
    assert by["A"].label == stage2.INSUFFICIENT_SAMPLE
    assert by["B"].label == stage2.GOOD


# -- item 1: descriptive metrics (OD-c) -------------------------------------

def test_metrics_are_computed_when_enabled():
    out = descriptive.describe(load_config(), ["1", "-0.5", "2", "-1"],
                               in_sample_r=["1", "1"], out_of_sample_r=["0.5"])
    assert out["profit_factor"] == Decimal("2")
    assert out["wfe"] == Decimal("0.5")
    assert out["monte_carlo_drawdown"] >= 0
    # deterministic: same seed, same number
    assert out == descriptive.describe(load_config(), ["1", "-0.5", "2", "-1"],
                                       in_sample_r=["1", "1"],
                                       out_of_sample_r=["0.5"])


def test_metrics_are_absent_under_v1():
    assert descriptive.describe(load_config(V1_CONFIG), ["1", "-1"]) == {}


def test_metrics_never_change_labels_or_ranks():
    pairs = [_pair("A", 29), _pair("B", 30), _pair("C", 300)]
    v2 = load_config()
    base = stage2.rank_pairs(pairs, data_class=DEV, sample_floor=30,
                             n_definition="trades")
    descriptive.describe(v2, ["1", "-1", "2"])   # computing them changes nothing
    again = stage2.rank_pairs(pairs, data_class=DEV, sample_floor=30,
                              n_definition="trades")
    assert [(r.pair.symbol, r.label, r.rank) for r in base] == \
           [(r.pair.symbol, r.label, r.rank) for r in again]


def test_scoring_modules_do_not_read_descriptive_metrics():
    """Reads repository source files (read-only)."""
    for rel in ("src/bybit_ai_exec/gates.py",
                "src/bybit_ai_exec/edgelab/stage1.py",
                "src/bybit_ai_exec/edgelab/stage2.py"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        for banned in ("descriptive", "profit_factor", "monte_carlo", "wfe"):
            assert banned not in text, f"{rel} mentions {banned}"


def test_float_r_values_are_refused():
    with pytest.raises(descriptive.DescriptiveError):
        descriptive.profit_factor([1.0, -0.5])


# -- item 2: the seal --------------------------------------------------------

def test_the_cutoff_is_defined_once():
    """Reads repository source files (read-only)."""
    assert seal.SEAL_CUTOFF_UTC == datetime(2026, 12, 7, tzinfo=UTC)
    hits = [p for p in (ROOT / "src").rglob("*.py")
            if "2026, 12, 7" in p.read_text(encoding="utf-8")]
    assert hits == [ROOT / "src" / "bybit_ai_exec" / "seal.py"]


def test_last_bar_before_the_cutoff_passes_and_the_cutoff_bar_is_sealed():
    before = Bar(datetime(2026, 12, 6, 20, tzinfo=UTC), *[Decimal(1)] * 4)
    at = Bar(datetime(2026, 12, 7, 0, tzinfo=UTC), *[Decimal(1)] * 4)
    assert seal.refuse_sealed([before], symbol="BTCUSDT", interval="240")
    with pytest.raises(seal.SealRefusal):
        seal.refuse_sealed([before, at], symbol="BTCUSDT", interval="240")


def test_withhold_keeps_development_bars_and_counts_the_rest():
    bars = _bars(datetime(2026, 12, 5, tzinfo=UTC), 18)     # 3 days of H4
    kept, withheld = seal.withhold_sealed(bars, symbol="ETHUSDT", interval="60")
    assert all(b.open_utc < seal.SEAL_CUTOFF_UTC for b in kept)
    assert len(kept) == 12 and withheld == 6
    assert seal.DEVELOPMENT_PURGE_BARS == 0


def test_series_outside_the_set_are_not_cut_and_unknown_series_are():
    bars = _bars(datetime(2026, 12, 6, tzinfo=UTC), 12)
    assert seal.withhold_sealed(bars, symbol="BTCUSDT", interval="15")[1] == 0
    assert seal.withhold_sealed(bars)[1] == 6        # unknown -> fail closed


def test_the_research_loader_withholds_sealed_bars(tmp_path):
    from stop_distribution import LAST_WITHHELD, load_bars

    path = tmp_path / "SOLUSDT_240m_bars.csv"
    lines = ["bar_open_utc,open,high,low,close,volume,turnover"]
    start = datetime(2026, 12, 6, tzinfo=UTC)
    for i in range(12):
        stamp = (start + timedelta(hours=4 * i)).strftime("%Y-%m-%dT%H:%M:%SZ")
        lines.append(f"{stamp},1,2,0.5,1.5,1,1")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    bars = load_bars(path)
    assert len(bars) == 6 and LAST_WITHHELD[0] == 6


def test_funnel_stage1_refuses_sealed_bars():
    from bybit_ai_exec.edgelab import stage1

    bars = _bars(datetime(2026, 12, 6, tzinfo=UTC), 12)
    with pytest.raises(seal.SealRefusal):
        stage1.score_windows(bars, data_class=DEV, cost=Decimal("0.001"),
                             setup_fn=lambda b: None)


def test_real_data_has_nothing_sealed_today():
    """Reads the real bar CSVs (read-only): the loader withholds 0 bars today."""
    from stop_distribution import LAST_WITHHELD, load_bars

    for symbol, interval in seal.SEALED_SERIES:
        path = ROOT / "data" / f"{symbol}_{interval}m_bars.csv"
        if path.is_file():
            load_bars(path)
            assert LAST_WITHHELD[0] == 0, path.name


# -- item 2: the verification hook ------------------------------------------

def _registry(tmp_path):
    registry = HoldoutRegistry(tmp_path / "holdout.jsonl",
                               clock=lambda: "2027-06-01T00:00:00Z")
    registry.register(seal.SEAL_WINDOW_ID)
    return registry


def test_verification_hook_requires_named_arguments(tmp_path):
    bars = _bars(datetime(2026, 12, 6, tzinfo=UTC), 12)
    with pytest.raises(TypeError):
        seal.verification_bars(bars)   # no positional door
    with pytest.raises(seal.SealRefusal):
        seal.verification_bars(bars, verification_run_id="", spec_sha256=SPEC,
                               registry=_registry(tmp_path), embargo_bars=337,
                               symbol="BTCUSDT", interval="240")


def test_verification_hook_opens_the_window_once(tmp_path):
    bars = _bars(datetime(2026, 12, 6, tzinfo=UTC), 12)
    registry = _registry(tmp_path)
    bars = _bars(datetime(2026, 12, 6, tzinfo=UTC), 6 + 337 + 4)
    got = seal.verification_bars(bars, verification_run_id="t-x9-fixture",
                                 spec_sha256=SPEC, registry=registry,
                                 embargo_bars=337, symbol="BTCUSDT",
                                 interval="240")
    assert len(got) == 4 and all(seal.is_sealed_bar(b) for b in got)
    with pytest.raises(HoldoutError):
        seal.verification_bars(bars, verification_run_id="again",
                               spec_sha256=SPEC, registry=registry,
                               embargo_bars=337, symbol="BTCUSDT",
                               interval="240")


def test_an_embargo_shorter_than_the_longest_holding_time_is_refused(tmp_path):
    assert seal.MIN_EMBARGO_MINUTES == 337 * 240
    bars = _bars(datetime(2026, 12, 6, tzinfo=UTC), 12)
    for embargo, interval in ((336, "240"), (1347, "60")):
        with pytest.raises(seal.SealRefusal):
            seal.verification_bars(bars, verification_run_id="short",
                                   spec_sha256=SPEC,
                                   registry=_registry(tmp_path / interval),
                                   embargo_bars=embargo, symbol="BTCUSDT",
                                   interval=interval)


def test_nothing_in_the_repository_calls_the_verification_hook():
    """Reads repository source files (read-only)."""
    callers = [p for root in ("src", "scripts")
               for p in (ROOT / root).rglob("*.py")
               if "verification_bars(" in p.read_text(encoding="utf-8")
               and p.name != "seal.py"]
    assert callers == []


# -- item 3: coverage of bar-CSV readers -------------------------------------

# Every script that parses a CSV (or opens bars through CsvBarSource) must be
# listed here with its reason. Importing an approved loader is not enough:
# Codex round 1 showed a script can import it and still read the file directly.
ALLOWLIST = {
    "acquire_fd1b_history.py": "bounded historical acquisition; every request "
                             "ends before seal cutoff; timestamps checked before "
                             "OHLC use, raw responses retained, no strategy scan",
    "fd1b_development.py": "bars only via fd1b.load_development: verifies 01A "
                            "identity, rejects sealed manifests/timestamps before "
                            "OHLC, then calls refuse_sealed; evaluate rechecks seal",
    "stop_distribution.py": "sealed loader: load_bars calls seal.withhold_sealed",
    "calibrate_opening_range.py": "sealed loader: load_bars calls "
                                  "seal.withhold_sealed (FX M15, outside the set)",
    "refresh_bars.py": "writer: validates its own staging CSV; records the seal",
    "build_m5_from_binance.py": "writer: builds the Binance 5m proxy",
    "verify_data.py": "integrity check of stored files; evaluates no strategy",
    "conformance.py": "operational session conformance on M15 (not sealed)",
    "b1_signal_scan.py": "operational forward scan, exempt by D40; its "
                         "outputs never feed research",
    "b1_mt5_parity.py": "MT5-exported bars, engineering parity only (D29)",
    "mt5_monte_carlo.py": "MT5 trade reports, not bars",
    "fetch_bars.py": "writer: csv.writer for new fetches; reads no bars",
    "fetch_funding.py": "writer: funding rates, not bars",
    "rule_harness.py": "import_module loads strategy modules by name; bars "
                       "come from calibrate_opening_range.load_bars (sealed)",
    # Round 4 rule: any file read at all must be listed. These read bars only
    # through stop_distribution.load_bars / load_bars_cached (sealed); their
    # own open/read_bytes calls hash files or read JSON/spec/cache.
    "b1_edgelab_report.py": "bars via load_bars; reads bytes only to hash",
    "b1_grid.py": "bars via load_bars; open(rb) only hashes the CSV",
    "backtest_trend.py": "bars via load_bars; open(rb) only hashes the CSV",
    "rework3_grid_evidence.py": "bars via load_bars; read_bytes hashes, io "
                                "captures printed output",
    "three_methods_v0.py": "bars via load_bars_cached (calls load_bars); "
                           "reads .sha256 pins and JSON",
    "funnel_stages.py": "reads its JSON cache sidecar; stages refuse sealed "
                        "bars (refuse_sealed)",
    "rework3_mutation_check.py": "reads and restores a grid source file",
    "check_docs.py": "reads markdown docs",
    "update_status.py": "reads repository docs to build STATUS.md",
    "measure_costs.py": "reads fill/cost logs, not bars",
    "lifecycle_scenarios.py": "appends its own evidence file",
    "process_kill_drill_live.py": "reads/appends its own evidence file",
    # Round 5: the list is now a full inventory of scripts/ (see
    # test_every_script_is_classified). These read no bar file directly.
    "_kill_drill_child.py": "kill-drill child process; reads no bars",
    "_live_kill_child.py": "live kill-drill child process; reads no bars",
    "kill_drill.py": "kill drill; reads no bars",
    "process_kill_drill.py": "process kill drill; reads no bars",
    "sweep_events.py": "event detectors over bars it is given; reads no file",
    "b1_walkforward.py": "bars via stop_distribution.load_bars (sealed)",
    "walk_forward.py": "bars via stop_distribution.load_bars (sealed)",
    "scalping_feasibility.py": "bars via stop_distribution.load_bars (sealed)",
    "calibrate_ema_pullback.py": "FX M15 via calibrate_opening_range.load_bars",
    "propose_f5b.py": "bars via stop_distribution.load_bars (sealed); reads "
                      "bytes only to hash the CSV for the proposal row",
    "reality_check.py": "FX M15 via calibrate_opening_range.load_bars",
    "readiness.py": "operational readiness on BTC M15 (not sealed) through "
                    "operate.run_session",
}
SEALED_LOADERS = ("stop_distribution.py", "calibrate_opening_range.py")
_CSV_CALLS = {"reader", "DictReader", "read_csv", "CsvBarSource", "loadtxt",
              "genfromtxt"}
_READER_MODULES = {"csv", "pandas", "numpy", "importlib", "io", "mmap",
                   "codecs", "fileinput", "runpy", "pickle"}
# Calls that read a file's content, whatever parser follows (Codex round 4:
# `open(path)` + `split(',')` needs no CSV module).
_FILE_READS = {"open", "read_text", "read_bytes", "fdopen", "readlines"}
_DYNAMIC = {"__import__", "import_module", "exec", "eval", "compile"}


def _bypasses(path):
    """True if the file reaches a CSV reader by any spelling.

    Codex round 2: checking call names alone misses `from csv import
    DictReader as read_rows`. Any mention counts, not only a call: an import
    of a reader name (aliased or not), an attribute or bare name equal to one
    (`csv.reader`, `f = csv.DictReader`), or a string equal to one
    (`getattr(csv, "reader")`).

    Codex round 3: a computed name (`getattr(csv, 'Dict' + 'Reader')`)
    escapes any name match. So reaching a reader *module* counts too: any
    import of csv, pandas or numpy, and any `__import__` /
    `importlib.import_module` call. This is a tripwire, not a proof; a
    script outside the allowlist that touches these modules must be listed
    with a reason or rewritten to use a sealed loader.

    Codex round 4: `from importlib import import_module as load_module`
    escaped, and so did `open(path)` with a hand-written `split(',')`. No
    name list can close parsing by hand, so the rule is now: a script that
    reads any file, or loads code dynamically, must be on the allowlist with
    a true reason. Reading needs a file-read call (or a bare reference to
    one); dynamic loading needs an import of importlib/runpy or a call such
    as exec/eval/__import__. `bar.open` (an attribute, not called) is not a
    read.
    """
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in (_FILE_READS | _DYNAMIC):
            return True
        if isinstance(node, ast.Attribute) and node.attr in (
                (_FILE_READS - {"open"}) | _DYNAMIC):
            return True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "open":
            return True
        if isinstance(node, ast.ImportFrom) and any(
                a.name in (_FILE_READS | _DYNAMIC) for a in node.names):
            return True
        if isinstance(node, ast.Import) and any(
                a.name.split(".")[0] in _READER_MODULES for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and (
                (node.module or "").split(".")[0] in _READER_MODULES):
            return True
        if isinstance(node, ast.Call):
            f = node.func
            fname = f.attr if isinstance(f, ast.Attribute) else \
                getattr(f, "id", "")
            if fname in ("__import__", "import_module"):
                return True
        if isinstance(node, ast.ImportFrom) and any(
                a.name in _CSV_CALLS for a in node.names):
            return True
        if isinstance(node, ast.Attribute) and node.attr in _CSV_CALLS:
            return True
        if isinstance(node, ast.Name) and node.id in _CSV_CALLS:
            return True
        if isinstance(node, ast.Constant) and node.value in _CSV_CALLS:
            return True
    return False


def test_every_csv_reader_is_allowlisted():
    """Reads repository scripts (read-only)."""
    offenders = [p.name for p in sorted((ROOT / "scripts").glob("*.py"))
                 if _bypasses(p) and p.name not in ALLOWLIST]
    assert offenders == []


def test_every_script_is_classified():
    """The binding coverage rule (Codex round 5).

    Five rounds showed that a static detector can always be evaded by an
    ordinary alias (`read_file = Path.open`). So coverage no longer depends
    on detection: every script under scripts/ must appear in ALLOWLIST with
    a reviewed reason, whatever it contains. A new script fails this test
    until someone reads it and records how it gets bars. `_bypasses` stays
    as an extra tripwire. Reads repository scripts (read-only).
    """
    unlisted = [p.name for p in sorted((ROOT / "scripts").glob("*.py"))
                if p.name not in ALLOWLIST]
    assert unlisted == []


def test_the_inventory_catches_an_evasion_the_detector_misses(tmp_path):
    # Codex round 5's probe: invisible to _bypasses, caught by the inventory.
    rogue = tmp_path / "rogue.py"
    rogue.write_text("from pathlib import Path\nread_file = Path.open\n"
                     "rows = [l.split(',') for l in read_file(Path(p))]\n",
                     encoding="utf-8")
    assert not _bypasses(rogue)
    assert rogue.name not in ALLOWLIST


def test_the_coverage_check_catches_bypassing_scripts(tmp_path):
    cases = {
        "plain.py": "import csv\nrows = list(csv.reader(open("
                    "'data/BTCUSDT_240m_bars.csv')))\n",
        # Codex round 1: imports the loader, reads the file anyway
        "unused_loader.py": "from stop_distribution import load_bars\n"
                            "import csv\nrows = list(csv.DictReader(open("
                            "'data/BTCUSDT_240m_bars.csv')))\n",
        # Codex round 1: the path is an argument
        "dynamic.py": "import csv, sys\nrows = list(csv.DictReader("
                      "open(sys.argv[1])))\n",
        "pandas.py": "import pandas as pd\ndf = pd.read_csv(path)\n",
        # Codex round 2: aliased import
        "aliased.py": "from csv import DictReader as read_rows\n"
                      "from stop_distribution import load_bars\n"
                      "rows = list(read_rows(open(path)))\n",
        "module_alias.py": "import csv as c\nrows = list(c.reader(open(p)))\n",
        "rebound.py": "import csv\nf = csv.DictReader\nrows = list(f(open(p)))\n",
        "getattr.py": "import csv\nf = getattr(csv, 'reader')\n",
        # Codex round 3: computed attribute name
        "computed.py": "import csv\nrows = list(getattr(csv, 'Dict' + "
                       "'Reader')(open(path)))\n",
        "dunder_import.py": "m = __import__('c' + 'sv')\n",
        "importlib.py": "import importlib\nm = importlib.import_module(x)\n",
        # Codex round 4: aliased import_module, and parsing by hand
        "alias_import_module.py": "from importlib import import_module as "
                                  "load_module\nm = load_module('csv')\n",
        "manual.py": "rows = [l.split(',') for l in open(path)]\n",
        "path_open.py": "from pathlib import Path\n"
                        "rows = Path(p).open().read().split(',')\n",
        "read_text.py": "from pathlib import Path\n"
                        "rows = Path(p).read_text().split(',')\n",
        "exec.py": "exec(code)\n",
    }
    for name, text in cases.items():
        rogue = tmp_path / name
        rogue.write_text(text, encoding="utf-8")
        assert _bypasses(rogue), name


def test_a_bar_field_named_open_is_not_a_file_read(tmp_path):
    clean = tmp_path / "clean.py"
    clean.write_text("x = bar.open + bar.close\n", encoding="utf-8")
    assert not _bypasses(clean)


def test_sealed_loaders_really_call_the_seal():
    """Reads repository scripts (read-only)."""
    for name in SEALED_LOADERS:
        assert "withhold_sealed(" in (ROOT / "scripts" / name).read_text(
            encoding="utf-8-sig"), name


def test_allowlist_entries_exist_and_have_reasons():
    for name, reason in ALLOWLIST.items():
        assert (ROOT / "scripts" / name).is_file(), name
        assert reason.strip()


def test_operational_scan_outputs_never_feed_research():
    """D40: only the scan itself touches its signal log. Reads source (read-only)."""
    assert seal.OPERATIONAL_EXEMPT == ("b1_signal_scan.py",)
    readers = [p.relative_to(ROOT).as_posix()
               for root in ("src", "scripts")
               for p in (ROOT / root).rglob("*.py")
               if ("signal_log" in p.read_text(encoding="utf-8-sig")
                   or "b1_signal_log" in p.read_text(encoding="utf-8-sig"))]
    assert sorted(readers) == ["scripts/b1_signal_scan.py",
                               "src/bybit_ai_exec/signal_log.py"]


# -- item 2: B1 research and the funnel refuse sealed bars -------------------

def test_b1_engines_refuse_sealed_bars():
    from backtest_trend import backtest
    from bybit_ai_exec.b1_walkforward import _simulate

    bars = _bars(datetime(2026, 11, 1, tzinfo=UTC), 300)   # runs past 12-07
    with pytest.raises(seal.SealRefusal):
        _simulate(bars, entry_lookback=55, exit_lookback=20, ema_period=200,
                  rt_cost=Decimal("0.001"),
                  on_evaluation=lambda *_args: None)
    with pytest.raises(seal.SealRefusal):
        backtest(bars, rt_cost=Decimal("0.001"))


def test_funnel_cache_hit_cannot_skip_the_seal(tmp_path):
    from funnel_stages import cached_stage1
    from bybit_ai_exec.edgelab import stage1

    config = load_config()
    cost = stage1.CostModel(round_trip_fraction=Decimal("0.001"),
                            version=config.cost_model_version)
    clean = _bars(datetime(2026, 1, 1, tzinfo=UTC), 60)
    cached_stage1(clean, data_class=DEV, cost=cost, config=config,
                  cache_dir=tmp_path / "c")
    sealed = _bars(datetime(2026, 12, 6, tzinfo=UTC), 12)
    with pytest.raises(seal.SealRefusal):
        cached_stage1(sealed, data_class=DEV, cost=cost, config=config,
                      cache_dir=tmp_path / "c")


# -- item 4: seal ledger -----------------------------------------------------

def _write_series(data, rows):
    csv_path = data / "BTCUSDT_240m_bars.csv"
    lines = ["bar_open_utc,open,high,low,close,volume,turnover"]
    lines += [f"{stamp},1,2,0.5,1.5,1,1" for stamp in rows]
    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    import hashlib
    manifest = data / "BTCUSDT_240m_manifest.json"
    manifest.write_text(json.dumps({
        "csv_sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
        "dataset_identity": "b" * 64}), encoding="utf-8")
    return csv_path, manifest


NOW = datetime(2026, 12, 8, tzinfo=UTC)


def test_record_and_verify_seal(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    csv_path, manifest = _write_series(
        data, ["2026-12-06T20:00:00Z", "2026-12-07T00:00:00Z"])
    ledger = tmp_path / "SEAL_LEDGER.jsonl"
    record = seal.record_seal(csv_path, manifest, ledger, now=NOW)
    assert record["rows_before_cutoff"] == 1
    assert record["rows_at_or_after_cutoff"] == 1
    assert record["dataset_identity"] == "b" * 64
    assert seal.verify_seal(ledger, data) == []
    # a changed CSV is detected
    csv_path.write_text(csv_path.read_text() + "2026-12-07T04:00:00Z,1,2,0.5,1.5,1,1\n",
                        encoding="utf-8")
    assert any("csv_sha256" in p[2] for p in seal.verify_seal(ledger, data))


def test_a_tampered_seal_record_is_detected(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    csv_path, manifest = _write_series(data, ["2026-12-06T20:00:00Z"])
    ledger = tmp_path / "SEAL_LEDGER.jsonl"
    seal.record_seal(csv_path, manifest, ledger, now=NOW)
    seal.record_seal(csv_path, manifest, ledger, now=NOW)
    lines = ledger.read_text(encoding="utf-8").splitlines()
    lines[0] = lines[0].replace('"rows_before_cutoff": 1', '"rows_before_cutoff": 9')
    ledger.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(seal.SealError):
        seal.verify_seal(ledger, data)


def test_a_refresh_appends_exactly_one_seal_record(tmp_path, monkeypatch):
    import refresh_bars as R

    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setattr(R, "DATA_DIR", data)
    monkeypatch.setattr(R, "LIVE_CSV", data / "BTCUSDT_240m_bars.csv")
    monkeypatch.setattr(R, "LIVE_MANIFEST", data / "BTCUSDT_240m_manifest.json")
    monkeypatch.setattr(R, "STAGING_CSV", data / ".staging.csv")
    monkeypatch.setattr(R, "STAGING_MANIFEST", data / ".staging.json")
    ledger = tmp_path / "SEAL_LEDGER.jsonl"
    monkeypatch.setattr(R, "SEAL_LEDGER", ledger)
    step = 240 * 60 * 1000
    first = int(R.FIRST_BAR_UTC.timestamp() * 1000)
    rows = [[str(first + i * step), "100", "101", "99", "100", "10", "1000"]
            for i in range(10)]
    now = R.FIRST_BAR_UTC + timedelta(minutes=240 * 10)
    R.refresh(now=now, fetch=lambda *a, **k: (rows, [b"raw"]))
    records = seal.ledger_records(ledger)
    assert len(records) == 1
    assert records[0]["rows_before_cutoff"] == 10
    assert seal.verify_seal(ledger, data) == []


def test_the_real_seal_ledger_is_not_written_by_tests():
    """Reads the repository (read-only)."""
    assert not (ROOT / seal.SEAL_LEDGER).exists()
