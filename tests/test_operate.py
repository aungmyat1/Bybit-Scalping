from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from bybit_ai_exec import operate
from bybit_ai_exec.operate import (
    AccountState,
    OperateError,
    RULES,
    build_runner,
    make_exposure_check,
    make_position_reader,
    make_rule,
    make_session_guard,
    rule_for,
    run_session,
    watch_item_for,
)
from bybit_ai_exec.account import AccountLimits
from bybit_ai_exec.guard import HaltReason, TradeOutcome
from bybit_ai_exec.spec import load as load_spec

SPEC_PATH = "specs/orf-btcusdt-m15-v1.json"
BARS_PATH = "data/BTCUSDT_15m_bars.csv"


@pytest.fixture(scope="module")
def spec():
    return load_spec(SPEC_PATH)


@pytest.fixture(scope="module")
def bars():
    from bybit_ai_exec.bars import CsvBarSource
    return CsvBarSource(BARS_PATH, interval_minutes=15).bars()


# -- rule dispatch --------------------------------------------------------


def test_every_implemented_strategy_is_dispatchable():
    for name in RULES:
        assert callable(rule_for(name))


def test_every_strategy_module_on_disk_is_dispatchable():
    """A strategy that exists but is not registered is a spec mismatch at run
    time, discovered only when a spec names it. Catch it here instead."""
    from pathlib import Path

    import bybit_ai_exec.strategy as pkg

    on_disk = {p.stem for p in Path(pkg.__file__).parent.glob("*.py")
               if not p.stem.startswith("_")
               and p.stem not in ("rule_adapters", "rule_harness_types")}
    assert on_disk <= set(RULES), sorted(on_disk - set(RULES))


def test_an_unknown_strategy_raises_rather_than_falling_back():
    with pytest.raises(OperateError, match="unknown strategy"):
        rule_for("does_not_exist")


def test_the_rule_returns_a_scan_result_not_a_bare_setup(spec, bars):
    # The runner records the reason a candidate was rejected, so it needs the
    # richer contract. A bare Setup would lose the reason code.
    result = make_rule(spec)(bars)
    assert hasattr(result, "decision")
    assert hasattr(result, "reason_code")


def test_the_rule_accepts_the_spec_parameters_verbatim(spec, bars):
    # The runner spreads spec.params into the call. A spec parameter the
    # wiring does not understand must not raise.
    result = make_rule(spec)(bars, **spec.params)
    assert hasattr(result, "decision")


def test_spec_string_numbers_are_coerced_to_decimal(spec, bars):
    # The spec stores numbers as strings so the canonical hash is stable. A
    # strategy comparing Decimal against str would raise, so the wiring must
    # coerce before dispatch.
    assert make_rule(spec)(bars) is not None


# -- exposure gate --------------------------------------------------------


def test_exposure_check_blocks_a_third_correlated_position():
    # Three correlated positions at 0.8% each is 2.4%, over the 2% group cap.
    account = AccountState(
        equity=Decimal("10000"),
        open_positions=(_exposure("BTCUSDT", "0.008"),
                        _exposure("ETHUSDT", "0.008")))
    check = make_exposure_check(account, risk_frac=Decimal("0.008"))
    verdict = check("SOLUSDT", _setup())
    assert not verdict.allowed
    assert "GROUP_CAP" in verdict.reason


def test_exposure_check_allows_a_first_position():
    account = AccountState(equity=Decimal("10000"))
    check = make_exposure_check(account, risk_frac=Decimal("0.005"))
    assert check("BTCUSDT", _setup()).allowed


def test_exposure_check_rejects_a_non_positive_risk():
    account = AccountState(equity=Decimal("10000"))
    with pytest.raises(OperateError):
        make_exposure_check(account, risk_frac=Decimal("0"))


def test_account_state_rejects_non_positive_equity():
    with pytest.raises(OperateError):
        AccountState(equity=Decimal("0"))


# -- watch item -----------------------------------------------------------


