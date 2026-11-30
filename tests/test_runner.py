from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.alert import AlertLog
from bybit_ai_exec.exposure import ExposureVerdict
from bybit_ai_exec.faults import (
    FaultCategory,
    FaultError,
    OutcomeCategory,
    SessionEvent,
    classify,
    count_faults,
    qualifies_for_streak,
    summarise,
)
from bybit_ai_exec.runner import Runner, RunnerError
from bybit_ai_exec.scan import Decision, ReasonCode, ScanStore
from bybit_ai_exec.session import SessionStore, WatchItem, window_utc
from bybit_ai_exec.spec import SpecError, load, validate
from bybit_ai_exec.strategy.opening_range_fade import ScanResult, Setup, finalise

UTC = timezone.utc
START = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)


def spec_payload(**overrides):
    base = {
        "schema_version": 1,
        "spec_id": "orf-btcusdt-m15-v1",
        "strategy": "opening_range_fade",
        "category": "linear",
        "symbol": "BTCUSDT",
        "timeframe": "M15",
        "params": {},
        "cost": {"min_stop_frac": "0.006", "max_cost_r": "0.15",
                 "entry_is_maker": True, "exit_is_maker": True},
        "windows": ["london_open"],
    }
    base.update(overrides)
    return base


def wide_setup():
    return Setup(side="Buy", entry=Decimal("90000"), stop=Decimal("89000"),
                 target=Decimal("92000"), sweep_extreme=Decimal("89000"),
                 range_high=Decimal("90100"), range_low=Decimal("89900"),
                 bars_to_reversal=1)


def ticket_rule(bars):
    return finalise(wide_setup())


def no_setup_rule(bars):
    return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP, "nothing")


def below_spec_floor_rule(bars):
    setup = Setup(side="Buy", entry=Decimal("90000"),
                  stop=Decimal("89505"), target=Decimal("90990"),
                  sweep_extreme=Decimal("89505"), range_high=Decimal("90100"),
                  range_low=Decimal("89900"), bars_to_reversal=1)
    return finalise(setup)


def raising_rule(bars):
    raise RuntimeError("boom")


class Clock:
    def __init__(self, start=START):
        self.now_utc = start

    def __call__(self):
        return self.now_utc

    def advance(self, minutes=1):
        self.now_utc += timedelta(minutes=minutes)


def make_runner(tmp_path, *, rule=ticket_rule, bars=None, spec=None,
                pinned=None, clock=None, alert_sink=None):
    spec = spec or validate(spec_payload())
    clock = clock or Clock()
    sessions = SessionStore(tmp_path / "s.db")
    scans = ScanStore(tmp_path / "s.db")
    alerts = AlertLog(tmp_path / "s.db")
    return Runner(
        spec=spec,
        pinned_sha256=pinned if pinned is not None else spec.sha256,
        sessions=sessions, scans=scans, alerts=alerts,
        bars_for=lambda symbol: bars if bars is not None else [object()],
        rule_for=lambda name: rule,
        now=clock, alert_sink=alert_sink,
        exposure_check=lambda symbol, setup: ExposureVerdict(
            True, "crypto_major", Decimal("0.01"), Decimal("0.01"), "ok")), clock


def watch(symbol="BTCUSDT"):
    start, end = window_utc(START, 8, 12)
    return WatchItem(symbol=symbol, category="linear", card="orf",
                     timeframe="M15", window_start_utc=start,
                     window_end_utc=end)


# -- spec pinning ---------------------------------------------------------


def test_open_rejects_a_mutated_spec(tmp_path):
    runner, _ = make_runner(tmp_path, pinned="0" * 64)
    with pytest.raises(SpecError, match="hash mismatch"):
        runner.open(watch_items=[watch()])


def test_open_rejects_a_missing_pin(tmp_path):
    runner, _ = make_runner(tmp_path, pinned="")
    with pytest.raises(SpecError, match="pinned sha256 is required"):
        runner.open(watch_items=[watch()])


def test_open_records_the_session(tmp_path):
    runner, _ = make_runner(tmp_path)
    session_id = runner.open(watch_items=[watch()])
    assert runner.sessions.get_session(session_id) is not None


# -- cycle behaviour ------------------------------------------------------


def test_run_cycle_requires_an_open_session(tmp_path):
    runner, _ = make_runner(tmp_path)
    with pytest.raises(RunnerError, match="open"):
        runner.run_cycle()


def test_run_cycle_rejects_an_empty_watch_list(tmp_path):
    runner, _ = make_runner(tmp_path)
    runner.open(watch_items=[])
    with pytest.raises(RunnerError, match="watch list is empty"):
        runner.run_cycle()


