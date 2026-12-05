"""T-S1: the refresh either produces the spec's dataset or refuses.

Every test here drives `refresh()` with an injected fetch, so no test touches
the network. The point of the card is that a bad fetch cannot reach the live
file, so most of these tests assert that the live file is *unchanged*.
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import refresh_bars as R  # noqa: E402

FIRST = R.FIRST_BAR_UTC
STEP_MS = 240 * 60 * 1000


def _row(index, *, close="100"):
    """One Bybit-shaped kline row, `index` steps after the spec's first bar."""
    stamp = int(FIRST.timestamp() * 1000) + index * STEP_MS
    return [str(stamp), "100", "101", "99", close, "10", "1000"]


def _rows(count, *, start=0):
    return [_row(start + i) for i in range(count)]


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """Point the module's paths at a temp directory and seed a live file."""
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setattr(R, "DATA_DIR", data)
    monkeypatch.setattr(R, "LIVE_CSV", data / "BTCUSDT_240m_bars.csv")
    monkeypatch.setattr(R, "LIVE_MANIFEST", data / "BTCUSDT_240m_manifest.json")
    monkeypatch.setattr(R, "STAGING_CSV", data / ".staging.csv")
    monkeypatch.setattr(R, "STAGING_MANIFEST", data / ".staging.json")
    # D39: never append to the real seal ledger from a test.
    monkeypatch.setattr(R, "SEAL_LEDGER", tmp_path / "SEAL_LEDGER.jsonl")
    R.LIVE_CSV.write_text("bar_open_utc,open,high,low,close,volume,turnover\n"
                          "2020-07-12T04:00:00Z,1,1,1,1,1,1\n", encoding="utf-8")
    R.LIVE_MANIFEST.write_text('{"rows": 1}\n', encoding="utf-8")
    return data


def _now_after(count):
    """A clock just after the last bar of a `count`-bar series."""
    return FIRST + timedelta(minutes=240 * count)


def _fetch(rows, pages=(b"raw",)):
    def fetch(symbol, interval, days, category, now=None):
        return rows, list(pages)
    return fetch


def test_a_valid_fetch_replaces_the_live_file(sandbox):
    rows = _rows(10)
    manifest = R.refresh(now=_now_after(10), fetch=_fetch(rows))
    assert manifest["rows"] == 10
    assert manifest["symbol"] == "BTCUSDT"
    assert manifest["interval"] == "240"
    assert R.LIVE_CSV.read_text(encoding="utf-8").count("\n") == 11
    assert json.loads(R.LIVE_MANIFEST.read_text(encoding="utf-8"))["rows"] == 10


def test_a_dry_run_validates_but_does_not_replace(sandbox):
    before = R.LIVE_CSV.read_bytes()
    manifest = R.refresh(now=_now_after(10), dry_run=True, fetch=_fetch(_rows(10)))
    assert manifest["rows"] == 10
    assert R.LIVE_CSV.read_bytes() == before


def test_a_fetch_that_does_not_reach_the_spec_start_is_refused(sandbox):
    before = R.LIVE_CSV.read_bytes()
    with pytest.raises(R.RefreshError, match="is missing from the fetch"):
        R.refresh(now=_now_after(10), fetch=_fetch(_rows(10, start=5)))
    assert R.LIVE_CSV.read_bytes() == before


def test_earlier_history_is_trimmed_to_the_spec_start(sandbox):
    """Bybit serves more history than the spec covers; the extra is dropped."""
    rows = _rows(14, start=-4)
    manifest = R.refresh(now=_now_after(10), fetch=_fetch(rows))
    assert manifest["rows"] == 10
    first = R.LIVE_CSV.read_text(encoding="utf-8").splitlines()[1]
    assert first.startswith("2020-07-12T04:00:00Z")


def test_a_gap_is_refused_and_the_live_file_survives(sandbox):
    before = R.LIVE_CSV.read_bytes()
    rows = _rows(5) + _rows(5, start=6)
    with pytest.raises(R.RefreshError, match="gap of 1 bar"):
        R.refresh(now=_now_after(11), fetch=_fetch(rows))
    assert R.LIVE_CSV.read_bytes() == before


def test_a_duplicate_bar_is_refused(sandbox):
    rows = _rows(5) + [_row(4)]
    with pytest.raises(R.RefreshError, match="duplicate bar"):
        R.refresh(now=_now_after(6), fetch=_fetch(rows))


def test_an_out_of_order_bar_is_refused(sandbox):
    """A swap is caught as a gap first; the validator reports one defect."""
    rows = _rows(5)
    rows[3], rows[4] = rows[4], rows[3]
    with pytest.raises(R.RefreshError, match="gap of 1 bar"):
        R.refresh(now=_now_after(6), fetch=_fetch(rows))


def test_an_out_of_order_bar_is_named_when_it_is_not_a_gap(sandbox):
    """A bar moved earlier than its predecessor is out of order, not a gap."""
    path = sandbox / "bad.csv"
    path.write_text(
        "bar_open_utc,open,high,low,close,volume,turnover\n"
        "2020-07-12T04:00:00Z,1,1,1,1,1,1\n"
        "2020-07-12T08:00:00Z,1,1,1,1,1,1\n"
        "2020-07-12T12:00:00Z,1,1,1,1,1,1\n"
        "2020-07-12T10:00:00Z,1,1,1,1,1,1\n", encoding="utf-8")
    with pytest.raises(R.RefreshError, match="out-of-order bar"):
        R.validate_csv(path, now=_now_after(10))