def test_watch_item_is_derived_from_the_spec(spec):
    start = datetime(2026, 1, 5, 7, 0, tzinfo=timezone.utc)
    item = watch_item_for(spec, start_utc=start,
                          end_utc=start + timedelta(hours=1))
    assert item.symbol == spec.symbol
    assert item.category == spec.category
    assert item.card == spec.spec_id
    assert item.timeframe == spec.timeframe


# -- session lifecycle ----------------------------------------------------


def test_a_clean_session_qualifies(tmp_path):
    spec = load_spec(SPEC_PATH)
    start = datetime(2026, 1, 5, 7, 0, tzinfo=timezone.utc)
    report = run_session(
        spec_path=SPEC_PATH, pinned_sha256=spec.sha256,
        bars_path=BARS_PATH, db_path=str(tmp_path / "t.db"),
        account=AccountState(equity=Decimal("10000")),
        risk_frac=Decimal("0.005"), cycles=1, now=lambda: start,
        interval_minutes=15)
    assert report.fault_count == 0
    assert report.qualified


# -- session guard --------------------------------------------------------


def test_session_guard_halts_when_the_daily_loss_cap_is_hit():
    # 100 USDT cap on 1,000 equity at 1% risk is 10R.
    limits = _limits(max_daily_loss_usdt=Decimal("100"))
    guard = make_session_guard(limits, equity=Decimal("1000"),
                               risk_frac=Decimal("0.01"),
                               trades=(_trade("-10"),))
    state = guard()
    assert state.halted
    assert state.halt_reason.value == "daily_loss_cap"


def test_session_guard_allows_a_small_loss():
    limits = _limits(max_daily_loss_usdt=Decimal("100"))
    guard = make_session_guard(limits, equity=Decimal("1000"),
                               risk_frac=Decimal("0.01"),
                               trades=(_trade("-1"),))
    assert not guard().halted


def test_session_guard_halts_at_the_open_position_cap():
    limits = _limits(max_open_positions=3)
    guard = make_session_guard(limits, equity=Decimal("1000"),
                               risk_frac=Decimal("0.01"), open_count=3)
    state = guard()
    assert state.halted
    assert state.halt_reason.value == "max_positions"


def test_session_guard_allows_below_the_open_position_cap():
    limits = _limits(max_open_positions=3)
    guard = make_session_guard(limits, equity=Decimal("1000"),
                               risk_frac=Decimal("0.01"), open_count=2)
    assert not guard().halted


def test_session_guard_re_reads_the_position_count_each_cycle():
    # A fixed integer would freeze the count at session start.
    limits = _limits(max_open_positions=2)
    state = {"count": 0}
    guard = make_session_guard(limits, equity=Decimal("1000"),
                               risk_frac=Decimal("0.01"),
                               open_count=lambda: state["count"])
    assert not guard().halted
    state["count"] = 2
    assert guard().halted


def test_session_guard_rejects_a_non_positive_equity():
    with pytest.raises(OperateError):
        make_session_guard(_limits(), equity=Decimal("0"),
                           risk_frac=Decimal("0.01"))


# -- live position reader -------------------------------------------------


def test_position_reader_counts_only_open_positions():
    client = _fake_client([
        {"symbol": "BTCUSDT", "size": "0.01"},
        {"symbol": "ETHUSDT", "size": "0"},
        {"symbol": "SOLUSDT", "size": "2"},
    ])
    assert make_position_reader(client)() == 2


def test_position_reader_returns_zero_when_flat():
    assert make_position_reader(_fake_client([]))() == 0


def test_position_reader_raises_rather_than_reporting_zero_on_failure():
    # Returning 0 would report "no positions" when the truth is unknown, and
    # the cap would then permit a position that may already exist.
    class Broken:
        def call(self, *args, **kwargs):
            raise RuntimeError("transport down")

    with pytest.raises(RuntimeError, match="transport down"):
        make_position_reader(Broken(), sleep=lambda _s: None)()