def test_a_ticket_is_recorded_and_alerted(tmp_path):
    runner, _ = make_runner(tmp_path)
    runner.open(watch_items=[watch()])
    results = runner.run_cycle()
    assert results[0].decision is Decision.TICKET
    assert len(runner.scans.decisions(runner._session_id)) == 1
    assert len(runner.alerts.alerts(runner._session_id)) == 1
    decision = runner.scans.decisions(runner._session_id)[0]
    assert decision["spec_sha256"] == runner.spec.sha256


def test_a_failed_alert_delivery_is_an_operational_fault(tmp_path):
    class FailedSink:
        def send(self, alert):
            return False

    runner, _ = make_runner(tmp_path, alert_sink=FailedSink())
    runner.open(watch_items=[watch()])
    runner.run_cycle()
    report = runner.close()
    assert report.faults[0].category is FaultCategory.TRANSPORT_ERROR


def test_candidate_below_the_pinned_stop_floor_is_blocked(tmp_path):
    runner, _ = make_runner(tmp_path, rule=below_spec_floor_rule)
    runner.open(watch_items=[watch()])
    result = runner.run_cycle()[0]
    assert result.decision is Decision.BLOCKED
    assert result.reason_code is ReasonCode.COST_TOO_HIGH


def test_a_ticket_without_exposure_check_is_fail_closed(tmp_path):
    runner, _ = make_runner(tmp_path)
    runner.exposure_check = None
    runner.open(watch_items=[watch()])
    result = runner.run_cycle()[0]
    report = runner.close()
    assert result.decision is Decision.BLOCKED
    assert result.reason_code is ReasonCode.RISK_LIMIT
    assert report.fault_count == 1


def test_a_strategy_window_outside_the_spec_is_blocked(tmp_path):
    clock = Clock(datetime(2026, 12, 1, 14, 0, tzinfo=UTC))
    runner, _ = make_runner(tmp_path, clock=clock)
    runner.open(watch_items=[watch()])
    result = runner.run_cycle()[0]
    assert result.decision is Decision.BLOCKED
    assert result.reason_code is ReasonCode.OUTSIDE_WINDOW


def test_a_no_setup_is_recorded_as_a_decision(tmp_path):
    # R1 requires NO_SETUP to be a recorded outcome, not an absence.
    runner, _ = make_runner(tmp_path, rule=no_setup_rule)
    runner.open(watch_items=[watch()])
    runner.run_cycle()
    assert len(runner.scans.decisions(runner._session_id)) == 1


def test_a_raising_rule_is_a_fault_not_a_crash(tmp_path):
    runner, _ = make_runner(tmp_path, rule=raising_rule)
    runner.open(watch_items=[watch()])
    results = runner.run_cycle()
    assert results[0].decision is Decision.BLOCKED
    report = runner.close()
    assert report.fault_count == 1
    assert report.faults[0].category is FaultCategory.UNHANDLED_EXCEPTION


def test_missing_bars_are_a_fault(tmp_path):
    runner, _ = make_runner(tmp_path, bars=[])
    runner.open(watch_items=[watch()])
    runner.run_cycle()
    report = runner.close()
    assert report.faults[0].category is FaultCategory.DATA_UNAVAILABLE


def test_an_unknown_strategy_is_a_spec_mismatch(tmp_path):
    runner, _ = make_runner(tmp_path)
    runner.rule_for = lambda name: (_ for _ in ()).throw(KeyError(name))
    runner.open(watch_items=[watch()])
    runner.run_cycle()
    report = runner.close()
    assert report.faults[0].category is FaultCategory.SPEC_MISMATCH


def test_outside_the_window_blocks_without_a_fault(tmp_path):
    # 03:00 UTC is the Asian mid-day stand-down.
    clock = Clock(datetime(2026, 12, 1, 3, 0, tzinfo=UTC))
    runner, _ = make_runner(tmp_path, clock=clock)
    runner.open(watch_items=[watch()])
    results = runner.run_cycle()
    assert results[0].reason_code is ReasonCode.OUTSIDE_WINDOW
    report = runner.close()
    assert report.fault_count == 0


# -- qualification --------------------------------------------------------


def test_a_clean_covered_session_qualifies(tmp_path):
    runner, clock = make_runner(tmp_path)
    runner.open(watch_items=[watch()])
    runner.run_cycle()
    clock.advance(30)
    report = runner.close()
    assert report.qualified
    assert report.decisions == 1


