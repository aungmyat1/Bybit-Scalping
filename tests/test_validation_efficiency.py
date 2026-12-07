"""T-E1 to T-E4: the optimisations must not change a single result.

Each test here is written so that it fails if the optimisation it covers changes
what the code computes. That is the whole point of the batch: the cards make the
validation faster, and a faster wrong answer is worse than a slow right one.

The mutation proofs (break the optimisation, watch a test fail) are recorded in
the Maker report; these tests are the permanent guard.
"""
from __future__ import annotations

import itertools
import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from bybit_ai_exec import b1_walkforward as W  # noqa: E402
from bybit_ai_exec import runcache  # noqa: E402
from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.ledger import Ledger, Trial, dispersion  # noqa: E402

DATA = ROOT / "data" / "BTCUSDT_240m_bars.csv"
GRID = tuple(itertools.product((40, 55, 70), (10, 20, 30), (150, 200, 250)))


@pytest.fixture(autouse=True)
def collecting_walkforward_accounting(monkeypatch):
    original_simulate = W._simulate
    original_run = W.run
    original_aligned = W.aligned_block_returns
    original_choose = W._choose_cell

    def simulate(*args, **kwargs):
        kwargs.setdefault("on_evaluation", lambda *_args: None)
        return original_simulate(*args, **kwargs)

    def run(*args, **kwargs):
        kwargs.setdefault("on_cell_evaluation", lambda *_a, **_k: None)
        return original_run(*args, **kwargs)

    def aligned(*args, **kwargs):
        kwargs.setdefault("on_pbo_evaluation", lambda *_a, **_k: None)
        return original_aligned(*args, **kwargs)

    def choose(*args, **kwargs):
        kwargs.setdefault("on_evaluation", lambda *_args: None)
        return original_choose(*args, **kwargs)

    monkeypatch.setattr(W, "_simulate", simulate)
    monkeypatch.setattr(W, "run", run)
    monkeypatch.setattr(W, "aligned_block_returns", aligned)
    monkeypatch.setattr(W, "_choose_cell", choose)


def _bars(limit=None):
    from stop_distribution import load_bars

    bars = load_bars(str(DATA))
    return bars if limit is None else bars[:limit]


def _trial(**overrides):
    base = dict(
        dataset_id="btcusdt-240m",
        spec_sha256="a" * 64,
        cost_model_version="costs-v1",
        rule="trend_following",
        params=(("entry_lookback", "55"), ("exit_lookback", "20"),
                ("ema_period", "200")),
        setups=149,
        expectancy_r=Decimal("0.221"),
        sharpe_r=Decimal("0.144"),
        data_sha256="b" * 64,
    )
    base.update(overrides)
    return Trial(**base)


# -- T-E1: run identity ----------------------------------------------------

def test_the_key_includes_the_cost_model():
    """A rerun under a different fee schedule is a different trial.

    Before T-E1 the key ignored `cost_model_version`, so a `costs-v2` rerun
    collapsed into the `costs-v1` trial and its Sharpe was discarded.
    """
    v1 = _trial(cost_model_version="costs-v1")
    v2 = _trial(cost_model_version="costs-v2")
    assert v1.key() != v2.key()


def test_the_key_includes_the_data_content_not_just_the_name():
    """A refreshed CSV with the same file name is a different trial."""
    original = _trial(data_sha256="b" * 64)
    refreshed = _trial(data_sha256="c" * 64)
    assert original.dataset_id == refreshed.dataset_id
    assert original.key() != refreshed.key()


def test_an_identical_rerun_is_the_same_trial(tmp_path):
    ledger = Ledger(tmp_path / "trials.jsonl")
    ledger.append(_trial())
    ledger.append(_trial())
    assert len(ledger.entries()) == 2
    assert ledger.trial_count() == 1


def test_a_changed_parameter_is_a_new_trial(tmp_path):
    ledger = Ledger(tmp_path / "trials.jsonl")
    ledger.append(_trial())
    ledger.append(_trial(params=(("entry_lookback", "40"),
                                 ("exit_lookback", "20"),
                                 ("ema_period", "200"))))
    assert ledger.trial_count() == 2


def test_a_row_without_a_data_hash_still_loads_and_keeps_its_old_key(tmp_path):
    """Rows written before T-E1 must not change identity.

    The existing ledger has 49 distinct keys computed without `data_sha256`.
    Recomputing them with a new field would silently renumber the whole history.
    """
    ledger = Ledger(tmp_path / "trials.jsonl")
    ledger.append(_trial(data_sha256=None))
    stored = ledger.entries()[0]
    assert stored.data_sha256 is None
    assert ledger.trial_count() == 1


def test_a_malformed_data_hash_is_refused():
    from bybit_ai_exec.ledger import LedgerError

    with pytest.raises(LedgerError, match="data_sha256"):
        _trial(data_sha256="not-a-hash")
    with pytest.raises(LedgerError, match="data_sha256"):
        _trial(data_sha256="B" * 64)  # uppercase is not the canonical form


def test_the_migration_table_reports_the_old_rows(tmp_path):
    ledger = Ledger(tmp_path / "trials.jsonl")
    ledger.append(_trial(data_sha256=None))
    ledger.append(_trial(data_sha256="c" * 64))
    table = ledger.migration_table()
    assert table["rows"] == 2
    assert table["with_data_sha256"] == 1
    assert table["without_data_sha256"] == 1


# -- T-E2: indicator cache -------------------------------------------------

@pytest.mark.skipif(not DATA.is_file(), reason="BTCUSDT H4 data not present")
def test_the_indicator_cache_returns_identical_series():
    bars = _bars(limit=2000)
    closes = [b.close for b in bars]
    highs = [b.high for b in bars]
    lows = [b.low for b in bars]

    W.clear_cache()
    cold_ema = W._ema_series(closes, 200)
    cold_don = W._donchian_series(highs, lows, 55)
    warm_ema = W._ema_series(closes, 200)
    warm_don = W._donchian_series(highs, lows, 55)

    assert cold_ema == warm_ema
    assert cold_don == warm_don
    hits, _misses = W.cache_stats()
    assert hits >= 2


