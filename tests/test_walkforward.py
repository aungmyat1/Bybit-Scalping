from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.strategy.opening_range_fade import Bar
from bybit_ai_exec.walkforward import (
    FoldResult,
    Split,
    WalkForwardError,
    Window,
    anchored_splits,
    holdout_digest,
    rolling_splits,
    summarise,
    verify_holdout,
    verify_no_leakage,
)

UTC = timezone.utc
START = datetime(2026, 1, 1, tzinfo=UTC)


def bar(day, hour=0):
    when = START + timedelta(days=day, hours=hour)
    return Bar(when, Decimal("100"), Decimal("101"), Decimal("99"),
               Decimal("100.5"))


def bars_over(days):
    return [bar(d, h) for d in range(days) for h in (0, 6, 12, 18)]


# -- Window ---------------------------------------------------------------


def test_a_window_is_half_open():
    window = Window(START, START + timedelta(days=1))
    assert window.contains(START)
    assert not window.contains(START + timedelta(days=1))


def test_a_window_rejects_an_inverted_range():
    with pytest.raises(WalkForwardError, match="end must be after start"):
        Window(START + timedelta(days=1), START)


def test_a_window_rejects_a_naive_datetime():
    with pytest.raises(WalkForwardError, match="timezone-aware"):
        Window(datetime(2026, 1, 1), START)


def test_slice_returns_only_bars_inside():
    bars = bars_over(3)
    window = Window(START, START + timedelta(days=1))
    assert len(window.slice(bars)) == 4


def test_warmup_comes_from_before_the_window():
    # The warmup must be history, not the window's own first bars.
    bars = bars_over(5)
    window = Window(START + timedelta(days=2), START + timedelta(days=3))
    sliced = window.with_warmup(bars, 4)
    assert len(sliced) == 8
    assert sliced[0].open_utc < window.start
    assert sliced[-1].open_utc >= window.start


def test_warmup_of_zero_returns_only_the_window():
    bars = bars_over(5)
    window = Window(START + timedelta(days=2), START + timedelta(days=3))
    assert len(window.with_warmup(bars, 0)) == 4


def test_warmup_rejects_a_negative_count():
    window = Window(START, START + timedelta(days=1))
    with pytest.raises(WalkForwardError, match="warmup_bars"):
        window.with_warmup(bars_over(2), -1)


# -- Split ----------------------------------------------------------------


def test_a_split_rejects_overlapping_windows():
    train = Window(START, START + timedelta(days=2))
    test = Window(START + timedelta(days=1), START + timedelta(days=3))
    with pytest.raises(WalkForwardError, match="overlap"):
        Split(train, test)


def test_a_split_accepts_adjacent_windows():
    train = Window(START, START + timedelta(days=2))
    test = Window(START + timedelta(days=2), START + timedelta(days=4))
    assert Split(train, test).describe()


# -- rolling_splits -------------------------------------------------------


def test_rolling_splits_tile_without_gaps_or_overlap():
    bars = bars_over(30)
    splits = rolling_splits(bars, train_days=10, test_days=5)
    assert len(splits) >= 2
    for split in splits:
        assert split.train.end == split.test.start


def test_rolling_splits_never_leak():
    bars = bars_over(60)
    splits = rolling_splits(bars, train_days=20, test_days=10)
    assert verify_no_leakage(splits)


def test_a_step_below_the_test_span_is_rejected():
    # A step shorter than the test window would make a later train window
    # overlap an earlier test window, which is leakage.
    with pytest.raises(WalkForwardError, match="below test_days"):
        rolling_splits(bars_over(60), train_days=20, test_days=10, step_days=5)


def test_rolling_splits_reject_a_negative_train():
    with pytest.raises(WalkForwardError, match="must be positive"):
        rolling_splits(bars_over(10), train_days=-1, test_days=5)


def test_rolling_splits_reject_empty_bars():
    with pytest.raises(WalkForwardError, match="must not be empty"):
        rolling_splits([], train_days=10, test_days=5)


def test_rolling_splits_raise_when_nothing_fits():
    with pytest.raises(WalkForwardError, match="no split fits"):
        rolling_splits(bars_over(5), train_days=30, test_days=10)


def test_a_larger_step_produces_fewer_windows():
    bars = bars_over(120)
    tiled = rolling_splits(bars, train_days=20, test_days=10)
    stepped = rolling_splits(bars, train_days=20, test_days=10, step_days=20)
    assert len(stepped) < len(tiled)
    assert verify_no_leakage(stepped)


# -- leakage --------------------------------------------------------------


def test_verify_no_leakage_catches_overlapping_test_windows():
    # Two test windows covering the same bars would double-count out of sample.
    s0 = Split(Window(START, START + timedelta(days=2), "t0"),
               Window(START + timedelta(days=2), START + timedelta(days=4), "e0"))
    s1 = Split(Window(START + timedelta(days=1), START + timedelta(days=3), "t1"),
               Window(START + timedelta(days=3), START + timedelta(days=5), "e1"))
    with pytest.raises(WalkForwardError, match="double-count"):
        verify_no_leakage([s0, s1])


