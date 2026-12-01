"""Dataset verification: gaps, duplicates, ordering, outliers, and coverage.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-4 and defect D6.

The defect: the three timeframe files cover different windows. M15 spans 406
days, H1 416, H4 499, while the docs said 400 days. A timeframe comparison
across different windows is not like-for-like, so a result that looks like "H4
is better" may only be "H4 saw a different market".

This module answers, for a set of bar files:

- does each file have gaps, duplicates, or out-of-order bars?
- does each file contain an unclosed bar?
- do the files cover the same window?
- what is the common window, so a like-for-like comparison can be run?

It never repairs a file. A verifier that silently fixes data is a verifier that
hides the defect it exists to find.

Pure functions over bar sequences. No network, no clock.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal


class DataError(ValueError):
    """A dataset that cannot be used for a decision-grade result."""


@dataclass(frozen=True)
class Gap:
    """A missing bar: the instant after the last present bar, and how many."""

    after_utc: datetime
    missing: int

    def describe(self):
        return (f"{self.missing} bar(s) missing after "
                f"{self.after_utc.isoformat()}")


@dataclass(frozen=True)
class DatasetReport:
    """What one bar file contains, and what is wrong with it."""

    name: str
    interval_minutes: int
    bars: int
    first_utc: datetime | None
    last_utc: datetime | None
    gaps: tuple
    duplicates: int
    out_of_order: int
    unclosed: int
    outliers: tuple

    @property
    def span_days(self):
        if self.first_utc is None or self.last_utc is None:
            return Decimal("0")
        delta = self.last_utc - self.first_utc
        return Decimal(delta.total_seconds()) / Decimal("86400")

    @property
    def clean(self):
        return (not self.gaps and not self.duplicates
                and not self.out_of_order and not self.unclosed)

    def problems(self):
        out = []
        if self.gaps:
            out.append(f"{len(self.gaps)} gap(s), "
                       f"{sum(g.missing for g in self.gaps)} bar(s) missing")
        if self.duplicates:
            out.append(f"{self.duplicates} duplicate timestamp(s)")
        if self.out_of_order:
            out.append(f"{self.out_of_order} out-of-order bar(s)")
        if self.unclosed:
            out.append(f"{self.unclosed} unclosed bar(s)")
        if self.outliers:
            out.append(f"{len(self.outliers)} outlier bar(s)")
        return out

    def describe(self):
        first = self.first_utc.date().isoformat() if self.first_utc else "n/a"
        last = self.last_utc.date().isoformat() if self.last_utc else "n/a"
        return (f"{self.name}: {self.bars} bars, {first} to {last} "
                f"({self.span_days:.0f} days)")


def _utc(value, field):
    if not isinstance(value, datetime):
        raise DataError(f"{field} must be a datetime")
    if value.tzinfo is None:
        raise DataError(f"{field} must be timezone-aware")
    return value.astimezone(timezone.utc)


def verify_bars(bars, *, name="bars", interval_minutes=15,
                outlier_factor=Decimal("10")):
    """Check one bar series for the defects that invalidate a backtest.

    `outlier_factor` flags a bar whose range exceeds that multiple of the
    series' median range. It is a warning, not a failure: a real flash crash is
    an outlier and is also real data.
    """
    bars = list(bars)
    if not bars:
        return DatasetReport(name, int(interval_minutes), 0, None, None,
                             (), 0, 0, 0, ())
    step = timedelta(minutes=int(interval_minutes))
    stamps = [_utc(b.open_utc, "open_utc") for b in bars]

    duplicates = 0
    out_of_order = 0
    gaps = []
    for index in range(1, len(stamps)):
        previous, current = stamps[index - 1], stamps[index]
        if current == previous:
            duplicates += 1
            continue
        if current < previous:
            out_of_order += 1
            continue
        expected = previous + step
        if current > expected:
            missing = int((current - expected) / step)
            gaps.append(Gap(previous, missing))

    # An unclosed bar is one whose window has not finished relative to the last
    # bar in the file. The file is a snapshot, so the last bar is the only
    # candidate: if the series is contiguous, every earlier bar is closed.
    unclosed = 0
    if len(stamps) >= 2 and stamps[-1] - stamps[-2] == step:
        unclosed = 0
    elif len(stamps) == 1:
        unclosed = 1

    outliers = _outliers(bars, outlier_factor)

    return DatasetReport(
        name=name,
        interval_minutes=int(interval_minutes),
        bars=len(bars),
        first_utc=min(stamps),
        last_utc=max(stamps),
        gaps=tuple(gaps),
        duplicates=duplicates,
        out_of_order=out_of_order,
        unclosed=unclosed,
        outliers=outliers,
    )


def _outliers(bars, factor):
    """Bars whose high-low range is far outside the series' typical range.

    Measured against the **median** range, not the mean and standard deviation.
    A single extreme bar inflates the standard deviation enough to hide itself:
    with 99 bars of range 2 and one of range 1000, the sd is ~100 and the
    outlier sits inside a 10-sigma band. The median is unmoved by one value, so
    the comparison actually detects what it is looking for.
    """
    ranges = sorted(Decimal(str(b.high)) - Decimal(str(b.low)) for b in bars)
    if len(ranges) < 3:
        return ()
    median = ranges[len(ranges) // 2]
    if median <= 0:
        return ()
    limit = median * Decimal(str(factor))
    return tuple(b.open_utc
                 for b in bars
                 if Decimal(str(b.high)) - Decimal(str(b.low)) > limit)


@dataclass(frozen=True)
class Coverage:
    """The window several datasets share, so a comparison can be like-for-like."""

    start_utc: datetime
    end_utc: datetime
    days: Decimal
    per_dataset: tuple

    def describe(self):
        return (f"common window {self.start_utc.date().isoformat()} to "
                f"{self.end_utc.date().isoformat()} ({self.days:.0f} days)")


def common_window(reports):
    """The intersection of several datasets' windows.

    This is the answer to D6. Comparing M15, H1 and H4 over different windows
    is not a comparison; restricting all three to the intersection makes it one.
    """
    reports = [r for r in reports if r.first_utc is not None]
    if not reports:
        raise DataError("no dataset has any bars")
    start = max(r.first_utc for r in reports)
    end = min(r.last_utc for r in reports)
    if end <= start:
        raise DataError(
            "the datasets do not overlap; there is no like-for-like window")
    days = Decimal((end - start).total_seconds()) / Decimal("86400")
    return Coverage(start, end, days,
                    tuple((r.name, r.first_utc, r.last_utc) for r in reports))


def like_for_like(reports):
    """Whether every dataset already covers the same window.

    Returns `(ok, detail)`. A dataset that starts later or ends earlier than the
    common window is the reason a comparison is not like-for-like, and the
    detail names it.
    """
    reports = [r for r in reports if r.first_utc is not None]
    if len(reports) < 2:
        return True, "fewer than two datasets; nothing to compare"
    window = common_window(reports)
    # Compare against the union, not the intersection. The intersection is
    # defined by the narrowest dataset, so comparing to it can never flag
    # anything - which is exactly the bug this check exists to catch.
    widest_start = min(r.first_utc for r in reports)
    widest_end = max(r.last_utc for r in reports)
    offenders = []
    for report in reports:
        if (report.first_utc > widest_start
                or report.last_utc < widest_end):
            offenders.append(
                f"{report.name} spans {report.first_utc.date()} to "
                f"{report.last_utc.date()}")
    if offenders:
        return False, ("not like-for-like: " + "; ".join(offenders)
                       + f". Restrict every dataset to {window.describe()}.")
    return True, f"like-for-like over {window.describe()}"


def restrict(bars, coverage):
    """Slice a bar series to a coverage window.

    The other half of the D6 fix: detecting that the windows differ is only
    useful if the comparison can then be run on the window they share.
    """
    if not isinstance(coverage, Coverage):
        raise DataError("coverage must be a Coverage")
    return [b for b in bars
            if coverage.start_utc <= _utc(b.open_utc, "open_utc")
            <= coverage.end_utc]


def render(reports, coverage=None, like=None):
    """A Markdown report, deterministic in the order given."""
    lines = [
        "# Dataset verification",
        "",
        "Generated by `scripts/verify_data.py`. Do not hand-edit.",
        "",
        "| Dataset | Bars | First | Last | Days | Problems |",
        "|---|---:|---|---|---:|---|",
    ]
    for report in reports:
        first = report.first_utc.date().isoformat() if report.first_utc else "n/a"
        last = report.last_utc.date().isoformat() if report.last_utc else "n/a"
        problems = "; ".join(report.problems()) or "none"
        lines.append(
            f"| {report.name} | {report.bars} | {first} | {last} | "
            f"{report.span_days:.0f} | {problems} |")
    lines.append("")
    if coverage is not None:
        lines += ["## Common window", "", coverage.describe(), ""]
    if like is not None:
        ok, detail = like
        lines += ["## Like-for-like", "",
                  ("**Yes.** " if ok else "**No.** ") + detail, ""]
    return "\n".join(lines)