@pytest.mark.skipif(not DATA.is_file(), reason="BTCUSDT H4 data not present")
def test_a_different_window_does_not_reuse_a_cached_series():
    """The card's warning: a window's EMA is not the full-history EMA.

    Keying on the input content makes a wrong reuse impossible. This test proves
    the key actually distinguishes two windows that share a suffix.
    """
    bars = _bars(limit=2000)
    full = [b.close for b in bars]
    tail = full[500:]

    W.clear_cache()
    ema_full = W._ema_series(full, 200)
    ema_tail = W._ema_series(tail, 200)

    # The tail's EMA is seeded at its own first bar, so it differs from the
    # full series' value at the same bar. If the cache had reused the full
    # series, these would be equal.
    assert ema_tail[0] != ema_full[500]
    assert ema_tail[-1] != ema_full[-1]


@pytest.mark.skipif(not DATA.is_file(), reason="BTCUSDT H4 data not present")
def test_the_grid_is_identical_cold_and_warm():
    """27 cells, cold then warm: every per-trade R must match exactly."""
    bars = _bars(limit=3000)
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)

    W.clear_cache()
    cold = {cell: W._simulate(bars, entry_lookback=cell[0],
                              exit_lookback=cell[1], ema_period=cell[2],
                              rt_cost=rt) for cell in GRID}
    warm = {cell: W._simulate(bars, entry_lookback=cell[0],
                              exit_lookback=cell[1], ema_period=cell[2],
                              rt_cost=rt) for cell in GRID}

    for cell in GRID:
        assert cold[cell] == warm[cell], cell


@pytest.mark.skipif(not DATA.is_file(), reason="BTCUSDT H4 data not present")
def test_the_walk_forward_is_identical_cold_and_warm():
    bars = _bars(limit=None)
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)

    W.clear_cache()
    cold_folds, cold_pooled = W.run(bars, rt_cost=rt, test_days=180,
                                    min_train_days=365)
    warm_folds, warm_pooled = W.run(bars, rt_cost=rt, test_days=180,
                                    min_train_days=365)

    assert cold_pooled == warm_pooled
    assert [f.chosen.params() for f in cold_folds] == \
        [f.chosen.params() for f in warm_folds]
    assert [f.chosen.test_total_r for f in cold_folds] == \
        [f.chosen.test_total_r for f in warm_folds]


# -- T-E3: result cache ----------------------------------------------------

def test_the_cache_key_changes_with_every_component():
    base = dict(data_sha256="a" * 64, code_sha256="b" * 64,
                window_sha256="e" * 64,
                params={"entry_lookback": "55"}, cost_model_version="costs-v1")
    reference = runcache.cache_key(**base)

    assert runcache.cache_key(**dict(base, data_sha256="c" * 64)) != reference
    assert runcache.cache_key(**dict(base, code_sha256="d" * 64)) != reference
    # The round-3 check 9 finding: the window is part of the key, so two
    # windows of the same outer dataset cannot reuse each other's trades.
    assert runcache.cache_key(**dict(base, window_sha256="f" * 64)) != reference
    assert runcache.cache_key(**dict(base, cost_model_version="costs-v2")) \
        != reference
    assert runcache.cache_key(**dict(base, params={"entry_lookback": "40"})) \
        != reference


def test_the_cache_key_refuses_a_missing_component():
    with pytest.raises(runcache.RunCacheError):
        runcache.cache_key(data_sha256="", code_sha256="b" * 64,
                           window_sha256="e" * 64,
                           params={"a": "1"}, cost_model_version="costs-v1")
    with pytest.raises(runcache.RunCacheError):
        runcache.cache_key(data_sha256="a" * 64, code_sha256="b" * 64,
                           window_sha256="e" * 64,
                           params={}, cost_model_version="costs-v1")
    # A key without the window would collide across windows, which is the
    # defect, so it is refused rather than treated as "all windows".
    with pytest.raises(runcache.RunCacheError, match="window_sha256"):
        runcache.cache_key(data_sha256="a" * 64, code_sha256="b" * 64,
                           params={"a": "1"}, cost_model_version="costs-v1")


def test_a_cache_hit_returns_the_stored_payload(tmp_path):
    cache = runcache.RunCache(tmp_path / "cache")
    key = "k" * 64
    assert cache.get(key) is None
    cache.put(key, {"trades": ["1", "2"]})
    hit = cache.get(key)
    assert hit["trades"] == ["1", "2"]
    assert cache.stats()["hits"] == 1


def test_a_corrupt_entry_is_a_miss_not_a_crash(tmp_path):
    cache = runcache.RunCache(tmp_path / "cache")
    key = "k" * 64
    cache.put(key, {"trades": []})
    (tmp_path / "cache" / f"{key}.json").write_text("{not json", encoding="utf-8")
    assert cache.get(key) is None


def test_a_non_mapping_payload_is_a_miss_not_a_crash(tmp_path):
    """Checker finding 4: a JSON array raised AttributeError instead of missing."""
    cache = runcache.RunCache(tmp_path / "cache")
    key = "k" * 64
    cache.put(key, {"trades": []})
    (tmp_path / "cache" / f"{key}.json").write_text("[]", encoding="utf-8")
    assert cache.get(key) is None
    assert cache.stats()["misses"] == 1


def test_a_scalar_payload_is_a_miss_not_a_crash(tmp_path):
    cache = runcache.RunCache(tmp_path / "cache")
    key = "k" * 64
    cache.put(key, {"trades": []})
    (tmp_path / "cache" / f"{key}.json").write_text("7", encoding="utf-8")
    assert cache.get(key) is None


def test_the_code_version_covers_the_reference_simulation(tmp_path):
    """Checker finding 3: `backtest_trend` was outside the key."""
    assert "scripts/backtest_trend.py" in runcache.CODE_FILES


def test_a_disabled_cache_never_hits(tmp_path):
    cache = runcache.RunCache(tmp_path / "cache", enabled=False)
    key = "k" * 64
    cache.put(key, {"trades": []})
    assert cache.get(key) is None