def test_a_session_with_no_decisions_does_not_qualify(tmp_path):
    runner, _ = make_runner(tmp_path)
    runner.open(watch_items=[watch()])
    report = runner.close()
    assert not report.qualified
    assert "did not scan" in report.qualification_reason


def test_a_faulted_session_does_not_qualify(tmp_path):
    runner, _ = make_runner(tmp_path, rule=raising_rule)
    runner.open(watch_items=[watch()])
    runner.run_cycle()
    report = runner.close()
    assert not report.qualified
    assert "fault" in report.qualification_reason


def test_the_streak_counts_only_qualified_sessions(tmp_path):
    runner, clock = make_runner(tmp_path)
    for _ in range(2):
        runner.open(watch_items=[watch()])
        runner.run_cycle()
        clock.advance(30)
        runner.close()
        clock.advance(60)
    # Two covered sessions, so the streak is 2 when coverage is required.
    assert runner.sessions.fault_free_streak(
        decisions=lambda sid: len(runner.scans.decisions(sid))) == 2


# -- fault vocabulary -----------------------------------------------------


def test_faults_and_outcomes_are_disjoint():
    assert not (set(FaultCategory) & set(OutcomeCategory))


def test_classify_accepts_both_vocabularies():
    assert classify("transport_error") is FaultCategory.TRANSPORT_ERROR
    assert classify("no_setup") is OutcomeCategory.NO_SETUP


def test_classify_rejects_an_unknown_string():
    with pytest.raises(FaultError, match="unknown category"):
        classify("something_new")


def test_a_session_event_rejects_a_bare_string():
    with pytest.raises(FaultError, match="must be a FaultCategory"):
        SessionEvent("transport_error")


def test_count_faults_ignores_outcomes():
    events = [SessionEvent(FaultCategory.TRANSPORT_ERROR),
              SessionEvent(OutcomeCategory.NO_SETUP),
              SessionEvent(OutcomeCategory.COST_BLOCKED)]
    assert count_faults(events) == 1


def test_summarise_splits_faults_from_outcomes():
    events = [SessionEvent(FaultCategory.TRANSPORT_ERROR),
              SessionEvent(FaultCategory.TRANSPORT_ERROR),
              SessionEvent(OutcomeCategory.NO_SETUP)]
    summary = summarise(events)
    assert summary["fault_count"] == 2
    assert summary["outcome_count"] == 1
    assert summary["faults"]["transport_error"] == 2


def test_qualification_requires_decisions():
    ok, reason = qualifies_for_streak([SessionEvent(OutcomeCategory.NO_SETUP)], 0)
    assert not ok
    assert "did not scan" in reason


def test_qualification_rejects_a_fault():
    ok, reason = qualifies_for_streak(
        [SessionEvent(FaultCategory.JOURNAL_IO_ERROR)], 5)
    assert not ok
    assert "fault" in reason


def test_qualification_accepts_a_clean_covered_session():
    ok, _ = qualifies_for_streak([SessionEvent(OutcomeCategory.NO_SETUP)], 3)
    assert ok


def test_an_exposure_block_prevents_the_ticket(tmp_path):
    from bybit_ai_exec.exposure import ExposureVerdict
    runner, _ = make_runner(tmp_path)
    runner.exposure_check = lambda symbol, risk: ExposureVerdict(
        False, "crypto_major", Decimal("0.03"), Decimal("0.03"),
        "GROUP_CAP: correlated pairs are one bet")
    runner.open(watch_items=[watch()])
    results = runner.run_cycle()
    assert results[0].decision is Decision.BLOCKED
    assert results[0].reason_code is ReasonCode.RISK_LIMIT
    assert "one bet" in results[0].detail


def test_an_allowed_exposure_lets_the_ticket_through(tmp_path):
    from bybit_ai_exec.exposure import ExposureVerdict
    runner, _ = make_runner(tmp_path)
    runner.exposure_check = lambda symbol, risk: ExposureVerdict(
        True, "crypto_major", Decimal("0.01"), Decimal("0.01"), "ok")
    runner.open(watch_items=[watch()])
    results = runner.run_cycle()
    assert results[0].decision is Decision.TICKET


def test_a_raising_exposure_check_is_a_fault(tmp_path):
    runner, _ = make_runner(tmp_path)
    def boom(symbol, risk):
        raise RuntimeError("exposure unreadable")
    runner.exposure_check = boom
    runner.open(watch_items=[watch()])
    results = runner.run_cycle()
    assert results[0].decision is Decision.BLOCKED
    report = runner.close()
    assert report.faults[0].category is FaultCategory.RISK_CHECK_ERROR