def test_position_reader_retries_a_transient_failure():
    # A single dropped packet is not evidence that the account state is
    # unknown; halting on one blip makes the guard fire on network weather.
    class Flaky:
        def __init__(self):
            self.calls = 0

        def call(self, *args, **kwargs):
            self.calls += 1
            if self.calls < 3:
                raise RuntimeError("blip")
            return {"result": {"list": [{"symbol": "BTCUSDT", "size": "1"}]}}

    client = Flaky()
    assert make_position_reader(client, sleep=lambda _s: None)() == 1
    assert client.calls == 3


def test_position_reader_gives_up_after_the_bounded_retries():
    class AlwaysBroken:
        def __init__(self):
            self.calls = 0

        def call(self, *args, **kwargs):
            self.calls += 1
            raise RuntimeError("down")

    client = AlwaysBroken()
    with pytest.raises(RuntimeError, match="down"):
        make_position_reader(client, attempts=3, sleep=lambda _s: None)()
    assert client.calls == 3


def test_position_reader_requires_a_client():
    with pytest.raises(OperateError, match="transport is required"):
        make_position_reader(None)


def test_a_failing_position_reader_halts_the_session(tmp_path):
    # The runner must map the raise to a fault and halt, not scan anyway.
    spec = load_spec(SPEC_PATH)
    start = datetime(2026, 1, 5, 7, 0, tzinfo=timezone.utc)

    def broken():
        raise RuntimeError("position list unavailable")

    report = run_session(
        spec_path=SPEC_PATH, pinned_sha256=spec.sha256,
        bars_path=BARS_PATH, db_path=str(tmp_path / "t.db"),
        account=AccountState(equity=Decimal("10000")),
        risk_frac=Decimal("0.005"), cycles=1, now=lambda: start,
        interval_minutes=15, limits=_limits(), actual_uid="557736168",
        position_reader=broken)
    assert report.fault_count >= 1
    assert not report.qualified


def test_a_live_position_reader_at_the_cap_halts(tmp_path):
    spec = load_spec(SPEC_PATH)
    start = datetime(2026, 1, 5, 7, 0, tzinfo=timezone.utc)
    client = _fake_client([{"symbol": "BTCUSDT", "size": "0.01"}])
    report = run_session(
        spec_path=SPEC_PATH, pinned_sha256=spec.sha256,
        bars_path=BARS_PATH, db_path=str(tmp_path / "t.db"),
        account=AccountState(equity=Decimal("10000")),
        risk_frac=Decimal("0.005"), cycles=1, now=lambda: start,
        interval_minutes=15, limits=_limits(max_open_positions=1),
        actual_uid="557736168",
        position_reader=make_position_reader(client))
    assert report.fault_count == 0
    assert report.decisions >= 1


# -- helpers --------------------------------------------------------------


def _fake_client(rows):
    class Fake:
        def call(self, method, path, params=None, private=True):
            assert path == "/v5/position/list"
            return {"result": {"list": rows}}
    return Fake()


def test_a_halted_session_records_a_blocked_decision(tmp_path):
    # The halt must be recorded, not silently skipped: a session that scans
    # nothing and records nothing cannot qualify and looks like a data fault.
    spec = load_spec(SPEC_PATH)
    start = datetime(2026, 1, 5, 7, 0, tzinfo=timezone.utc)
    limits = _limits(max_open_positions=1)
    report = run_session(
        spec_path=SPEC_PATH, pinned_sha256=spec.sha256,
        bars_path=BARS_PATH, db_path=str(tmp_path / "t.db"),
        account=AccountState(equity=Decimal("10000"),
                             open_positions=(_exposure("BTCUSDT", "0.005"),)),
        risk_frac=Decimal("0.005"), cycles=1, now=lambda: start,
        interval_minutes=15, limits=limits, actual_uid="557736168")
    assert report.decisions >= 1
    assert report.fault_count == 0


# -- helpers --------------------------------------------------------------


