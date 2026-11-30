"""Decision-quality report tests."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.alert import AlertLog
from bybit_ai_exec.journal import Journal
from bybit_ai_exec.report import (
    MIN_MEANINGFUL_TRADES,
    build_report,
    deflated_sharpe_ratio,
    expectancy_interval,
    expected_max_sharpe,
    read_journal,
    system_quality_number,
    trade_stats,
    wilson_interval,
    write_report,
)
from bybit_ai_exec.scan import Decision, DecisionRecord, ReasonCode, ScanStore
from bybit_ai_exec.session import Session, SessionStore, WatchItem, window_utc

UTC = timezone.utc
NOW = datetime(2026, 11, 30, 13, 30, tzinfo=UTC)


def test_trade_stats_on_empty_input():
    stats = trade_stats([])
    assert stats.count == 0
    assert stats.expectancy_r is None
    assert stats.profit_factor is None
    assert stats.provisional is True


def test_trade_stats_basic_ratios():
    stats = trade_stats([Decimal("2"), Decimal("-1"), Decimal("2"), Decimal("-1")])
    assert stats.count == 4
    assert stats.wins == 2
    assert stats.losses == 2
    assert stats.win_rate == Decimal("0.5")
    assert stats.expectancy_r == Decimal("0.5")
    assert stats.profit_factor == Decimal("2")
    assert stats.total_r == Decimal("2")


def test_profit_factor_is_none_without_losses():
    # Reporting infinity would misstate the sample.
    stats = trade_stats([Decimal("1"), Decimal("2")])
    assert stats.profit_factor is None


def test_max_drawdown_is_peak_to_trough_on_cumulative_r():
    # Cumulative: 2, 1, 3, 1 -> peak 3, trough 1 -> drawdown 2.
    stats = trade_stats([Decimal("2"), Decimal("-1"), Decimal("2"), Decimal("-2")])
    assert stats.max_drawdown_r == Decimal("2")


def test_largest_win_and_loss():
    stats = trade_stats([Decimal("3"), Decimal("-2"), Decimal("1")])
    assert stats.largest_win_r == Decimal("3")
    assert stats.largest_loss_r == Decimal("-2")


def test_stats_are_provisional_below_the_threshold():
    stats = trade_stats([Decimal("1")] * (MIN_MEANINGFUL_TRADES - 1))
    assert stats.provisional is True
    stats = trade_stats([Decimal("1")] * MIN_MEANINGFUL_TRADES)
    assert stats.provisional is False


def test_stdev_needs_two_values():
    assert trade_stats([Decimal("1")]).stdev_r is None
    assert trade_stats([Decimal("1"), Decimal("3")]).stdev_r is not None


def test_read_journal_on_missing_file(tmp_path):
    data = read_journal(tmp_path / "absent.db")
    assert data["trades"] == []
    assert data["decisions"] == []


def _seed(tmp_path):
    path = tmp_path / "t.db"
    journal = Journal(path)
    for pnl, risk in ((200, 100), (-100, 100), (150, 100)):
        trade_id = journal.open_trade(
            symbol="BTCUSDT", category="linear", side="Buy", qty="0.01",
            entry="100", stop="99", target="102", risk_usd=risk,
        )
        journal.close_trade(trade_id, exit="101", pnl_usd=pnl)

    sessions = SessionStore(path)
    start, end = window_utc(NOW, 13, 17)
    item = WatchItem("BTCUSDT", "linear", "ORF", start, end, "M5")
    for i in range(2):
        sid = f"sess-{i}"
        s = Session(sid, NOW + timedelta(days=i), "bybit", "ai-sub",
                    watch_items=(item,))
        sessions.open_session(s)
        sessions.close_session(sid, NOW + timedelta(days=i, hours=1))

    scan = ScanStore(path)
    scan.record_cycle([
        DecisionRecord("sess-0", "BTCUSDT", "linear", "ORF", NOW,
                       Decision.TICKET, ReasonCode.SETUP_FOUND, "scan-v1",
                       spec_sha256="a" * 64),
        DecisionRecord("sess-0", "ETHUSDT", "linear", "ORF", NOW,
                       Decision.NO_SETUP, ReasonCode.NO_SETUP, "scan-v1"),
        DecisionRecord("sess-0", "XRPUSDT", "linear", "ORF", NOW,
                       Decision.BLOCKED, ReasonCode.SPREAD_TOO_WIDE, "scan-v1"),
    ])
    AlertLog(path)
    return path


def test_report_contains_every_section(tmp_path):
    path = _seed(tmp_path)
    text = build_report(path, generated_utc=NOW)
    for heading in ("Operational record", "Decision record",
                    "Process conformance", "Closed-trade statistics",
                    "What this report cannot tell you", "Reproducibility"):
        assert heading in text


def test_wilson_interval_does_not_collapse_at_full_win_rate():
    # Wald would give zero width here; Wilson must not.
    lo, hi = wilson_interval(20, 20)
    assert lo is not None and hi is not None
    assert lo < Decimal("1")
    assert hi == Decimal("1")


def test_wilson_interval_brackets_the_point_estimate():
    lo, hi = wilson_interval(6, 10)
    assert lo < Decimal("0.6") < hi


def test_wilson_interval_on_empty_sample():
    assert wilson_interval(0, 0) == (None, None)


def test_expectancy_interval_needs_two_values():
    assert expectancy_interval([Decimal("1")]) == (None, None)


def test_expectancy_interval_brackets_the_mean():
    lo, hi = expectancy_interval([Decimal("1"), Decimal("2"), Decimal("3")])
    assert lo < Decimal("2") < hi


def test_sqn_penalises_small_samples():
    small = system_quality_number(Decimal("0.5"), Decimal("1"), 10)
    large = system_quality_number(Decimal("0.5"), Decimal("1"), 100)
    assert small < large


def test_sqn_is_none_without_dispersion():
    assert system_quality_number(Decimal("0.5"), Decimal("0"), 10) is None


def test_process_conformance_separates_rules_from_outcome(tmp_path):
    path = tmp_path / "t.db"
    journal = Journal(path)
    # Followed the rules and won.
    good = journal.open_trade(symbol="BTCUSDT", category="linear", side="Buy",
                              qty="0.01", entry="100", stop="99", target="102",
                              risk_usd=100)
    journal.close_trade(good, exit="102", pnl_usd=200)
    # Broke the rules and still won: the dangerous cell.
    lucky = journal.open_trade(symbol="BTCUSDT", category="linear", side="Buy",
                               qty="0.01", entry="100", stop="99", target="102",
                               risk_usd=100)
    journal.close_trade(lucky, exit="102", pnl_usd=200, mistake_tag="moved_stop")
    text = build_report(path, generated_utc=NOW)
    assert "Process conformance" in text
    assert "1 trade(s) won while breaking the rules" in text


def test_report_reports_coverage(tmp_path):
    path = _seed(tmp_path)
    text = build_report(path, generated_utc=NOW)
    assert "Coverage" in text
    # 3 decisions over 2 watched items is over 100%: the report must still
    # print a number rather than crash on the ratio.
    assert "n/a" not in text.split("Coverage")[1].split("\n")[0]


def test_report_includes_confidence_intervals(tmp_path):
    path = _seed(tmp_path)
    text = build_report(path, generated_utc=NOW)
    assert "Wilson" in text
    assert "Expectancy 95% CI" in text


def test_report_includes_holding_period(tmp_path):
    path = _seed(tmp_path)
    text = build_report(path, generated_utc=NOW)
    assert "Average hold" in text


def test_report_includes_r_distribution(tmp_path):
    path = _seed(tmp_path)
    text = build_report(path, generated_utc=NOW)
    assert "R distribution" in text
    assert ">= 3R" in text


def test_report_states_dsr_is_omitted_and_why(tmp_path):
    path = _seed(tmp_path)
    text = build_report(path, generated_utc=NOW)
    assert "Deflated Sharpe Ratio" in text
    assert "cannot supply" in text


def test_report_counts_decisions_by_reason(tmp_path):
    path = _seed(tmp_path)
    text = build_report(path, generated_utc=NOW)
    assert "`SPREAD_TOO_WIDE`" in text
    assert "`NO_SETUP`" in text
    assert "`SETUP_FOUND`" in text


def test_report_shows_the_fault_free_streak(tmp_path):
    path = _seed(tmp_path)
    text = build_report(path, generated_utc=NOW)
    assert "2 / 10" in text


def test_report_is_deterministic(tmp_path):
    path = _seed(tmp_path)
    first = build_report(path, generated_utc=NOW)
    second = build_report(path, generated_utc=NOW)
    assert first == second


def test_report_marks_a_small_sample_provisional(tmp_path):
    path = _seed(tmp_path)
    text = build_report(path, generated_utc=NOW)
    assert "Provisional" in text


def test_report_never_claims_profit(tmp_path):
    path = _seed(tmp_path)
    text = build_report(path, generated_utc=NOW)
    assert "does not claim profit" in text
    assert "has an edge" in text


def test_write_report_creates_the_file(tmp_path):
    path = _seed(tmp_path)
    out = tmp_path / "report.md"
    write_report(path, out, generated_utc=NOW)
    assert out.is_file()
    assert "Decision-quality report" in out.read_text(encoding="utf-8")


def test_expected_max_sharpe_matches_the_paper():
    # Bailey & Lopez de Prado (2014) Exhibit 1: N=1000, sigma=1 -> ~3.26.
    assert expected_max_sharpe(1000, Decimal("1")) == pytest.approx(
        Decimal("3.2551"), abs=Decimal("0.001"))


def test_expected_max_sharpe_rises_with_trials():
    small = expected_max_sharpe(10, Decimal("1"))
    large = expected_max_sharpe(1000, Decimal("1"))
    assert large > small


def test_expected_max_sharpe_needs_two_trials():
    assert expected_max_sharpe(1, Decimal("1")) is None
    assert expected_max_sharpe(100, None) is None
    assert expected_max_sharpe(100, Decimal("0")) is None


def test_deflated_sharpe_falls_as_trials_grow():
    # The same observed Sharpe is less impressive the more variants were tried.
    few = deflated_sharpe_ratio(Decimal("0.10"), 5, Decimal("0.0004"), 500)
    many = deflated_sharpe_ratio(Decimal("0.10"), 500, Decimal("0.0004"), 500)
    assert few > many


def test_deflated_sharpe_is_none_without_a_trial_count():
    assert deflated_sharpe_ratio(Decimal("0.10"), None, Decimal("0.0004"), 500) is None
    assert deflated_sharpe_ratio(Decimal("0.10"), 1, Decimal("0.0004"), 500) is None


def test_deflated_sharpe_is_none_without_a_sample():
    assert deflated_sharpe_ratio(Decimal("0.10"), 10, Decimal("0.0004"), 1) is None


def test_deflated_sharpe_rejects_a_sharpe_below_the_noise_bar():
    # A Sharpe far below SR0 cannot be distinguished from the best of N noise
    # trials, so the probability must be low.
    value = deflated_sharpe_ratio(Decimal("0.01"), 1000, Decimal("0.01"), 500)
    assert value < Decimal("0.5")


def test_report_is_byte_identical_across_runs(tmp_path):
    # The audit found the default stamp came from the wall clock, so two runs
    # over the same journal produced different text. R3 requires reproducibility.
    path = _seed(tmp_path)
    first = build_report(path)
    second = build_report(path)
    assert first == second


def test_report_stamp_comes_from_the_journal_not_the_clock(tmp_path):
    path = _seed(tmp_path)
    text = build_report(path)
    assert "Generated: n/a (empty journal)" not in text
    assert "Generated: 20" in text


def test_an_empty_journal_reports_no_stamp(tmp_path):
    path = tmp_path / "empty.db"
    Journal(path)
    text = build_report(path)
    assert "Generated: n/a (empty journal)" in text