def test_a_later_train_may_reuse_an_earlier_test_window():
    # Standard rolling walk-forward: at the time the later rule is fitted,
    # those bars are genuinely in the past. This is not leakage.
    s0 = Split(Window(START, START + timedelta(days=2), "t0"),
               Window(START + timedelta(days=2), START + timedelta(days=4), "e0"))
    s1 = Split(Window(START + timedelta(days=2), START + timedelta(days=4), "t1"),
               Window(START + timedelta(days=4), START + timedelta(days=6), "e1"))
    assert verify_no_leakage([s0, s1])


# -- holdout --------------------------------------------------------------


def test_holdout_digest_is_stable():
    bars = bars_over(10)
    window = Window(START, START + timedelta(days=5))
    assert holdout_digest(bars, window) == holdout_digest(bars, window)


def test_holdout_digest_changes_when_the_data_changes():
    bars = bars_over(10)
    window = Window(START, START + timedelta(days=5))
    before = holdout_digest(bars, window)
    bars[0] = Bar(bars[0].open_utc, Decimal("100"), Decimal("102"),
                  Decimal("99"), Decimal("101"))
    assert holdout_digest(bars, window) != before


def test_verify_holdout_accepts_a_matching_digest():
    bars = bars_over(10)
    window = Window(START, START + timedelta(days=5))
    assert verify_holdout(bars, window, holdout_digest(bars, window))


def test_verify_holdout_rejects_a_changed_window():
    bars = bars_over(10)
    window = Window(START, START + timedelta(days=5))
    pinned = holdout_digest(bars, window)
    bars[0] = Bar(bars[0].open_utc, Decimal("100"), Decimal("102"),
                  Decimal("99"), Decimal("101"))
    with pytest.raises(WalkForwardError, match="holdout changed"):
        verify_holdout(bars, window, pinned)


def test_verify_holdout_rejects_an_empty_pin():
    bars = bars_over(10)
    window = Window(START, START + timedelta(days=5))
    with pytest.raises(WalkForwardError, match="pinned digest is required"):
        verify_holdout(bars, window, "")


def test_holdout_digest_rejects_an_empty_window():
    bars = bars_over(2)
    window = Window(START + timedelta(days=30), START + timedelta(days=31))
    with pytest.raises(WalkForwardError, match="no bars"):
        holdout_digest(bars, window)


# -- summarise ------------------------------------------------------------


def fold(train_r, test_r):
    split = Split(Window(START, START + timedelta(days=2)),
                  Window(START + timedelta(days=2), START + timedelta(days=4)))
    return FoldResult(split, 10, Decimal(str(train_r)), 5, Decimal(str(test_r)))


def test_a_degraded_fold_is_flagged():
    assert fold("0.5", "0.1").degraded


def test_an_improved_fold_is_not_degraded():
    assert not fold("0.1", "0.5").degraded


def test_summarise_reports_a_negative_out_of_sample():
    result = summarise([fold("0.5", "-0.2"), fold("0.4", "-0.1")])
    assert result["verdict"] == "out-of-sample negative"
    assert result["positive_folds"] == 0


def test_summarise_reports_a_majority_positive():
    result = summarise([fold("0.5", "0.2"), fold("0.4", "0.1"),
                        fold("0.3", "-0.1")])
    assert "majority" in result["verdict"]
    assert result["positive_folds"] == 2


def test_summarise_handles_no_out_of_sample_results():
    split = Split(Window(START, START + timedelta(days=2)),
                  Window(START + timedelta(days=2), START + timedelta(days=4)))
    result = summarise([FoldResult(split, 10, Decimal("0.5"), 0, None)])
    assert result["verdict"] == "no out-of-sample results"


def test_summarise_rejects_an_empty_run():
    with pytest.raises(WalkForwardError, match="no folds"):
        summarise([])


# -- Anchored splits ------------------------------------------------------


def test_anchored_splits_all_start_at_the_first_bar():
    """The train window expands; it does not slide.

    A sliding window discards the oldest data every step, so late folds are
    fitted on a different amount of history than early ones and their results
    are not comparable. Anchoring is what makes the folds comparable.
    """
    splits = anchored_splits(bars_over(900), test_days=180,
                             min_train_days=180)
    assert splits
    first = splits[0].train.start
    assert all(s.train.start == first for s in splits)
    assert [s.train.end for s in splits] == sorted(s.train.end for s in splits)


def test_anchored_splits_never_leak_train_into_test():
    splits = anchored_splits(bars_over(900), test_days=180,
                             min_train_days=180)
    verify_no_leakage(splits)
    for split in splits:
        assert split.train.end == split.test.start


def test_anchored_splits_respect_the_minimum_train_window():
    splits = anchored_splits(bars_over(900), test_days=180,
                             min_train_days=365)
    assert splits
    for split in splits:
        assert (split.train.end - split.train.start).days >= 365


def test_anchored_splits_reject_a_step_shorter_than_the_test_window():
    with pytest.raises(WalkForwardError, match="overlap an earlier test"):
        anchored_splits(bars_over(900), test_days=180, min_train_days=180,
                        step_days=90)


def test_anchored_splits_reject_data_too_short_for_one_fold():
    with pytest.raises(WalkForwardError, match="no split fits"):
        anchored_splits(bars_over(100), test_days=180, min_train_days=180)