def test_the_search_size_is_fixed_at_27(tmp_path):
    """A subset of the cells is a view of the 27-cell search, not a new one."""
    cache = runcache.RunCache(tmp_path / "cache")
    key = "k" * 64
    stored = cache.put(key, {"trades": []})
    assert stored["search_size"] == 27
    assert runcache.SEARCH_SIZE == 27


def test_the_code_version_changes_when_a_source_file_changes(tmp_path):
    """An edit to the rule must invalidate every cached result."""
    root = tmp_path / "repo"
    for relative in runcache.CODE_FILES:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("original", encoding="utf-8")
    before = runcache.code_version(root)

    target = root / runcache.CODE_FILES[0]
    target.write_text("changed", encoding="utf-8")
    assert runcache.code_version(root) != before


def test_a_missing_code_file_is_an_error_not_a_silent_skip(tmp_path):
    with pytest.raises(runcache.RunCacheError, match="missing"):
        runcache.code_version(tmp_path / "empty")


# -- T-E4: load once -------------------------------------------------------

@pytest.mark.skipif(not DATA.is_file(), reason="BTCUSDT H4 data not present")
def test_the_bars_cache_returns_the_same_objects():
    from stop_distribution import (bars_cache_stats, clear_bars_cache,
                                   load_bars_cached)

    clear_bars_cache()
    first = load_bars_cached(str(DATA))
    second = load_bars_cached(str(DATA))
    assert first is second
    hits, entries = bars_cache_stats()
    assert hits == 1
    assert entries == 1


@pytest.mark.skipif(not DATA.is_file(), reason="BTCUSDT H4 data not present")
def test_the_bars_cache_matches_a_fresh_parse():
    from stop_distribution import clear_bars_cache, load_bars, load_bars_cached

    clear_bars_cache()
    cached = load_bars_cached(str(DATA))
    fresh = load_bars(str(DATA))
    assert len(cached) == len(fresh)
    assert [(b.open_utc, b.close) for b in cached] == \
        [(b.open_utc, b.close) for b in fresh]

@pytest.mark.skipif(not DATA.is_file(), reason="BTCUSDT H4 data not present")
def test_the_bars_cache_rereads_a_replaced_file(tmp_path):
    """A refresh must be picked up, not served stale.

    The cache key is the file's content hash for exactly this reason. Without it
    a replaced CSV would be served from the old parse, and every later result
    would be computed on data that is no longer on disk.
    """
    import shutil

    from stop_distribution import clear_bars_cache, load_bars_cached

    copy = tmp_path / "bars.csv"
    shutil.copy(DATA, copy)
    clear_bars_cache()
    full = load_bars_cached(str(copy))

    lines = copy.read_text(encoding="utf-8").splitlines()
    copy.write_text("\n".join(lines[:100]) + "\n", encoding="utf-8")
    shorter = load_bars_cached(str(copy))

    assert len(full) > len(shorter)
    assert len(shorter) == 99  # header plus 99 data rows

def test_the_bars_cache_rereads_a_same_size_same_mtime_replacement(tmp_path):
    """Checker finding 5: size and mtime are not identity.

    A replacement that preserves both was served stale, so a refreshed CSV could
    be scored as the old one. Only the bytes distinguish them.
    """
    import os

    from stop_distribution import clear_bars_cache, load_bars_cached

    header = "bar_open_utc,open,high,low,close,volume,turnover\n"

    def row(i, close):
        stamp = f"2024-01-{1 + i // 6:02d}T{(i % 6) * 4:02d}:00:00Z"
        return f"{stamp},100.00,101.00,99.00,{close},10,1000\n"

    # Fixed-width closes so the two files are byte-for-byte the same length.
    first = header + "".join(row(i, f"{100.00 + i / 100:.2f}") for i in range(20))
    second = header + "".join(row(i, f"{100.50 + i / 100:.2f}") for i in range(20))
    assert len(first) == len(second)

    path = tmp_path / "bars.csv"
    path.write_text(first, encoding="utf-8")
    stat = path.stat()
    clear_bars_cache()
    before = load_bars_cached(str(path))

    path.write_text(second, encoding="utf-8")
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    after_stat = path.stat()
    assert after_stat.st_size == stat.st_size
    assert after_stat.st_mtime_ns == stat.st_mtime_ns

    after = load_bars_cached(str(path))
    assert len(before) == len(after) == 20
    assert before[-1].close != after[-1].close
    assert after[-1].close == Decimal("100.69")


def test_a_replayed_grid_appends_no_row_and_keeps_the_count(tmp_path):
    """Checker finding 2, end to end.

    Replaying the 27 cells must leave the trend population where it was. The
    first run adds the cells that were not recorded; the second adds nothing,
    because every cell is already a recorded trial.
    """
    import shutil
    import subprocess

    if not DATA.is_file():
        pytest.skip("BTCUSDT H4 data not present")
    ledger = tmp_path / "trials.jsonl"
    shutil.copy(ROOT / "docs" / "evidence" / "trials.jsonl", ledger)
    # The provenance records live beside the ledger and are what makes a replay
    # recognisable. Without them the count honestly increases; see
    # `test_without_provenance_a_replay_is_counted_as_a_new_trial`.
    shutil.copy(ROOT / "docs" / "evidence" / "trial_provenance.jsonl",
                tmp_path / "trial_provenance.jsonl")
    before = Ledger(ledger).trial_count(rule="trend_following")

    def run(tag):
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "b1_grid.py"),
             "--ledger", str(ledger), "--cache-dir", str(tmp_path / "cache"),
             "--out", str(tmp_path / f"{tag}.md")],
            check=True, capture_output=True, cwd=str(ROOT))
        return Ledger(ledger).trial_count(rule="trend_following")

    first = run("cold")
    second = run("warm")
    # The first run is not a replay: the live CSV has been refreshed since the
    # legacy rows were written, so its content hash differs and D27 makes each
    # cell a genuinely new trial. The invariant under test is the *second* run.
    assert first >= before
    assert second == first, "a replay of identical data inflated the trial count"
    assert (tmp_path / "cold.md").read_bytes() == (tmp_path / "warm.md").read_bytes()