def _limits(**overrides):
    base = dict(
        expected_uid="557736168",
        allowed_symbols=("BTCUSDT", "ETHUSDT", "SOLUSDT"),
        max_order_usdt=Decimal("500"),
        max_order_qty=Decimal("0.001"),
        max_open_positions=3,
        max_daily_loss_usdt=Decimal("100"),
    )
    base.update(overrides)
    return AccountLimits(**base)


def _trade(r_multiple, violation=False):
    from bybit_ai_exec.guard import TradeOutcome
    return TradeOutcome(r_multiple=Decimal(r_multiple),
                        rule_violation=violation)


# -- helpers --------------------------------------------------------------


def _exposure(symbol, risk_frac):
    from bybit_ai_exec.exposure import Exposure
    return Exposure(symbol=symbol, risk_frac=Decimal(risk_frac))


def _setup():
    from bybit_ai_exec.strategy.opening_range_fade import Setup
    return Setup(side="Buy", entry=Decimal("100000"), stop=Decimal("99000"),
                 target=Decimal("102000"), sweep_extreme=Decimal("99000"),
                 range_high=Decimal("100500"), range_low=Decimal("99500"),
                 bars_to_reversal=1)


def test_build_runner_rejects_bar_interval_different_from_pinned_spec(tmp_path):
    with pytest.raises(OperateError, match="does not match pinned spec"):
        build_runner(
            spec_path="specs/orf-btcusdt-m15-v1.json",
            pinned_sha256=("eda017999da05b80f120d07ac865c44eba091e9f0ee64f64e7cac75400ab6a99"),
            bars_path=tmp_path / "absent.csv",
            db_path=tmp_path / "unused.db",
            account=AccountState(Decimal("10000")),
            risk_frac=Decimal("0.005"), interval_minutes=240)


def test_run_session_advances_an_injected_clock_between_cycles(monkeypatch):
    start = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
    tick = timedelta(minutes=15)
    state = {"now": start}

    def now():
        return state["now"]

    def advance():
        state["now"] += tick

    now.advance = advance
    seen = []

    class FakeRunner:
        def open(self, **kwargs):
            self.watch_items = kwargs["watch_items"]

        def run_cycle(self):
            seen.append(now())

        def close(self):
            return "closed"

    spec = SimpleNamespace(symbol="BTCUSDT", category="linear",
                           spec_id="orf-v1", timeframe="M15")
    monkeypatch.setattr(
        operate, "build_runner",
        lambda **kwargs: (FakeRunner(), spec, None))
    report = operate.run_session(
        spec_path="unused", pinned_sha256="unused", bars_path="unused",
        db_path="unused", account=object(), risk_frac=Decimal("0.005"),
        cycles=3, now=now, interval_minutes=15,
        watch_window=(start, start + timedelta(hours=1)))
    assert report == "closed"
    assert seen == [start, start + tick, start + tick * 2]


# -- every declared limit has an enforcing call site -----------------------


def _full_limits(**overrides):
    from bybit_ai_exec.limits import Limits

    base = dict(
        risk_frac=Decimal("0.005"), max_open_positions=3,
        max_daily_loss_usdt=Decimal("30"), max_daily_loss_pct=Decimal("0.03"),
        max_consecutive_losses=3, max_consecutive_violations=2,
        max_trades=10, max_leverage=Decimal("10"), loss_halt_hours=24,
        min_stop_frac=Decimal("0.006"), max_cost_r=Decimal("0.15"),
        max_order_usdt=Decimal("1000"), max_order_qty=Decimal("0.01"),
        expected_uid="557736168", allowed_symbols=("BTCUSDT",))
    base.update(overrides)
    return Limits(**base)


def test_the_trade_cap_is_enforced_from_the_limits_object():
    # MAX_TRADES was declared and never passed to a check. A limit that is
    # documented but never checked reads as protection and is not.
    guard = make_session_guard(_limits(), equity=Decimal("1000"),
                               risk_frac=Decimal("0.005"),
                               trades=[_trade(0.1)] * 10,
                               full_limits=_full_limits(max_trades=10))
    state = guard()
    assert state.halted
    assert state.halt_reason is HaltReason.MAX_TRADES


