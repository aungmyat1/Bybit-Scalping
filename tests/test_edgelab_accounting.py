"""D41 Card B: EdgeLab accounting (B-1/B-2), by population and trial semantics.

The operative policy is "every evaluated cell is recorded", and the ledger
reconciles by identity. These regressions therefore check three separate things:

1. **What ran** â€” every population, including the EMA counterfactual, with its
   rejected-setup membership proved by stable setup ids (bar index), never by
   equality or disjointness of R values or by population counts.
2. **What is a distinct trial** â€” the reference cell and the EMA-gate-off
   counterfactual; replays, rescorings and diagnostics are not.
3. **What actually changed N** â€” measured against a copied ledger *and* a copied
   provenance file, because a pre-T-E1 identity can be aliased and add nothing.

Synthetic bars, temporary ledgers and provenance copies only.
"""
from __future__ import annotations

import json
import shutil
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import b1_edgelab_report as rep  # noqa: E402
from bybit_ai_exec.accounting import AccountingError, cell_search_row  # noqa: E402
from bybit_ai_exec.ledger import Ledger  # noqa: E402

REAL_LEDGER = ROOT / "docs" / "evidence" / "trials.jsonl"
REAL_PROVENANCE = ROOT / "docs" / "evidence" / "trial_provenance.jsonl"


def _bars(n=900, seed=5):
    """Synthetic H4 bars; reproduces the Checker's 7-taken/34-counterfactual case."""
    import random
    from datetime import datetime, timedelta, timezone

    from bybit_ai_exec.strategy.opening_range_fade import Bar

    rng = random.Random(seed)
    start = datetime(2020, 1, 1, tzinfo=timezone.utc)
    price = Decimal("100")
    out = []
    for i in range(n):
        drift = Decimal("0.004") if (i // 120) % 2 == 0 else Decimal("-0.004")
        move = drift + Decimal(str(rng.gauss(0, 0.008)))
        o = price
        c = (o * (1 + move)).quantize(Decimal("0.0001"))
        out.append(Bar(start + timedelta(hours=4 * i), o,
                       max(o, c) * Decimal("1.004"),
                       min(o, c) * Decimal("0.996"), c))
        price = c
    return out


def _write_csv(path, bars):
    rows = ["bar_open_utc,open,high,low,close,volume,turnover"]
    for b in bars:
        rows.append(f"{b.open_utc.strftime('%Y-%m-%dT%H:%M:%SZ')},{b.open},"
                    f"{b.high},{b.low},{b.close},1,1")
    Path(path).write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def cli_paths(tmp_path):
    data = _write_csv(tmp_path / "SYNTH_240m_bars.csv", _bars())
    # A copied ledger and provenance, so reconciliation runs exactly as it does
    # against the real pair without touching either.
    ledger = tmp_path / "trials.jsonl"
    provenance = tmp_path / "trial_provenance.jsonl"
    shutil.copyfile(REAL_LEDGER, ledger)
    shutil.copyfile(REAL_PROVENANCE, provenance)
    return {"data": data, "ledger": ledger, "provenance": provenance,
            "cache": tmp_path / "cache", "out": tmp_path / "report.md"}


@pytest.fixture
def empty_paths(tmp_path):
    data = _write_csv(tmp_path / "SYNTH_240m_bars.csv", _bars())
    return {"data": data, "ledger": tmp_path / "fresh.jsonl",
            "provenance": tmp_path / "trial_provenance.jsonl",
            "cache": tmp_path / "cache", "out": tmp_path / "report.md"}


def _run(monkeypatch, paths, *extra):
    monkeypatch.setattr(sys, "argv", [
        "b1_edgelab_report.py", "--data", str(paths["data"]),
        "--ledger", str(paths["ledger"]), "--cache-dir", str(paths["cache"]),
        "--out", str(paths["out"]), *extra])
    return rep.main()


def _collect(bars):
    events = []

    def hook(unit, **kw):
        events.append({"unit": unit, **kw})

    built = rep.build(bars, "0" * 64, on_evaluation=hook)
    return events, built


def _rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8")
            .splitlines() if line.strip()]


def _cli_rows(path):
    """Only the rows this CLI wrote, so a copied ledger's history is excluded."""
    return [r for r in _rows(path)
            if str(r.get("note", "")).startswith("B1 edgelab")]