def test_the_walk_forward_reuses_cells_across_runs(tmp_path):
    """T-E3 acceptance: a second identical run is served from the cache.

    The walk-forward simulates 27 cells per fold on the train window and one on
    the test window. A repeat run must hit, not recompute, and must return the
    same folds.
    """
    from bybit_ai_exec.costs import round_trip_cost

    if not DATA.is_file():
        pytest.skip("BTCUSDT H4 data not present")
    from stop_distribution import load_bars

    bars = load_bars(str(DATA))
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    cache = runcache.RunCache(tmp_path / "cache")
    sha = "c" * 64

    first, pooled_first = W.run(bars, rt_cost=rt, cache=cache, data_sha256=sha)
    after_first = cache.stats()
    second, pooled_second = W.run(bars, rt_cost=rt, cache=cache, data_sha256=sha)
    after_second = cache.stats()

    # Round-3 check 9: the pooled result must equal an uncached run's, not
    # merely equal the previous cached run.
    W.clear_cache()
    _fresh_folds, fresh_pooled = W.run(bars, rt_cost=rt, test_days=180,
                                       min_train_days=365)

    assert after_first["misses"] > 0, "the first run should compute the cells"
    assert after_second["hits"] > 0, "the second run did not hit"
    assert after_second["misses"] == after_first["misses"], \
        "the second run recomputed a cell it had already simulated"
    assert pooled_first == fresh_pooled, \
        "the cached walk-forward disagrees with a fresh computation"
    assert pooled_first == pooled_second
    assert [(f.chosen.entry_lookback, f.chosen.test_mean_r) for f in first] == \
        [(f.chosen.entry_lookback, f.chosen.test_mean_r) for f in second]
    assert [f.chosen.test_total_r for f in first] == \
        [f.chosen.test_total_r for f in _fresh_folds]


def test_a_cached_cell_returns_the_same_trades(tmp_path):
    """A cache hit must be indistinguishable from a fresh simulation."""
    from bybit_ai_exec.costs import round_trip_cost

    if not DATA.is_file():
        pytest.skip("BTCUSDT H4 data not present")
    from stop_distribution import load_bars

    bars = load_bars(str(DATA))
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    cache = runcache.RunCache(tmp_path / "cache")
    kwargs = dict(entry_lookback=55, exit_lookback=20, ema_period=200,
                  rt_cost=rt, cache=cache, data_sha256="d" * 64,
                  window_sha256=runcache.window_digest(bars))

    fresh = W._simulate(bars, **kwargs)
    cached = W._simulate(bars, **kwargs)
    assert fresh == cached
    assert cache.stats()["hits"] == 1


def test_a_cached_cell_keeps_the_entry_index(tmp_path):
    """`with_index=True` returns tuples; the cache must not flatten them."""
    from bybit_ai_exec.costs import round_trip_cost

    if not DATA.is_file():
        pytest.skip("BTCUSDT H4 data not present")
    from stop_distribution import load_bars

    bars = load_bars(str(DATA))
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    cache = runcache.RunCache(tmp_path / "cache")
    kwargs = dict(entry_lookback=55, exit_lookback=20, ema_period=200,
                  rt_cost=rt, with_index=True, cache=cache,
                  data_sha256="e" * 64,
                  window_sha256=runcache.window_digest(bars))

    fresh = W._simulate(bars, **kwargs)
    cached = W._simulate(bars, **kwargs)
    assert fresh == cached
    assert all(isinstance(t, tuple) and len(t) == 2 for t in cached)


def test_a_cached_cell_without_a_window_digest_is_refused(tmp_path):
    """Fail closed: no window digest means no key, not a shared key.

    The Checker's check 9 finding was that the key omitted the window, so two
    different windows reused each other's trades. Accepting a missing digest
    would recreate that collision silently.
    """
    from bybit_ai_exec.costs import round_trip_cost

    bars = _bars(limit=600)
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    cache = runcache.RunCache(tmp_path / "cache")
    with pytest.raises(W.WalkForwardError, match="window_sha256"):
        W._simulate(bars, entry_lookback=20, exit_lookback=10, ema_period=50,
                    rt_cost=rt, cache=cache, data_sha256="a" * 64)


def test_two_windows_of_the_same_data_do_not_collide(tmp_path):
    """Cached output must equal a fresh computation for every window.

    This is the check-9 regression: the two windows below share an outer data
    hash, so the old key returned the first window's trades for the second.
    """
    from bybit_ai_exec.costs import round_trip_cost

    full = _bars()
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    cell = dict(entry_lookback=20, exit_lookback=10, ema_period=50,
                rt_cost=rt, data_sha256="a" * 64)
    window_a, window_b = full[200:1200], full[1200:2200]
    assert runcache.window_digest(window_a) != runcache.window_digest(window_b)

    cache = runcache.RunCache(tmp_path / "cache")
    fresh_a = W._simulate(window_a, **cell)
    fresh_b = W._simulate(window_b, **cell)
    cached_a = W._simulate(window_a, cache=cache, **cell,
                           window_sha256=runcache.window_digest(window_a))
    cached_b = W._simulate(window_b, cache=cache, **cell,
                           window_sha256=runcache.window_digest(window_b))
    assert cached_a == fresh_a
    assert cached_b == fresh_b
    assert cache.stats()["misses"] == 2, "the two windows shared a cache entry"

    # And the repeat is a hit, not a recompute.
    assert W._simulate(window_a, cache=cache, **cell,
                       window_sha256=runcache.window_digest(window_a)) == fresh_a
    assert cache.stats()["hits"] == 1


def test_the_grid_reports_its_cache_hits(tmp_path):
    """T-E3 acceptance: the second grid run reports hits and appends no row."""
    import shutil
    import subprocess

    if not DATA.is_file():
        pytest.skip("BTCUSDT H4 data not present")
    ledger = tmp_path / "trials.jsonl"
    shutil.copy(ROOT / "docs" / "evidence" / "trials.jsonl", ledger)
    cache_dir = tmp_path / "cache"

    def run(tag):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "b1_grid.py"),
             "--ledger", str(ledger), "--cache-dir", str(cache_dir),
             "--out", str(tmp_path / f"{tag}.md")],
            check=True, capture_output=True, text=True, cwd=str(ROOT))
        return result.stdout

    run("cold")
    warm = run("warm")
    assert "cache" in warm.lower(), "the grid does not report its cache usage"
    assert "27 hit" in warm or "hits 27" in warm or "27/27" in warm, \
        f"expected 27 hits on the warm run, got: {warm[-400:]}"


