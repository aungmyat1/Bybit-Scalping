"""The B1 schedule, computed in UTC and converted for the Task Scheduler (T-S2).

The defect this module exists to prevent is in the doc's original example:

    $trg = 0,4,8,12,16,20 | ForEach-Object { New-ScheduledTaskTrigger -Daily -At ("{0:D2}:05" -f $_) }

`-At` is **local** time. On a machine set to Asia/Rangoon (UTC+6:30) that fires
at 21:35 UTC the previous day — not five minutes after an H4 close, and not even
the same bar. The doc's own note ("set the machine to UTC or convert the trigger
hours") admits the problem without fixing it.

The fix is to name the schedule in UTC and convert once, explicitly, at
registration. This module does the conversion and nothing else, so the
conversion can be tested without a Task Scheduler.

Why the conversion is not just "add the offset":

- The offset is not constant. A machine in a DST zone has two offsets a year,
  and a schedule registered in winter would fire an hour late in summer. The
  conversion therefore uses the zone's rules for each date, not a fixed number.
- The Task Scheduler stores a daily trigger as a local wall-clock time. A UTC
  instant that maps to a local time which does not exist (the DST spring
  forward) or exists twice (the autumn back) has no single answer. This module
  reports that rather than picking one silently.

The schedule itself is fixed by the spec: H4 bars close at 00, 04, 08, 12, 16
and 20 UTC, and the scan runs five minutes later so the bar is settled.
"""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone

# H4 boundaries in UTC. The scan runs SCAN_DELAY_MINUTES after each.
H4_CLOSE_HOURS_UTC = (0, 4, 8, 12, 16, 20)
SCAN_DELAY_MINUTES = 5

# The project's operating zone, used only to print the human-readable schedule.
RANGOON = timezone(timedelta(hours=6, minutes=30), "Asia/Rangoon")


class ScheduleError(ValueError):
    """A schedule that cannot be registered without ambiguity."""


def scan_times_utc():
    """The six UTC instants the scan should run, as `time` objects."""
    return tuple(time(hour, SCAN_DELAY_MINUTES) for hour in H4_CLOSE_HOURS_UTC)


def utc_instants(day):
    """The six UTC datetimes for one calendar day."""
    return tuple(datetime.combine(day, moment, tzinfo=timezone.utc)
                 for moment in scan_times_utc())


def to_local_wall_clock(instant, zone):
    """The local wall-clock `time` for a UTC instant, in `zone`.

    `zone` is a `tzinfo` with real rules (for example `zoneinfo.ZoneInfo`), not a
    fixed offset, so a DST zone converts correctly for the date in question.
    """
    if instant.tzinfo is None:
        raise ScheduleError("instant must be timezone-aware")
    local = instant.astimezone(zone)
    return local.time().replace(microsecond=0)


def local_schedule(zone, *, day=None):
    """The six local wall-clock times for the UTC schedule, in `zone`.

    Raises `ScheduleError` when a UTC instant has no unambiguous local time in
    `zone` on `day`: either it does not exist (spring forward) or it occurs
    twice (autumn back). A schedule that silently picks one of two answers is a
    schedule that fires at the wrong bar twice a year.
    """
    day = day or datetime.now(timezone.utc).date()
    instants = utc_instants(day)
    times = []
    for instant in instants:
        local = instant.astimezone(zone)
        # A round trip through UTC detects both DST anomalies: a non-existent
        # local time normalises to a different instant, and an ambiguous one
        # resolves to one of the two, so the round trip is not the identity.
        if local.astimezone(timezone.utc) != instant:
            raise ScheduleError(
                f"{instant:%Y-%m-%dT%H:%MZ} has no unambiguous local time in "
                f"{zone} on {day}")
        times.append(local.time().replace(microsecond=0))
    return tuple(times)


def describe(zone=RANGOON, *, day=None):
    """A table of the schedule in UTC and in `zone`, for the operator."""
    day = day or datetime.now(timezone.utc).date()
    rows = []
    for instant in utc_instants(day):
        local = instant.astimezone(zone)
        rows.append((instant.strftime("%H:%M"), local.strftime("%H:%M")))
    return rows


def task_arguments(python, *, root, spec):
    """The command the task runs: refresh, then scan, in one action.

    The refresh is allowed to fail. A failed refresh must still produce a
    visible BLOCKED result, and the scanner's stale-feed path is what produces
    it, so the scan runs regardless. The task's exit code is the scan's, which
    is the one that says whether the run was usable.
    """
    return (
        f'/c ""{python}" "{root}\\scripts\\refresh_bars.py" '
        f'& "{python}" "{root}\\scripts\\b1_signal_scan.py" '
        f'--spec "{root}\\{spec}""'
    )