# -- 1. what ran, proved by stable setup ids --------------------------------

def test_build_names_two_trials_and_five_non_trials():
    events, _built = _collect(_bars())
    trials = [e for e in events if e["treatment"] == "trial"]
    non_trials = [e for e in events if e["treatment"] == "non_trial"]

    assert [e["unit"] for e in trials] == ["reference", "counterfactual"]
    assert {e["relationship"] for e in trials} == {"new candidate"}
    assert {e["relationship"] for e in non_trials} == {
        "replay", "rescore", "diagnostic"}
    assert len(non_trials) == 5


def test_counterfactual_membership_is_disjoint_by_setup_id():
    """Membership, not R equality: the two populations share no setup id."""
    events, built = _collect(_bars())
    counter = [e for e in events if e["unit"] == "counterfactual"][0]
    taken_ids = [t["setup_id"] for t in built[3]]

    assert counter["setups"] == 34 and len(taken_ids) == 7
    assert len(counter["extra"]["setup_ids"]) == 34
    assert set(counter["extra"]["setup_ids"]).isdisjoint(set(taken_ids)), (
        "a setup id appeared in both the rejected and the taken populations")
    assert all(isinstance(i, int) for i in counter["extra"]["setup_ids"])


def test_counterfactual_values_are_its_own_population():
    events, _built = _collect(_bars())
    counter = [e for e in events if e["unit"] == "counterfactual"][0]
    assert len(counter["values"]) == counter["setups"] == 34
    assert counter["extra"]["rule_difference"] == "EMA200_ALIGNED_V1=off"
    assert counter["extra"]["population"] == "rejected_setups"
    assert counter["extra"]["taken_n"] == 7


# -- 2. identity: replays reuse, the counterfactual is distinct -------------

def test_the_counterfactual_row_carries_its_rule_difference(
        empty_paths, monkeypatch):
    assert _run(monkeypatch, empty_paths) == 0
    rows = _rows(empty_paths["ledger"])
    assert len(rows) == 2, "reference plus the counterfactual variant"
    counter = [r for r in rows
               if dict(r["params"]).get("ema_alignment") == "off"]
    assert len(counter) == 1
    assert dict(counter[0]["params"])["population"] == "rejected_setups"
    assert counter[0]["setups"] == 34
    reference = [r for r in rows if "ema_alignment" not in dict(r["params"])]
    assert len(reference) == 1 and reference[0]["setups"] == 7
    assert Ledger(empty_paths["ledger"]).trial_count() == 2


def test_the_reference_row_uses_the_established_identity_fields(
        empty_paths, monkeypatch):
    """The CLI row must match the identity `b1_grid`/`backtest_trend` write.

    The Checker found the CLI inventing a spec hash and a `recent_n` param,
    which made the same evaluation a different trial. This asserts the actual
    emitted row, not a reconstructed one.
    """
    assert _run(monkeypatch, empty_paths) == 0
    rows = _rows(empty_paths["ledger"])
    reference = [r for r in rows if "ema_alignment" not in dict(r["params"])][0]
    assert reference["spec_sha256"] == "b1-trend-following-v1"
    assert dict(reference["params"]) == {
        "entry_lookback": "55", "exit_lookback": "20", "ema_period": "200"}
    assert "recent_n" not in dict(reference["params"])
    assert "spec" not in dict(reference["params"])