def test_a_refreshed_dataset_is_a_new_trial_not_a_replay(tmp_path):
    """D27: a change of data is a new trial, and the count must say so.

    The legacy rows were produced on the CSV whose hash is recorded in
    `trial_provenance.jsonl`. The live CSV has since been refreshed, so its hash
    differs and the same 27 cells are 27 new trials. This is the honest
    increase, not inflation: the numbers were computed on different bars.
    """
    import shutil

    if not DATA.is_file():
        pytest.skip("BTCUSDT H4 data not present")
    ledger = tmp_path / "trials.jsonl"
    shutil.copy(ROOT / "docs" / "evidence" / "trials.jsonl", ledger)
    shutil.copy(ROOT / "docs" / "evidence" / "trial_provenance.jsonl",
                tmp_path / "trial_provenance.jsonl")

    led = Ledger(ledger)
    records = led.provenance()
    proven_hashes = {r["data_sha256"] for r in records.values()}
    live = runcache.file_sha256(DATA)
    assert live not in proven_hashes, (
        "the live CSV still matches the provenance hash; this test assumes a "
        "refresh has happened and would need rewriting if it has not")


def test_without_provenance_a_replay_is_counted_as_a_new_trial(tmp_path):
    """The honest larger number, stated rather than hidden.

    With no provenance record there is no evidence that a content row replays a
    legacy row, so the two are counted separately. That is the conservative
    direction for a deflation: it makes the search look larger, not smaller.
    """
    import shutil
    import subprocess

    if not DATA.is_file():
        pytest.skip("BTCUSDT H4 data not present")
    ledger = tmp_path / "trials.jsonl"
    shutil.copy(ROOT / "docs" / "evidence" / "trials.jsonl", ledger)
    before = Ledger(ledger).trial_count(rule="trend_following")
    assert not (tmp_path / "trial_provenance.jsonl").exists()

    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "b1_grid.py"),
         "--ledger", str(ledger), "--cache-dir", str(tmp_path / "cache"),
         "--out", str(tmp_path / "grid.md")],
        check=True, capture_output=True, cwd=str(ROOT))

    after = Ledger(ledger).trial_count(rule="trend_following")
    assert after > before, "without provenance the replay must not be aliased"


def _provenance_probe(tmp_path, *, with_record):
    """The Checker's probe: legacy row, replay, changed data, changed cost."""
    import dataclasses
    import json

    ledger = tmp_path / "trials.jsonl"
    legacy = Trial(dataset_id="BTCUSDT_240m_bars", spec_sha256="spec1",
                   cost_model_version="costs-v1", rule="trend_following",
                   params=(("ema_period", "200"),), setups=10,
                   expectancy_r="0.1", sharpe_r="0.2")
    Ledger(ledger).append(legacy)
    if with_record:
        (tmp_path / "trial_provenance.jsonl").write_text(
            json.dumps({"legacy_key": legacy.legacy_key(),
                        "data_sha256": "a" * 64,
                        "cost_model_version": "costs-v1",
                        "dataset_id": legacy.dataset_id,
                        "source": "test"}) + "\n", encoding="utf-8")

    led = Ledger(ledger)
    counts, sharpes = [led.trial_count()], [len(led.sharpes())]
    for trial in (dataclasses.replace(legacy, data_sha256="a" * 64),
                  dataclasses.replace(legacy, data_sha256="b" * 64),
                  dataclasses.replace(legacy, data_sha256="a" * 64,
                                      cost_model_version="costs-v2")):
        led.append(trial)
        counts.append(led.trial_count())
        sharpes.append(len(led.sharpes()))
    return counts, sharpes


def test_a_proven_replay_counts_once(tmp_path):
    """With a provenance record: 1, 1, 2, 3."""
    counts, sharpes = _provenance_probe(tmp_path, with_record=True)
    assert counts == [1, 1, 2, 3]
    assert sharpes == counts, "sharpes() must dedupe by the same identity"


def test_an_unproven_replay_counts_separately(tmp_path):
    """Without a record: 1, 2, 3, 4. The honest larger number."""
    counts, sharpes = _provenance_probe(tmp_path, with_record=False)
    assert counts == [1, 2, 3, 4]
    assert sharpes == counts


def test_a_changed_cost_version_is_a_new_trial_even_when_proven(tmp_path):
    """The record names one cost model; a different one is a different trial."""
    import dataclasses
    import json

    ledger = tmp_path / "trials.jsonl"
    legacy = Trial(dataset_id="d", spec_sha256="s", cost_model_version="costs-v1",
                   rule="r", params=(("a", "1"),), setups=1,
                   expectancy_r="0.1", sharpe_r="0.2")
    Ledger(ledger).append(legacy)
    (tmp_path / "trial_provenance.jsonl").write_text(
        json.dumps({"legacy_key": legacy.legacy_key(),
                    "data_sha256": "a" * 64,
                    "cost_model_version": "costs-v1",
                    "dataset_id": legacy.dataset_id,
                    "source": "test"}) + "\n", encoding="utf-8")
    led = Ledger(ledger)
    led.append(dataclasses.replace(legacy, data_sha256="a" * 64,
                                   cost_model_version="costs-v2"))
    assert led.trial_count() == 2