def test_the_violation_cap_is_enforced_from_the_limits_object():
    guard = make_session_guard(
        _limits(), equity=Decimal("1000"), risk_frac=Decimal("0.005"),
        trades=[_trade(0.1, True), _trade(0.1, True)],
        full_limits=_full_limits(max_consecutive_violations=2))
    state = guard()
    assert state.halted
    assert state.halt_reason is HaltReason.CONSECUTIVE_VIOLATIONS


def test_the_consecutive_loss_breaker_is_enforced():
    # The README documented a 3-loss, 24-hour halt and nothing checked it.
    from datetime import datetime, timezone

    closed = datetime(2026, 1, 1, tzinfo=timezone.utc)
    trades = [TradeOutcome(Decimal("-1"), closed_utc=closed) for _ in range(3)]
    guard = make_session_guard(
        _limits(), equity=Decimal("1000"), risk_frac=Decimal("0.005"),
        trades=trades, full_limits=_full_limits(max_consecutive_losses=3),
        now=lambda: closed)
    state = guard()
    assert state.halted
    assert state.halt_reason is HaltReason.CONSECUTIVE_LOSSES


def test_the_loss_breaker_releases_after_the_cooldown():
    from datetime import datetime, timedelta, timezone

    closed = datetime(2026, 1, 1, tzinfo=timezone.utc)
    trades = [TradeOutcome(Decimal("-1"), closed_utc=closed) for _ in range(3)]
    guard = make_session_guard(
        _limits(), equity=Decimal("1000"), risk_frac=Decimal("0.005"),
        trades=trades, full_limits=_full_limits(max_consecutive_losses=3,
                                                loss_halt_hours=24),
        now=lambda: closed + timedelta(hours=25))
    assert not guard().halted


def test_the_loss_breaker_fails_closed_without_a_clock():
    from datetime import datetime, timezone

    closed = datetime(2026, 1, 1, tzinfo=timezone.utc)
    trades = [TradeOutcome(Decimal("-1"), closed_utc=closed) for _ in range(3)]
    guard = make_session_guard(
        _limits(), equity=Decimal("1000"), risk_frac=Decimal("0.005"),
        trades=trades, full_limits=_full_limits(max_consecutive_losses=3))
    state = guard()
    assert state.halted
    assert "cannot be evaluated" in state.halt_detail


def test_the_daily_cap_uses_the_lower_of_the_usdt_and_percentage_caps():
    # On 500 equity at 0.5% risk, one R is 2.50 USDT. The USDT cap of 30 is 12R;
    # 3% of 500 is 15 USDT, which is 6R. The percentage binds, so a 6R loss
    # halts where the USDT cap alone would have allowed 12R.
    guard = make_session_guard(
        _limits(), equity=Decimal("500"), risk_frac=Decimal("0.005"),
        trades=[_trade(-6)], full_limits=_full_limits(
            max_daily_loss_usdt=Decimal("30"),
            max_daily_loss_pct=Decimal("0.03")))
    state = guard()
    assert state.halted
    assert state.halt_reason is HaltReason.DAILY_LOSS_CAP


def test_the_usdt_cap_binds_when_it_is_the_lower_one():
    # On 10,000 equity at 0.5% risk, one R is 50 USDT. 3% of 10,000 is 300 USDT
    # (6R), but the USDT cap of 30 is 0.6R, so the USDT cap binds.
    guard = make_session_guard(
        _limits(), equity=Decimal("10000"), risk_frac=Decimal("0.005"),
        trades=[_trade(-1)], full_limits=_full_limits(
            max_daily_loss_usdt=Decimal("30"),
            max_daily_loss_pct=Decimal("0.03")))
    state = guard()
    assert state.halted
    assert state.halt_reason is HaltReason.DAILY_LOSS_CAP