def test_the_cli_reference_row_reconciles_to_the_historical_base_cell(
        cli_paths, monkeypatch):
    """End to end: the real CLI row, on the pinned content, aliases.

    The row is taken from the ledger the CLI wrote; nothing is reconstructed
    inside the test. The pinned content hash comes from the copied provenance
    record for the historical base cell.
    """
    ledger = Ledger(cli_paths["ledger"])
    provenance = ledger.provenance()

    assert _run(monkeypatch, cli_paths) == 0
    rows = _cli_rows(cli_paths["ledger"])
    reference = [r for r in rows if "ema_alignment" not in dict(r["params"])][0]

    # The historical base cell is the 55/20/200 cell on the pinned dataset. Its
    # legacy key is rebuilt from the provenance record's own `dataset_id` plus
    # the CLI row's rule, params and spec - the same probe the ledger uses. 29
    # records name this dataset, so selecting by `dataset_id` alone would pick
    # the wrong cell.
    from bybit_ai_exec.ledger import Trial

    record = next(r for r in provenance.values()
                  if r["dataset_id"] == "BTCUSDT_240m_bars")
    legacy_key = Trial(
        dataset_id=record["dataset_id"],
        spec_sha256=reference["spec_sha256"],
        cost_model_version=reference["cost_model_version"],
        rule=reference["rule"],
        params=tuple(tuple(p) for p in reference["params"]),
        setups=0, expectancy_r=Decimal("0"), sharpe_r=None,
        data_sha256=None, note="").legacy_key()
    assert legacy_key in provenance, (
        "the 55/20/200 base cell has no provenance record")
    pinned = provenance[legacy_key]["data_sha256"]

    # Rebuild the same Trial the CLI built, changing only the data content to
    # the pinned hash, and ask the ledger to reconcile it.
    on_pinned = Trial(
        dataset_id=reference["dataset_id"],
        spec_sha256=reference["spec_sha256"],
        cost_model_version=reference["cost_model_version"],
        rule=reference["rule"],
        params=tuple(tuple(p) for p in reference["params"]),
        setups=reference["setups"],
        expectancy_r=Decimal(reference["expectancy_r"]),
        sharpe_r=(Decimal(reference["sharpe_r"])
                  if reference["sharpe_r"] is not None else None),
        data_sha256=pinned, note=reference["note"])
    assert ledger.identity_of(on_pinned) == legacy_key, (
        "the CLI reference row does not reconcile to the historical base cell")


def test_a_rerun_adds_no_identity(empty_paths, monkeypatch):
    assert _run(monkeypatch, empty_paths) == 0
    first = Ledger(empty_paths["ledger"]).trial_count()
    assert _run(monkeypatch, empty_paths) == 0
    assert Ledger(empty_paths["ledger"]).trial_count() == first == 2


def test_non_trials_are_labelled_and_none_reach_the_ledger(
        empty_paths, monkeypatch, capsys):
    assert _run(monkeypatch, empty_paths) == 0
    out = capsys.readouterr().out
    assert out.startswith("RECORDED: 2 searched cell(s)")
    for relationship in ("replay", "rescore", "diagnostic"):
        assert f"({relationship})" in out
    assert "N is unchanged" in out


# -- 3. N is measured against a copied ledger and copied provenance --------

def test_n_impact_is_measured_and_reported(cli_paths, monkeypatch):
    before = Ledger(cli_paths["ledger"]).trial_count()
    assert _run(monkeypatch, cli_paths) == 0
    after = Ledger(cli_paths["ledger"]).trial_count()
    delta = after - before
    # Two trial events can add at most two identities, and may add fewer.
    assert 0 <= delta <= 2
    saved = cli_paths["out"].read_text(encoding="utf-8")
    assert f"newly added to this ledger: **{delta}**" in saved


def test_a_pinned_content_row_aliases_to_the_existing_legacy_trial(cli_paths):
    """The mechanism that makes a bare N+1 claim wrong: provenance aliasing."""
    ledger = Ledger(cli_paths["ledger"])
    provenance = ledger.provenance()
    legacy_key = next(
        (k for k, r in provenance.items()
         if r["dataset_id"] == "BTCUSDT_240m_bars"), None)
    assert legacy_key, "no pinned BTCUSDT base-cell provenance record"
    record = provenance[legacy_key]
    legacy = [t for t in ledger.entries() if t.legacy_key() == legacy_key][0]

    on_pinned = cell_search_row(
        dataset_id=legacy.dataset_id, params=tuple(legacy.params),
        setups=legacy.setups, expectancy_r=legacy.expectancy_r,
        data_sha256=record["data_sha256"], note="alias probe",
        spec_sha256=legacy.spec_sha256, rule=legacy.rule)
    assert ledger.identity_of(on_pinned) == legacy_key, (
        "a content row on the pinned data must reconcile to the legacy trial")

    before = ledger.trial_count()
    ledger.append(on_pinned)
    assert ledger.trial_count() == before, "an aliased row must not raise N"