def test_the_stem_is_not_evidence_of_identity(tmp_path):
    """A renamed copy of the same content is the same trial, not a new one."""
    import dataclasses
    import json

    ledger = tmp_path / "trials.jsonl"
    legacy = Trial(dataset_id="original_name", spec_sha256="s",
                   cost_model_version="costs-v1", rule="r",
                   params=(("a", "1"),), setups=1,
                   expectancy_r="0.1", sharpe_r="0.2")
    Ledger(ledger).append(legacy)
    (tmp_path / "trial_provenance.jsonl").write_text(
        json.dumps({"legacy_key": legacy.legacy_key(),
                    "data_sha256": "a" * 64,
                    "cost_model_version": "costs-v1",
                    "dataset_id": legacy.dataset_id,
                    "source": "test"}) + "\n", encoding="utf-8")
    led = Ledger(ledger)
    led.append(dataclasses.replace(legacy, data_sha256="a" * 64,
                                   dataset_id="renamed_copy"))
    assert led.trial_count() == 1


def test_unproven_legacy_keys_are_listed(tmp_path):
    ledger = tmp_path / "trials.jsonl"
    Ledger(ledger).append(Trial(dataset_id="d", spec_sha256="s",
                                cost_model_version="costs-v1", rule="r",
                                params=(("a", "1"),), setups=1,
                                expectancy_r="0.1"))
    led = Ledger(ledger)
    assert len(led.unproven_legacy_keys()) == 1
    assert led.provenance() == {}


# -- A1: the pre-append resolver (Checker round 3, check 5) ----------------

def _proven_ledger(tmp_path, *, rows=3):
    """A legacy ledger plus provenance records, as the real repo has."""
    import json

    ledger = tmp_path / "trials.jsonl"
    legacy = []
    for index in range(rows):
        trial = Trial(dataset_id="BTCUSDT_240m_bars", spec_sha256="spec1",
                      cost_model_version="costs-v1", rule="trend_following",
                      params=(("ema_period", str(200 + index)),), setups=10,
                      expectancy_r="0.1", sharpe_r="0.2")
        Ledger(ledger).append(trial)
        legacy.append(trial)
    # Every record names the same CSV, which is what the real file does: the
    # content hash identifies the dataset, not the trial.
    with (tmp_path / "trial_provenance.jsonl").open("w", encoding="utf-8") as fh:
        for trial in legacy:
            fh.write(json.dumps({
                "legacy_key": trial.legacy_key(),
                "data_sha256": "a" * 64,
                "cost_model_version": "costs-v1",
                "dataset_id": trial.dataset_id,
                "source": "test"}) + "\n")
    return ledger, legacy


def test_a_pending_content_trial_resolves_before_it_is_appended(tmp_path):
    """The check-5 defect: resolution needed the content row to already exist.

    A caller asks "is this append redundant?" *before* appending. If the answer
    is only correct once the row is present, the first replay adds a redundant
    row and the count inflates.
    """
    import dataclasses

    ledger, legacy = _proven_ledger(tmp_path)
    led = Ledger(ledger)
    pending = dataclasses.replace(legacy[0], data_sha256="a" * 64)
    assert pending.content_key() not in {t.content_key() for t in led.entries()}
    assert led.identity_of(pending) == legacy[0].legacy_key()
    assert led.identity_of(pending) in led.identities()


def test_a_proven_replay_appends_no_row_on_the_first_run(tmp_path):
    """End to end: the caller-side skip must work on the cold run."""
    import dataclasses

    ledger, legacy = _proven_ledger(tmp_path)
    led = Ledger(ledger)
    before = led.trial_count()
    recorded = led.identities()
    for trial in legacy:
        pending = dataclasses.replace(trial, data_sha256="a" * 64)
        if led.identity_of(pending) not in recorded:
            led.append(pending)
            recorded.add(led.identity_of(pending))
    assert len(led.entries()) == len(legacy), "a proven replay appended a row"
    assert led.trial_count() == before


def test_a_pending_trial_with_changed_data_is_not_aliased(tmp_path):
    """Different content is a different trial, pending or not."""
    import dataclasses

    ledger, legacy = _proven_ledger(tmp_path)
    led = Ledger(ledger)
    changed = dataclasses.replace(legacy[0], data_sha256="b" * 64)
    assert led.identity_of(changed) == changed.content_key()
    assert led.identity_of(changed) not in led.identities()


def test_a_pending_trial_with_changed_costs_is_not_aliased(tmp_path):
    import dataclasses

    ledger, legacy = _proven_ledger(tmp_path)
    led = Ledger(ledger)
    changed = dataclasses.replace(legacy[0], data_sha256="a" * 64,
                                  cost_model_version="costs-v2")
    assert led.identity_of(changed) == changed.content_key()


def test_a_pending_trial_with_changed_params_is_not_aliased(tmp_path):
    """The record names one cell; a different cell is a different trial."""
    import dataclasses

    ledger, legacy = _proven_ledger(tmp_path)
    led = Ledger(ledger)
    changed = dataclasses.replace(legacy[0], data_sha256="a" * 64,
                                  params=(("ema_period", "999"),))
    assert led.identity_of(changed) == changed.content_key()


def test_a_renamed_pending_trial_still_aliases(tmp_path):
    """The file name is not evidence, so a rename must not create a trial."""
    import dataclasses

    ledger, legacy = _proven_ledger(tmp_path)
    led = Ledger(ledger)
    renamed = dataclasses.replace(legacy[0], data_sha256="a" * 64,
                                  dataset_id="renamed_copy")
    assert led.identity_of(renamed) == legacy[0].legacy_key()


def test_the_real_ledger_replay_leaves_every_statistic_unchanged(tmp_path):
    """Checker check 5, on the real ledger with the real provenance file.

    The historical CSV bytes are reconstructed from the Git blob with the
    recorded Windows line endings, so the content hash matches the provenance
    record. A cold replay must then add no row and move no statistic.
    """
    import shutil
    import subprocess

    if not DATA.is_file():
        pytest.skip("BTCUSDT H4 data not present")
    ledger = tmp_path / "trials.jsonl"
    shutil.copy(ROOT / "docs" / "evidence" / "trials.jsonl", ledger)
    shutil.copy(ROOT / "docs" / "evidence" / "trial_provenance.jsonl",
                tmp_path / "trial_provenance.jsonl")
    blob = subprocess.run(
        ["git", "show", "3eb18a7:data/BTCUSDT_240m_bars.csv"],
        capture_output=True, cwd=str(ROOT)).stdout
    if not blob:
        pytest.skip("the historical blob is not in this clone")
    historical = tmp_path / "BTCUSDT_240m_bars.csv"
    historical.write_bytes(blob.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))

    def snapshot():
        led = Ledger(ledger)
        return (len(led.entries()), led.trial_count(),
                led.trial_count(rule="trend_following"),
                len(led.sharpes(rule="trend_following")),
                dispersion(led.sharpes(rule="trend_following")))

    before = snapshot()
    for tag in ("cold", "warm"):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "b1_grid.py"),
             "--data", str(historical), "--ledger", str(ledger),
             "--cache-dir", str(tmp_path / "cache"),
             "--out", str(tmp_path / f"{tag}.md")],
            capture_output=True, text=True, cwd=str(ROOT))
        assert result.returncode == 0, result.stderr[-800:]
        assert snapshot() == before, f"the {tag} replay moved a statistic"


