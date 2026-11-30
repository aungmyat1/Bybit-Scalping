from datetime import datetime, timedelta, timezone

import pytest

from bybit_ai_exec.windows import (
    WindowError,
    WindowKind,
    classify,
    in_macro_blackout,
    is_weekend,
    next_priority_window,
)

UTC = timezone.utc
# 2026-12-01 is a Tuesday, so weekday tests are unambiguous.
TUESDAY = datetime(2026, 12, 1, tzinfo=UTC)


def at(hour, minute=0, day=TUESDAY):
    return day.replace(hour=hour, minute=minute)


def test_london_open_is_a_priority_window():
    verdict = classify(at(8))
    assert verdict.kind is WindowKind.PRIORITY
    assert verdict.allowed


def test_us_equity_open_is_a_priority_window():
    verdict = classify(at(14))
    assert verdict.kind is WindowKind.PRIORITY
    assert verdict.allowed


def test_asian_midday_is_a_stand_down():
    verdict = classify(at(4))
    assert verdict.kind is WindowKind.STAND_DOWN
    assert not verdict.allowed


def test_a_quiet_afternoon_is_normal_and_allowed():
    verdict = classify(at(20))
    assert verdict.kind is WindowKind.NORMAL
    assert verdict.allowed


def test_the_weekend_is_a_stand_down():
    saturday = datetime(2026, 12, 5, 8, 0, tzinfo=UTC)
    verdict = classify(saturday)
    assert verdict.kind is WindowKind.STAND_DOWN
    assert not verdict.allowed


def test_the_weekend_stand_down_can_be_disabled():
    saturday = datetime(2026, 12, 5, 8, 0, tzinfo=UTC)
    verdict = classify(saturday, weekend_stand_down=False)
    assert verdict.kind is WindowKind.PRIORITY


def test_is_weekend_is_true_for_saturday_and_sunday():
    assert is_weekend(datetime(2026, 12, 5, tzinfo=UTC))
    assert is_weekend(datetime(2026, 12, 6, tzinfo=UTC))
    assert not is_weekend(TUESDAY)


def test_a_macro_release_blocks_trading():
    release = at(13, 30)
    verdict = classify(at(13, 25), releases=[release])
    assert verdict.kind is WindowKind.MACRO_BLACKOUT
    assert not verdict.allowed


def test_the_blackout_ends_after_the_window():
    release = at(13, 30)
    verdict = classify(at(14, 0), releases=[release])
    assert verdict.kind is not WindowKind.MACRO_BLACKOUT


def test_the_blackout_is_symmetric_around_the_release():
    release = at(13, 30)
    assert in_macro_blackout(at(13, 15), [release])
    assert in_macro_blackout(at(13, 45), [release])
    assert not in_macro_blackout(at(13, 14), [release])
    assert not in_macro_blackout(at(13, 46), [release])


def test_a_macro_blackout_outranks_the_weekend():
    saturday = datetime(2026, 12, 5, 13, 30, tzinfo=UTC)
    verdict = classify(saturday, releases=[saturday])
    assert verdict.kind is WindowKind.MACRO_BLACKOUT


def test_a_naive_release_time_is_rejected():
    with pytest.raises(WindowError):
        in_macro_blackout(at(13, 30), [datetime(2026, 12, 1, 13, 30)])


def test_a_naive_moment_is_rejected():
    with pytest.raises(WindowError):
        classify(datetime(2026, 12, 1, 8, 0))


def test_next_priority_window_finds_london_from_the_asian_session():
    found = next_priority_window(at(4))
    assert found is not None
    assert found.hour == 7


def test_next_priority_window_skips_the_weekend():
    friday_evening = datetime(2026, 12, 4, 20, 0, tzinfo=UTC)
    found = next_priority_window(friday_evening)
    assert found is not None
    assert found.weekday() == 0  # Monday


def test_next_priority_window_returns_none_when_nothing_is_found():
    assert next_priority_window(at(4), max_days=0) is None


def test_next_priority_window_rejects_negative_days():
    with pytest.raises(WindowError):
        next_priority_window(at(4), max_days=-1)