def test_the_saved_report_reconciles_every_population(cli_paths, monkeypatch):
    assert _run(monkeypatch, cli_paths) == 0
    text = cli_paths["out"].read_text(encoding="utf-8")
    assert "## 0. Accounting reconciliation" in text
    for event in ("reference", "counterfactual", "funnel", "robustness",
                  "causality", "diagnosis"):
        assert f"`{event}" in text
    assert "n=34" in text and "n=7" in text
    assert "newly added to this ledger" in text
    assert "aliased pre-T-E1 row through provenance" in text


@pytest.mark.parametrize("n,seed,taken,rejected", [
    (900, 5, 7, 34),
    (600, 17, 5, 18),
])
def test_populations_are_derived_from_the_evaluation_not_hard_coded(
        tmp_path, monkeypatch, capsys, n, seed, taken, rejected):
    """Two fixtures with different populations must both be reported truthfully.

    The Checker found an unconditional sentence claiming 34 counterfactual and
    7 taken. Console, saved report and the recorded rows must agree with the
    evaluation that actually ran, for either fixture.
    """
    paths = {
        "data": _write_csv(tmp_path / "SYNTH_240m_bars.csv", _bars(n, seed)),
        "ledger": tmp_path / "trials.jsonl",
        "provenance": tmp_path / "trial_provenance.jsonl",
        "cache": tmp_path / "cache",
        "out": tmp_path / "report.md",
    }
    shutil.copyfile(REAL_LEDGER, paths["ledger"])
    shutil.copyfile(REAL_PROVENANCE, paths["provenance"])

    assert _run(monkeypatch, paths) == 0
    console = capsys.readouterr().out
    saved = paths["out"].read_text(encoding="utf-8")
    rows = _cli_rows(paths["ledger"])
    counter = [r for r in rows
               if dict(r["params"]).get("ema_alignment") == "off"][0]
    reference = [r for r in rows if "ema_alignment" not in dict(r["params"])][0]

    assert counter["setups"] == rejected
    assert reference["setups"] == taken
    for text in (console, saved):
        assert f"n={rejected}" in text, "counterfactual population not reported"
        assert f"the {taken} taken trades" in text, "taken population not reported"
    # The other fixture's numbers must not leak into this run's prose.
    other = 7 if taken == 5 else 5
    assert f"the {other} taken trades" not in saved


# -- preserved boundary behaviour -----------------------------------------

def test_hookless_build_refuses_before_evaluation(monkeypatch):
    reached = []

    def bomb(name):
        def explode(*_a, **_k):
            reached.append(name)
            raise AssertionError(f"{name} ran before refusal")
        return explode

    monkeypatch.setattr(rep, "_reference_trades", bomb("_reference_trades"))
    monkeypatch.setattr(rep.funnel, "run_funnel", bomb("run_funnel"))
    with pytest.raises(AccountingError, match="is a counted search"):
        rep.build(_bars(), "0" * 64)
    assert reached == []


def test_no_ledger_prints_the_exact_header_and_writes_nothing(
        empty_paths, monkeypatch, capsys):
    assert _run(monkeypatch, empty_paths, "--no-ledger") == 0
    out = capsys.readouterr().out
    assert out.startswith("NON_TRIAL: not counted - --no-ledger"), (
        "the required header must be the first thing printed")
    assert not empty_paths["ledger"].exists()
    saved = empty_paths["out"].read_text(encoding="utf-8")
    assert saved.startswith("NON_TRIAL: not counted")
    assert "## 0. Accounting reconciliation" in saved


def test_no_ledger_does_not_touch_the_tracked_ledger(empty_paths, monkeypatch):
    before = REAL_LEDGER.read_bytes()
    provenance_before = REAL_PROVENANCE.read_bytes()
    assert _run(monkeypatch, empty_paths, "--no-ledger") == 0
    assert REAL_LEDGER.read_bytes() == before
    assert REAL_PROVENANCE.read_bytes() == provenance_before


def test_build_is_inventoried_as_recording_the_counterfactual():
    from bybit_ai_exec.accounting import accounting_of_library

    state, reason = accounting_of_library("b1_edgelab_report.build")
    assert state == "counted"
    for phrase in ("treatment=", "non-trial", "counterfactual",
                   "distinct evaluated variant"):
        assert phrase in reason, phrase