def test_the_real_ledger_has_provenance_for_every_trend_trial():
    """All 29 legacy trend identities require historical provenance.

    Content-identified evaluations carry their own data hash; deriving legacy
    aliases for them would invent historical provenance (see Trial.key).
    """
    led = Ledger(ROOT / "docs" / "evidence" / "trials.jsonl")
    records = led.provenance()
    assert len(records) == 29
    trend_keys = {t.legacy_key() for t in led.entries()
                  if t.rule == "trend_following" and t.data_sha256 is None}
    assert len(trend_keys) == 29
    assert trend_keys <= set(records), "a trend trial has no provenance record"
    for record in records.values():
        assert len(record["data_sha256"]) == 64
        assert record["cost_model_version"] == "costs-v1"
        assert record["source"].strip()


def test_the_full_history_is_cached_when_the_caller_opts_in():
    """FIX 2c: two EMA(200) requests on full BTC give 1 miss and 1 hit."""
    if not DATA.is_file():
        pytest.skip("BTCUSDT H4 data not present")
    from stop_distribution import load_bars

    closes = [b.close for b in load_bars(str(DATA))]
    assert len(closes) > W.CACHE_MAX_SERIES, "the fixture is not a long series"
    W.clear_cache()
    first = W._ema_series(closes, 200, long_series=True)
    second = W._ema_series(closes, 200, long_series=True)
    assert W.cache_stats() == (1, 1)
    assert first == second


def test_the_causality_attacks_keep_the_short_series_guard():
    """The guard still protects the one-shot prefixes it was added for."""
    if not DATA.is_file():
        pytest.skip("BTCUSDT H4 data not present")
    from stop_distribution import load_bars

    closes = [b.close for b in load_bars(str(DATA))]
    W.clear_cache()
    W._ema_series(closes, 200)
    W._ema_series(closes, 200)
    assert W.cache_stats() == (0, 2), "the default path must not cache long series"


def test_the_search_size_is_measured_not_declared(tmp_path):
    """AM-1: a five-cell view must not report a 27-cell search.

    The two numbers are named apart. `search_size()` is what this invocation
    asked the cache for; the deflation count comes from the ledger. An earlier
    warning told the reader to deflate on the cache access count, which would
    have shrunken a 27-cell campaign to a five-cell view.
    """
    cache = runcache.RunCache(tmp_path / "cache")
    for index in range(5):
        cache.get(f"cell-{index}")
    assert cache.search_size() == 5
    assert cache.stats()["search_size"] == 5
    assert cache.stats()["declared_search_size"] == 27
    # The deflation input is the declared grid, never the access count.
    assert cache.campaign_search_size() == 27
    assert cache.campaign_search_size(declared=False) == 5


def test_a_five_cell_view_keeps_the_campaign_count(tmp_path):
    """Checker check 6: viewing five cells of a 27-cell search keeps 27.

    The ledger is the record of the search; a subset view is a view of it. The
    cache access count is reported separately and is never the deflation input.
    """
    ledger = tmp_path / "trials.jsonl"
    led = Ledger(ledger)
    for index in range(27):
        led.append(_trial(params=(("ema_period", str(150 + index)),)))
    assert led.trial_count(rule="trend_following") == 27

    cache = runcache.RunCache(tmp_path / "cache")
    recorded = led.identities()
    for index in range(5):
        cache.get(f"view-{index}")
        trial = _trial(params=(("ema_period", str(150 + index)),))
        if led.identity_of(trial) not in recorded:
            led.append(trial)
            recorded.add(led.identity_of(trial))
    assert cache.search_size() == 5, "the view asked about five cells"
    assert led.trial_count(rule="trend_following") == 27, \
        "the view shrank the campaign count"


def test_renaming_the_dataset_does_not_reset_the_campaign_count(tmp_path):
    """Checker check 7: a rename is not a new search."""
    ledger = tmp_path / "trials.jsonl"
    led = Ledger(ledger)
    for index in range(27):
        led.append(_trial(params=(("ema_period", str(150 + index)),)))
    before = led.trial_count(rule="trend_following")
    recorded = led.identities()
    for index in range(27):
        renamed = _trial(dataset_id="renamed_copy",
                         params=(("ema_period", str(150 + index)),))
        if led.identity_of(renamed) not in recorded:
            led.append(renamed)
            recorded.add(led.identity_of(renamed))
    assert led.trial_count(rule="trend_following") == before == 27


def test_a_separate_campaign_has_its_own_count(tmp_path):
    """Checker check 7: a declared fixture campaign is its own search."""
    ledger = tmp_path / "fixture.jsonl"
    led = Ledger(ledger)
    for index in range(3):
        led.append(_trial(dataset_id="fixture_data",
                          params=(("ema_period", str(150 + index)),)))
    assert led.trial_count(rule="trend_following") == 3
    assert len(led.sharpes(rule="trend_following")) == 3


def test_the_cache_reports_hits_per_consumer(tmp_path):
    """Checker check 8: a total hit count cannot show which consumer reused."""
    cache = runcache.RunCache(tmp_path / "cache")
    cache.put("k" * 64, {"trades": []}, consumer="grid")
    cache.get("k" * 64, consumer="grid")
    cache.get("k" * 64, consumer="report")
    cache.get("j" * 64, consumer="report")
    stats = cache.consumer_stats()
    assert stats["grid"] == {"hits": 1, "misses": 0, "accesses": 1}
    assert stats["report"] == {"hits": 1, "misses": 1, "accesses": 2}


