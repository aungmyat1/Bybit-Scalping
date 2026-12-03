"""T-S2: the schedule is defined in UTC and converted without a zone dependency.

The defect these tests guard against is the doc's original example, which used a
local `-At` time. On a Rangoon machine that fires at 21:35 UTC the previous day.
"""
from __future__ import annotations

import sys
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bybit_ai_exec import schedule as S  # noqa: E402

RANGOON = timezone(timedelta(hours=6, minutes=30), "Asia/Rangoon")
UTC = timezone.utc


class _DstZone(tzinfo):
    """A zone with a US-style DST rule, so the conversion is tested without
    depending on the `tzdata` package being installed.

    Standard offset -5, daylight -4, from the second Sunday in March at 02:00
    local to the first Sunday in November at 02:00 local.
    """

    def __init__(self):
        super().__init__()

    @staticmethod
    def _nth_sunday(year, month, n):
        day = date(year, month, 1)
        offset = (6 - day.weekday()) % 7
        return day + timedelta(days=offset + 7 * (n - 1))

    def _is_dst(self, dt):
        start = datetime.combine(self._nth_sunday(dt.year, 3, 2),
                                 time(2), tzinfo=timezone.utc)
        end = datetime.combine(self._nth_sunday(dt.year, 11, 1),
                               time(2), tzinfo=timezone.utc)
        naive = dt.replace(tzinfo=None)
        return start.replace(tzinfo=None) <= naive < end.replace(tzinfo=None)

    def utcoffset(self, dt):
        if dt is None:
            return timedelta(hours=-5)
        return timedelta(hours=-4 if self._is_dst(dt) else -5)

    def dst(self, dt):
        return timedelta(hours=1) if dt is not None and self._is_dst(dt) else \
            timedelta(0)

    def tzname(self, dt):
        return "EDT" if dt is not None and self._is_dst(dt) else "EST"

    def fromutc(self, dt):
        naive = dt.replace(tzinfo=None)
        offset = self.utcoffset(naive)
        return (naive + offset).replace(tzinfo=self)


def test_the_scan_runs_five_minutes_after_each_h4_close():
    assert S.scan_times_utc() == (
        time(0, 5), time(4, 5), time(8, 5),
        time(12, 5), time(16, 5), time(20, 5),
    )


def test_the_h4_boundaries_are_the_six_the_spec_names():
    assert S.H4_CLOSE_HOURS_UTC == (0, 4, 8, 12, 16, 20)
    assert S.SCAN_DELAY_MINUTES == 5


def test_the_rangoon_schedule_is_the_one_the_plan_states():
    """06:35, 10:35, 14:35, 18:35, 22:35, 02:35 — the plan's own numbers."""
    times = S.local_schedule(RANGOON, day=date(2026, 12, 3))
    assert [t.strftime("%H:%M") for t in times] == [
        "06:35", "10:35", "14:35", "18:35", "22:35", "02:35"]


def test_a_local_trigger_would_fire_at_the_wrong_utc_instant():
    """The defect, stated as a test.

    A trigger registered at local 04:05 on a Rangoon machine fires at 21:35 UTC
    the previous day, which is not five minutes after any H4 close.
    """
    local_0405 = datetime(2026, 12, 3, 4, 5, tzinfo=RANGOON)
    as_utc = local_0405.astimezone(UTC)
    assert as_utc.strftime("%H:%M") == "21:35"
    assert as_utc.date() == date(2026, 12, 2)
    assert as_utc.time() not in S.scan_times_utc()


def test_the_conversion_round_trips_to_the_intended_utc_instant():
    """The local date can differ from the UTC date: 20:05 UTC is 02:35 next day."""
    for instant in S.utc_instants(date(2026, 12, 3)):
        local = S.to_local_wall_clock(instant, RANGOON)
        local_date = instant.astimezone(RANGOON).date()
        rebuilt = datetime.combine(local_date, local, tzinfo=RANGOON)
        assert rebuilt.astimezone(UTC) == instant


def test_a_late_utc_instant_lands_on_the_next_local_day():
    """20:05 UTC is 02:35 the following day in Rangoon, not 02:35 the same day."""
    instant = datetime(2026, 12, 3, 20, 5, tzinfo=UTC)
    local = instant.astimezone(RANGOON)
    assert local.strftime("%H:%M") == "02:35"
    assert local.date() == date(2026, 12, 4)


def test_a_naive_instant_is_refused():
    with pytest.raises(S.ScheduleError, match="timezone-aware"):
        S.to_local_wall_clock(datetime(2026, 12, 3, 4, 5), RANGOON)


def test_a_dst_zone_converts_by_its_rules_not_a_fixed_offset():
    """A fixed offset would be an hour wrong for half the year."""
    zone = _DstZone()
    winter = S.local_schedule(zone, day=date(2026, 1, 15))
    summer = S.local_schedule(zone, day=date(2026, 7, 15))
    assert winter != summer
    # 00:05 UTC is 19:05 EST in January and 20:05 EDT in July.
    assert winter[0].strftime("%H:%M") == "19:05"
    assert summer[0].strftime("%H:%M") == "20:05"


def test_an_ambiguous_local_time_is_reported_not_guessed():
    """The autumn change makes 01:05 local occur twice on 2026-11-01.

    05:05 UTC is 01:05 EDT and 04:05 UTC is 01:05 EST, so a UTC schedule that
    lands in that hour has no single local answer.
    """
    with pytest.raises(S.ScheduleError, match="no unambiguous local time"):
        S.local_schedule(_DstZone(), day=date(2026, 11, 1))


def test_a_nonexistent_local_time_is_reported_not_guessed():
    """The spring change skips 02:05 local on 2026-03-08."""
    with pytest.raises(S.ScheduleError, match="no unambiguous local time"):
        S.local_schedule(_DstZone(), day=date(2026, 3, 8))


def test_the_description_pairs_each_utc_time_with_its_local_time():
    rows = S.describe(RANGOON, day=date(2026, 12, 3))
    assert rows[0] == ("00:05", "06:35")
    assert rows[-1] == ("20:05", "02:35")
    assert len(rows) == 6


def test_the_task_runs_the_refresh_before_the_scan():
    """A failed refresh must still reach the scanner's stale-feed path."""
    args = S.task_arguments("python.exe", root="C:\\repo",
                            spec="specs\\b1.json")
    assert args.index("refresh_bars.py") < args.index("b1_signal_scan.py")
    assert "&" in args, "the scan must run even when the refresh fails"
    assert "--spec" in args


def test_the_registration_script_exists_and_uses_the_conversion():
    """The card names a PowerShell script; it must not use a bare local -At."""
    script = ROOT / "scripts" / "register_b1_schedule.ps1"
    assert script.is_file()
    text = script.read_text(encoding="utf-8")
    assert "ConvertTimeFromUtc" in text
    assert "refresh_bars.py" in text
    assert "b1_signal_scan.py" in text
    assert "SupportsShouldProcess" in text, "registration must be previewable"