def test_an_unclosed_final_bar_is_refused(sandbox):
    """The last bar's close is the last traded price, not a settled close."""
    rows = _rows(10)
    with pytest.raises(R.RefreshError, match="not closed yet"):
        R.refresh(now=_now_after(9), fetch=_fetch(rows))


def test_an_empty_fetch_is_refused(sandbox):
    with pytest.raises(R.RefreshError, match="no rows"):
        R.refresh(now=_now_after(10), fetch=_fetch([]))


def test_a_fetch_error_is_reported_as_a_refresh_error(sandbox):
    from fetch_bars import FetchError

    def failing(*args, **kwargs):
        raise FetchError("network down")

    with pytest.raises(R.RefreshError, match="fetch failed"):
        R.refresh(now=_now_after(10), fetch=failing)


def test_a_file_that_starts_later_than_the_spec_is_refused(sandbox):
    """The validator's own start check, independent of the fetch trim.

    `_trim_to_spec_start` guarantees the start for a real fetch, so this check
    is only reachable by calling the validator directly. It is still the check
    that would catch a staged file written by anything else.
    """
    path = sandbox / "late.csv"
    path.write_text(
        "bar_open_utc,open,high,low,close,volume,turnover\n"
        "2020-07-13T00:00:00Z,1,1,1,1,1,1\n", encoding="utf-8")
    with pytest.raises(R.RefreshError, match="the spec requires"):
        R.validate_csv(path, now=_now_after(10))


def test_wrong_columns_are_refused(sandbox):
    path = sandbox / "bad.csv"
    path.write_text("stamp,o,h,l,c\n2020-07-12T04:00:00Z,1,1,1,1\n",
                    encoding="utf-8")
    with pytest.raises(R.RefreshError, match="columns are"):
        R.validate_csv(path, now=_now_after(10))


def test_an_unparseable_timestamp_is_refused(sandbox):
    path = sandbox / "bad.csv"
    path.write_text(
        "bar_open_utc,open,high,low,close,volume,turnover\n"
        "not-a-date,1,1,1,1,1,1\n", encoding="utf-8")
    with pytest.raises(R.RefreshError, match="unparseable timestamp"):
        R.validate_csv(path, now=_now_after(10))


def test_the_manifest_records_the_hash_of_the_file_it_describes(sandbox):
    manifest = R.refresh(now=_now_after(10), fetch=_fetch(_rows(10)))
    assert manifest["csv_sha256"] == R._sha256(R.LIVE_CSV)
    assert manifest["csv"] == "BTCUSDT_240m_bars.csv"
    assert manifest["first_bar_utc"] == str(int(FIRST.timestamp() * 1000))


def test_the_live_file_is_replaced_atomically(sandbox, monkeypatch):
    """The card requires an atomic replace, so the live file is never written.

    A copy over the live path leaves a window in which the file is half old and
    half new. `os.replace` does not: the live path either names the old file or
    the new one. This test asserts the mechanism, because the failure it guards
    against is a torn file, which no assertion on the final contents can see.
    """
    calls = []
    real_replace = R.os.replace

    def recording_replace(src, dst):
        calls.append((Path(src).name, Path(dst).name))
        return real_replace(src, dst)

    monkeypatch.setattr(R.os, "replace", recording_replace)
    R.refresh(now=_now_after(10), fetch=_fetch(_rows(10)))

    assert calls == [
        (R.STAGING_MANIFEST.name, R.LIVE_MANIFEST.name),
        (R.STAGING_CSV.name, R.LIVE_CSV.name),
    ]


def test_the_staging_files_do_not_survive_a_successful_run(sandbox):
    R.refresh(now=_now_after(10), fetch=_fetch(_rows(10)))
    assert not R.STAGING_CSV.exists()
    assert not R.STAGING_MANIFEST.exists()


def test_the_staging_files_do_not_survive_a_refused_run(sandbox):
    with pytest.raises(R.RefreshError):
        R.refresh(now=_now_after(10), fetch=_fetch(_rows(10, start=5)))
    assert not R.STAGING_CSV.exists()
    assert not R.STAGING_MANIFEST.exists()


def test_the_symbol_and_interval_are_not_caller_choices():
    """The card refuses any symbol but the spec's, so there is no parameter."""
    assert R.SYMBOL == "BTCUSDT"
    assert R.INTERVAL == "240"
    assert R.CATEGORY == "linear"
    assert R.FIRST_BAR_UTC == datetime(2020, 7, 12, 4, 0,
                                       tzinfo=timezone.utc)


def test_the_spec_names_the_same_first_bar():
    """The constant is copied from the spec; this catches the two drifting."""
    spec = json.loads((ROOT / "specs" / "b1-btcusdt-h4-v1.json").read_text(
        encoding="utf-8"))
    assert spec["data_start_utc"] == "2020-07-12T04:00:00Z"
    assert R.FIRST_BAR_UTC.strftime("%Y-%m-%dT%H:%M:%SZ") == spec["data_start_utc"]