def test_a_cached_payload_round_trips_exact_decimals(tmp_path):
    """Checker check 8: canonical per-trade records keep exact Decimal values."""
    from datetime import datetime, timezone

    cache = runcache.RunCache(tmp_path / "cache")
    records = [{"side": "Buy", "r": Decimal("0.123456789012345678901234567"),
                "stop_frac": Decimal("0.01275417529330572808833678399"),
                "bars_held": 7, "entry_index": 354, "exit_index": 361,
                "entry_utc": datetime(2024, 5, 1, tzinfo=timezone.utc),
                "exit_utc": datetime(2024, 5, 2, tzinfo=timezone.utc),
                "entry": Decimal("11128"), "stop": Decimal("11000"),
                "exit_price": Decimal("11200"), "risk": Decimal("128"),
                "cost_r": Decimal("0.01922764578833693304535637149")}]
    cache.put("k" * 64, {"trades": runcache.trades_to_json(records)})
    back = runcache.trades_from_json(cache.get("k" * 64)["trades"])
    assert back == records
    assert back[0]["r"] == records[0]["r"]


def test_a_cached_record_with_an_untagged_field_is_refused():
    """Fail closed: a payload this module did not write is not decoded."""
    with pytest.raises(runcache.RunCacheError, match="no tag"):
        runcache.trades_from_json([{"r": "0.5"}])
    with pytest.raises(runcache.RunCacheError, match="must be an object"):
        runcache.trades_from_json(["0.5"])


def test_the_grid_and_the_report_share_one_cache_entry(tmp_path):
    """Checker check 8: cross-workload reuse, not two parallel computations."""
    import b1_edgelab_report as rep

    if not DATA.is_file():
        pytest.skip("BTCUSDT H4 data not present")
    from stop_distribution import load_bars

    bars = load_bars(str(DATA))
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    cache = runcache.RunCache(tmp_path / "cache")
    sha = runcache.file_sha256(DATA)
    window = runcache.window_digest(bars)

    records = W._simulate(bars, entry_lookback=55, exit_lookback=20,
                          ema_period=200, rt_cost=rt, records=True,
                          consumer="grid", cache=cache, data_sha256=sha,
                          window_sha256=window)
    assert cache.stats()["misses"] == 1
    built = rep.build(bars, "0" * 64, cache=cache, data_sha256=sha,
                          window_sha256=window,
                          on_evaluation=lambda *_a, **_k: None)
    ref = built[1]
    assert len(ref) == len(records)
    assert [t["r"] for t in ref] == [row["r"] for row in records]
    assert cache.consumer_stats()["report"]["hits"] == 1, \
        "the report re-simulated instead of reusing the grid's entry"


def test_the_report_matches_an_uncached_build(tmp_path):
    """A cache hit must not change a single number in the report."""
    import b1_edgelab_report as rep

    bars = _bars(limit=1200)
    cache = runcache.RunCache(tmp_path / "cache")
    sha = "a" * 64
    window = runcache.window_digest(bars)
    uncached = rep.build(bars, "0" * 64,
                             on_evaluation=lambda *_a, **_k: None)
    cached = rep.build(bars, "0" * 64, cache=cache, data_sha256=sha,
                           window_sha256=window,
                           on_evaluation=lambda *_a, **_k: None)
    assert [t["r"] for t in uncached[1]] == [t["r"] for t in cached[1]]
    assert uncached[4] == cached[4]  # the `same` flag
    assert uncached[5].pooled == cached[5].pooled


def test_the_walk_forward_pbo_consumer_records_hits(tmp_path):
    """Checker check 8: the PBO path must record its own cache usage."""
    bars = _bars(limit=1200)
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    cache = runcache.RunCache(tmp_path / "cache")
    sha, window = "a" * 64, runcache.window_digest(bars)
    W.aligned_block_returns(bars, rt_cost=rt, blocks=4, cache=cache,
                            data_sha256=sha, window_sha256=window)
    first = cache.consumer_stats()["pbo"]
    assert first["misses"] == 27 and first["hits"] == 0
    W.aligned_block_returns(bars, rt_cost=rt, blocks=4, cache=cache,
                            data_sha256=sha, window_sha256=window)
    second = cache.consumer_stats()["pbo"]
    assert second["hits"] == 27, "the PBO recomputed cells it had cached"


def test_a_long_series_is_not_cached():
    """The guard that keeps the cache from slowing the causality attacks.

    The attacks call the signal on a fresh prefix for every sampled bar, so each
    call is a guaranteed miss. Hashing a 14,000-element prefix to discover that
    made the EdgeLab report 7x slower (42 s -> 324 s, measured). A series longer
    than CACHE_MAX_SERIES must bypass the cache entirely.
    """
    long_series = [Decimal(i) for i in range(W.CACHE_MAX_SERIES + 1)]
    W.clear_cache()
    W._ema_series(long_series, 200)
    _hits, misses = W.cache_stats()
    assert misses == 1
    assert len(W._INDICATOR_CACHE) == 0


def test_a_short_series_is_cached():
    short = [Decimal(i) for i in range(100)]
    W.clear_cache()
    W._ema_series(short, 20)
    W._ema_series(short, 20)
    hits, _misses = W.cache_stats()
    assert hits == 1
    assert len(W._INDICATOR_CACHE) == 1


def test_the_guarded_and_unguarded_paths_agree():
    """The cache must not change a value, only whether it is stored."""
    values = [Decimal(i % 7) + Decimal("0.5") for i in range(500)]
    W.clear_cache()
    cached = W._ema_series(values, 50)
    uncached = W._ema_series_uncached(values, 50)
    assert cached == uncached

    highs = values
    lows = [v - 1 for v in values]
    W.clear_cache()
    assert W._donchian_series(highs, lows, 20) == \
        W._donchian_series_uncached(highs, lows, 20)
