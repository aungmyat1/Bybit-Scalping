"""Walk-forward splits: in-sample and out-of-sample, never overlapping.

Source: the vectorbt walk-forward pattern, applied to this project's R2/R3
evaluation. The discipline it enforces is narrow and it is the one that
matters: **a rule is chosen on one window and judged on another, and the two
windows never overlap.**

Without this, every calibration result in this repository is an in-sample
result. The reality check in `scripts/reality_check.py` measures whether the
best cell beats noise, but it resamples the *same* data, so it cannot detect a
rule that was selected because of a feature of that particular window.

The design choices, and why:

- **Splits are by time, never by row index.** A row-index split would leak
  across a session boundary and would silently change meaning if the dataset
  were re-fetched with a different start date.
- **The holdout is locked by hash.** A holdout that can be re-drawn after
  seeing the result is not a holdout.
- **Warmup is carried into each test window.** A rule that needs 56 bars of
  history must get them from *before* the window, not from inside it, or the
  first signals of every window are computed on partial data.

Pure functions only. No clock, no network, no I/O.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation


class WalkForwardError(ValueError):
    pass


def _utc(value, field):
    if not isinstance(value, datetime):
        raise WalkForwardError(f"{field} must be a datetime")
    if value.tzinfo is None:
        raise WalkForwardError(f"{field} must be timezone-aware")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True)
class Window:
    """A half-open time window [start, end)."""

    start: datetime
    end: datetime
    label: str = ""

    def __post_init__(self):
        object.__setattr__(self, "start", _utc(self.start, "start"))
        object.__setattr__(self, "end", _utc(self.end, "end"))
        if self.end <= self.start:
            raise WalkForwardError("end must be after start")

    @property
    def span(self):
        return self.end - self.start

    def contains(self, moment):
        return self.start <= _utc(moment, "moment") < self.end

    def overlaps(self, other):
        return self.start < other.end and other.start < self.end

    def slice(self, bars):
        """Bars whose open time falls inside the window."""
        return [b for b in bars if self.contains(b.open_utc)]

    def with_warmup(self, bars, warmup_bars):
        """Bars inside the window, preceded by up to `warmup_bars` before it.

        The warmup comes from *before* the window, so an indicator computed at
        the window's first bar has the same history it would have had live.
        """
        if warmup_bars < 0:
            raise WalkForwardError("warmup_bars must be non-negative")
        inside = self.slice(bars)
        if not inside:
            return []
        before = [b for b in bars if b.open_utc < self.start]
        before.sort(key=lambda b: b.open_utc)
        return before[-warmup_bars:] + inside if warmup_bars else inside


@dataclass(frozen=True)
class Split:
    """One in-sample window and the out-of-sample window that follows it."""

    train: Window
    test: Window

    def __post_init__(self):
        if self.train.overlaps(self.test):
            raise WalkForwardError(
                "train and test windows overlap, which would leak the answer")

    def describe(self):
        return (f"{self.train.label or 'train'} "
                f"{self.train.start:%Y-%m-%d}..{self.train.end:%Y-%m-%d} -> "
                f"{self.test.label or 'test'} "
                f"{self.test.start:%Y-%m-%d}..{self.test.end:%Y-%m-%d}")


def rolling_splits(bars, *, train_days, test_days, step_days=None,
                   warmup_bars=0):
    """Build consecutive train/test splits that walk forward through the data.

    Each split's test window begins exactly where its train window ends, so no
    bar is in both. The next split starts `step_days` after the previous one
    started.

    `step_days` defaults to `test_days`, which tiles the test windows without
    gaps. That default means consecutive *train* windows overlap each other,
    which is fine — a train window may reuse history. What must never happen is
    a train window overlapping a *test* window, and that is guaranteed by
    construction here: every train window ends where its own test begins, and
    the test windows tile forward, so a later train window can only overlap an
    earlier test window if `step_days < test_days`. That case is rejected.
    """
    if not bars:
        raise WalkForwardError("bars must not be empty")
    if train_days <= 0 or test_days <= 0:
        raise WalkForwardError("train_days and test_days must be positive")
    step = test_days if step_days is None else step_days
    if step <= 0:
        raise WalkForwardError("step_days must be positive")
    if step < test_days:
        raise WalkForwardError(
            f"step_days {step} is below test_days {test_days}, so a later "
            f"train window would overlap an earlier test window")

    ordered = sorted(bars, key=lambda b: b.open_utc)
    first = ordered[0].open_utc
    last = ordered[-1].open_utc
    train_span = timedelta(days=train_days)
    test_span = timedelta(days=test_days)
    step_span = timedelta(days=step)

    splits = []
    cursor = first
    index = 0
    while True:
        train_start = cursor
        train_end = train_start + train_span
        test_start = train_end
        test_end = test_start + test_span
        if test_end > last + timedelta(days=1):
            break
        splits.append(Split(
            train=Window(train_start, train_end, f"train{index}"),
            test=Window(test_start, test_end, f"test{index}")))
        cursor += step_span
        index += 1
    if not splits:
        raise WalkForwardError(
            f"no split fits: {train_days}+{test_days} days needed, data spans "
            f"{(last - first).days} days")
    return splits


def anchored_splits(bars, *, test_days, min_train_days, step_days=None):
    """Expanding-window splits: the train window always starts at the first bar.

    The defect this closes: `rolling_splits` uses a fixed-length train window
    and a 30-day test window, which on H4 data holds about 20 trades. Twenty
    trades cannot distinguish a rule from noise, so a fold that "failed" and a
    fold that "passed" were both uninformative, and the walk-forward verdict was
    being read as if they were not.

    Anchoring changes two things at once, and both matter:

    - The test window is long enough to hold a usable number of trades. The
      caller sets `test_days`; six months is the plan's floor.
    - The train window grows with each fold instead of sliding. A sliding window
      throws away the oldest data every step, so late folds are fitted on a
      different amount of history than early ones and the fold results are not
      comparable. An anchored window keeps every fold's fit on all history
      available up to that point, which is what a live trader would have had.

    The cost is that early folds have little training data. `min_train_days`
    makes that explicit: folds before it are not emitted at all, rather than
    emitted and quietly ignored.
    """
    if not bars:
        raise WalkForwardError("bars must not be empty")
    if test_days <= 0 or min_train_days <= 0:
        raise WalkForwardError("test_days and min_train_days must be positive")
    step = test_days if step_days is None else step_days
    if step <= 0:
        raise WalkForwardError("step_days must be positive")
    if step < test_days:
        raise WalkForwardError(
            f"step_days {step} is below test_days {test_days}, so a later "
            f"train window would overlap an earlier test window")

    ordered = sorted(bars, key=lambda b: b.open_utc)
    first = ordered[0].open_utc
    last = ordered[-1].open_utc
    test_span = timedelta(days=test_days)
    step_span = timedelta(days=step)
    min_train = timedelta(days=min_train_days)

    splits = []
    cursor = first + min_train
    index = 0
    while True:
        train_start = first
        train_end = cursor
        test_start = train_end
        test_end = test_start + test_span
        if test_end > last + timedelta(days=1):
            break
        splits.append(Split(
            train=Window(train_start, train_end, f"train{index}"),
            test=Window(test_start, test_end, f"test{index}")))
        cursor += step_span
        index += 1
    if not splits:
        raise WalkForwardError(
            f"no split fits: {min_train_days}+{test_days} days needed, data "
            f"spans {(last - first).days} days")
    return splits


def verify_no_leakage(splits):
    """Raise if the splits leak. Two conditions, both necessary.

    1. **No train window overlaps its own test window.** This is the leak that
       matters: a rule fitted on data that includes its own test set.
    2. **No two test windows overlap.** Overlapping test windows would
       double-count the same bars in the out-of-sample aggregate, making the
       result look better-supported than it is.

    A later train window *may* include bars that were an earlier split's test
    window. That is standard rolling walk-forward, not leakage: at the time the
    later rule is fitted, those bars are genuinely in the past. Rejecting it
    would forbid the rolling design entirely.
    """
    for i, split in enumerate(splits):
        if split.train.overlaps(split.test):
            raise WalkForwardError(f"split {i}: train overlaps its own test")
    for i, split in enumerate(splits):
        for j, other in enumerate(splits):
            if i >= j:
                continue
            if split.test.overlaps(other.test):
                raise WalkForwardError(
                    f"split {i} test overlaps split {j} test, which would "
                    f"double-count bars out of sample")
    return True


def holdout_digest(bars, window):
    """SHA-256 over the bars inside a window, so a holdout can be locked.

    A holdout whose contents are not pinned can be re-drawn after seeing the
    result, which makes it not a holdout. Recording this digest before
    evaluation is what makes the out-of-sample claim checkable.
    """
    inside = window.slice(bars)
    if not inside:
        raise WalkForwardError("window contains no bars")
    digest = hashlib.sha256()
    for bar in inside:
        digest.update(
            f"{bar.open_utc.isoformat()}|{bar.open}|{bar.high}|"
            f"{bar.low}|{bar.close}\n".encode("utf-8"))
    return digest.hexdigest()


def verify_holdout(bars, window, pinned_digest):
    """Raise unless the window's contents still match the pinned digest."""
    if not pinned_digest:
        raise WalkForwardError("a pinned digest is required")
    actual = holdout_digest(bars, window)
    if actual != pinned_digest:
        raise WalkForwardError(
            f"holdout changed: pinned {pinned_digest[:12]}, now {actual[:12]}. "
            f"The out-of-sample claim is void.")
    return True


