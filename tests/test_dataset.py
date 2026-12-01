"""Tests for dataset verification.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-4 and defect D6.

The defect: the three timeframe files cover different windows, so a comparison
between them is not like-for-like. The tests that matter are the ones that
detect that, and the ones that refuse to repair data silently.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.dataset import (
    DataError,
    common_window,
    like_for_like,
    render,
    verify_bars,
)
from bybit_ai_exec.strategy.opening_range_fade import Bar

START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def series(count, *, start=START, step_minutes=15, price="100"):
    out = []
    for i in range(count):
        stamp = start + timedelta(minutes=step_minutes * i)
        p = Decimal(price)
        out.append(Bar(stamp, p, p + 1, p - 1, p))
    return out


# -- a clean series --------------------------------------------------------


def test_a_contiguous_series_is_clean():
    report = verify_bars(series(100), name="m15", interval_minutes=15)
    assert report.clean
    assert report.bars == 100
    assert report.problems() == []


def test_the_span_is_measured_in_days():
    report = verify_bars(series(97), interval_minutes=15)
    assert report.span_days == Decimal("1")


def test_an_empty_series_is_reported_not_raised():
    report = verify_bars([], name="empty")
    assert report.bars == 0
    assert report.first_utc is None
    assert report.span_days == Decimal("0")


# -- gaps ------------------------------------------------------------------


def test_a_missing_bar_is_detected():
    bars = series(10)
    del bars[5]
    report = verify_bars(bars, interval_minutes=15)
    assert len(report.gaps) == 1
    assert report.gaps[0].missing == 1
    assert not report.clean


def test_several_missing_bars_are_counted_together():
    bars = series(20)
    del bars[5:8]
    report = verify_bars(bars, interval_minutes=15)
    assert report.gaps[0].missing == 3


def test_a_gap_names_the_bar_it_follows():
    bars = series(10)
    del bars[5]
    report = verify_bars(bars, interval_minutes=15)
    assert report.gaps[0].after_utc == bars[4].open_utc


# -- duplicates and ordering -----------------------------------------------


def test_a_duplicate_timestamp_is_detected():
    bars = series(10)
    bars.insert(5, bars[4])
    report = verify_bars(bars, interval_minutes=15)
    assert report.duplicates == 1
    assert not report.clean


def test_an_out_of_order_bar_is_detected():
    bars = series(10)
    bars[3], bars[7] = bars[7], bars[3]
    report = verify_bars(bars, interval_minutes=15)
    assert report.out_of_order > 0
    assert not report.clean


# -- outliers --------------------------------------------------------------


def test_a_flash_bar_is_flagged_but_does_not_fail_the_dataset():
    # A real flash crash is an outlier and is also real data, so it is a
    # warning rather than a failure.
    bars = series(100)
    p = Decimal("100")
    bars[50] = Bar(bars[50].open_utc, p, p + 500, p - 500, p)
    report = verify_bars(bars, interval_minutes=15)
    assert report.outliers
    assert report.clean  # outliers are not in `clean`


def test_a_short_series_has_no_outlier_estimate():
    assert verify_bars(series(2)).outliers == ()


# -- the like-for-like check (D6) ------------------------------------------


def test_datasets_over_the_same_window_are_like_for_like():
    a = verify_bars(series(100), name="m15", interval_minutes=15)
    b = verify_bars(series(100), name="h1", interval_minutes=15)
    ok, detail = like_for_like([a, b])
    assert ok
    assert "like-for-like" in detail


def test_datasets_over_different_windows_are_not_like_for_like():
    # The actual defect: M15 spans 406 days, H1 416, H4 499.
    short = verify_bars(series(100), name="m15", interval_minutes=15)
    long = verify_bars(series(200), name="h4", interval_minutes=15)
    ok, detail = like_for_like([short, long])
    assert not ok
    assert "not like-for-like" in detail
    assert "m15 spans" in detail


def test_the_common_window_is_the_intersection():
    a = verify_bars(series(100), name="a", interval_minutes=15)
    b = verify_bars(series(200), name="b", interval_minutes=15)
    window = common_window([a, b])
    assert window.start_utc == a.first_utc
    assert window.end_utc == a.last_utc


def test_a_common_window_needs_an_overlap():
    a = verify_bars(series(10), name="a", interval_minutes=15)
    later = START + timedelta(days=30)
    b = verify_bars(series(10, start=later), name="b", interval_minutes=15)
    with pytest.raises(DataError, match="do not overlap"):
        common_window([a, b])


def test_a_common_window_needs_at_least_one_dataset():
    with pytest.raises(DataError, match="no dataset"):
        common_window([verify_bars([], name="empty")])


def test_one_dataset_is_trivially_like_for_like():
    ok, detail = like_for_like([verify_bars(series(10), name="a")])
    assert ok
    assert "nothing to compare" in detail


# -- rendering -------------------------------------------------------------


def test_the_report_names_every_dataset_and_its_problems():
    bars = series(10)
    del bars[5]
    report = verify_bars(bars, name="m15", interval_minutes=15)
    text = render([report])
    assert "m15" in text
    assert "gap" in text


def test_the_report_says_none_when_a_dataset_is_clean():
    text = render([verify_bars(series(10), name="m15")])
    assert "none" in text


def test_the_report_includes_the_like_for_like_verdict():
    a = verify_bars(series(100), name="m15")
    b = verify_bars(series(200), name="h4")
    text = render([a, b], common_window([a, b]), like_for_like([a, b]))
    assert "Like-for-like" in text
    assert "**No.**" in text


# -- restricting to the common window --------------------------------------


def test_restrict_slices_to_the_coverage_window():
    from bybit_ai_exec.dataset import restrict

    bars = series(200)
    window = common_window([verify_bars(series(100), name="a")])
    kept = restrict(bars, window)
    assert len(kept) == 100
    assert kept[0].open_utc == bars[0].open_utc
    assert kept[-1].open_utc == bars[99].open_utc


def test_restricting_makes_a_comparison_like_for_like():
    from bybit_ai_exec.dataset import restrict

    short = series(100)
    long = series(200)
    window = common_window([verify_bars(short, name="a"),
                            verify_bars(long, name="b")])
    a = verify_bars(restrict(short, window), name="a")
    b = verify_bars(restrict(long, window), name="b")
    ok, _detail = like_for_like([a, b])
    assert ok


def test_restrict_rejects_a_non_coverage():
    from bybit_ai_exec.dataset import restrict

    with pytest.raises(DataError, match="Coverage"):
        restrict(series(10), {"start_utc": START})