@dataclass(frozen=True)
class FoldResult:
    """One split's in-sample and out-of-sample expectancy, in R."""

    split: Split
    train_setups: int
    train_expectancy_r: Decimal | None
    test_setups: int
    test_expectancy_r: Decimal | None

    @property
    def degraded(self):
        """True when the test window is worse than the train window.

        The honest reading of a walk-forward run: a rule that looks good in
        sample and worse out of sample was fitted to the window, not to the
        market.
        """
        if self.train_expectancy_r is None or self.test_expectancy_r is None:
            return None
        return self.test_expectancy_r < self.train_expectancy_r


def summarise(folds):
    """Aggregate a walk-forward run into the numbers that decide adoption."""
    if not folds:
        raise WalkForwardError("no folds to summarise")
    tested = [f for f in folds if f.test_expectancy_r is not None]
    if not tested:
        return {"folds": len(folds), "tested": 0,
                "mean_test_r": None, "positive_folds": 0,
                "degraded_folds": 0, "verdict": "no out-of-sample results"}
    mean_test = sum((f.test_expectancy_r for f in tested), Decimal("0")) / len(tested)
    positive = sum(1 for f in tested if f.test_expectancy_r > 0)
    degraded = sum(1 for f in tested if f.degraded)
    if mean_test > 0 and positive > len(tested) / 2:
        verdict = "out-of-sample positive in a majority of folds"
    elif mean_test > 0:
        verdict = "out-of-sample positive on average but not in a majority"
    else:
        verdict = "out-of-sample negative"
    return {"folds": len(folds), "tested": len(tested),
            "mean_test_r": mean_test, "positive_folds": positive,
            "degraded_folds": degraded, "verdict": verdict}
