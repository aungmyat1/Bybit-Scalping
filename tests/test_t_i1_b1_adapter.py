"""T-I1: B1 through the generic runner (D38).

`trend_following.scan` returns `(setup, reason)`; the runner reads a
`ScanResult`. These tests drive the real registry and the real
`Runner.run_cycle` on synthetic fixture bars only.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from bybit_ai_exec import operate
from bybit_ai_exec.faults import FaultCategory
from bybit_ai_exec.scan import Decision, ReasonCode
from bybit_ai_exec.spec import validate
from bybit_ai_exec.strategy.opening_range_fade import Bar
from bybit_ai_exec.strategy.trend_following import scan as raw_scan
from bybit_ai_exec.strategy.vwap_bounce import VolumeBar

from test_runner import make_runner, spec_payload, watch

START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _bars(prices):
    out = []
    for i, price in enumerate(prices):
        p = Decimal(str(price))
        out.append(Bar(START + timedelta(minutes=240 * i), p, p + 1, p - 1, p))
    return out


def flat(count=250):
    return _bars([100 + (i % 5) for i in range(count)])


def breakout(count=250):
    prices = [Decimal(100) + Decimal(i % 5) for i in range(count - 1)]
    prices.append(prices[-1] + 20)
    return _bars(prices)


def trending(count=400):
    """A sawtooth with upward drift: real breakouts, so parity is not vacuous.

    `flat` and `breakout` yield **zero** setups over a full walk, so a parity
    test against them would pass while comparing nothing. This fixture produces
    nine B1 signals over the walk, which is what makes the comparison mean
    something.
    """
    return _bars([100 + i * 0.3 + (5 if i % 20 < 10 else -5)
                  for i in range(count)])


def b1_runner(tmp_path, fixture):
    spec = validate(spec_payload(strategy="trend_following"))
    runner, _ = make_runner(tmp_path, rule=None, bars=fixture, spec=spec)
    runner.rule_for = operate.rule_for          # the real registry
    return runner


# -- end to end ------------------------------------------------------------

def test_b1_no_setup_through_the_real_runner(tmp_path):
    runner = b1_runner(tmp_path, flat())
    runner.open(watch_items=[watch()])
    result = runner.run_cycle()[0]
    assert result.decision is Decision.NO_SETUP
    assert result.reason_code is ReasonCode.NO_SETUP
    assert result.detail == "no breakout"         # reason text kept
    assert runner.close().fault_count == 0


def test_b1_ticket_through_the_real_runner(tmp_path):
    runner = b1_runner(tmp_path, breakout())
    runner.open(watch_items=[watch()])
    result = runner.run_cycle()[0]
    assert result.decision is Decision.TICKET
    assert result.setup.side == "Buy"
    assert len(runner.scans.decisions(runner._session_id)) == 1


# -- contract over the real registry ---------------------------------------

def volume_bars(count=250):
    return [VolumeBar(b.open_utc, b.open, b.high, b.low, b.close, Decimal(10))
            for b in flat(count)]


@pytest.mark.parametrize("name", sorted(operate.RULES))
def test_every_registered_rule_returns_a_scan_result(name):
    # Each rule gets fixtures it can use (vwap_bounce needs volume). At least
    # one call must *return*, and every returned value must carry the four
    # fields the runner reads. A rule that only ever raises fails this test.
    rule = operate.rule_for(name)
    returned = []
    for fixture in (breakout, flat, volume_bars):
        try:
            returned.append(rule(fixture()))
        except Exception:
            continue
    assert returned, f"{name} raised on every fixture; contract unchecked"
    for result in returned:
        assert isinstance(result.decision, Decision), name
        assert isinstance(result.reason_code, ReasonCode), name
        assert isinstance(result.detail, str), name
        assert hasattr(result, "setup"), name


def test_b1_returns_on_both_fixtures():
    for fixture in (breakout, flat):
        result = operate.rule_for("trend_following")(fixture())
        assert isinstance(result.decision, Decision)


def test_the_registry_holds_the_adapter_not_the_raw_scan():
    assert operate.RULES["trend_following"] is operate.b1_scan
    assert operate.RULES["trend_following"] is not raw_scan


def _ticket(setup):
    return SimpleNamespace(decision=Decision.TICKET,
                           reason_code=ReasonCode.SETUP_FOUND,
                           detail="probe", setup=setup)


class ChangingEntry:
    """Valid on the first read of entry, raising on any later read."""

    side = "Buy"
    stop = Decimal("90")

    def __init__(self):
        self._reads = 0

    @property
    def entry(self):
        self._reads += 1
        if self._reads > 1:
            raise ValueError("entry changed after validation")
        return Decimal("100")


class BrokenDetail:
    decision = Decision.NO_SETUP
    reason_code = ReasonCode.NO_SETUP
    setup = None

    @property
    def detail(self):
        raise ValueError("malformed result detail")


# -- wrong type is BLOCKED + SPEC_MISMATCH, never a crash -------------------

@pytest.mark.parametrize("bad", [
    lambda bars: (None, "raw tuple"),
    lambda bars: None,
    lambda bars: "TICKET",
    lambda bars: [Decision.TICKET],
    lambda bars: {"decision": Decision.TICKET},
    # Codex round 1: decision and reason_code only
    lambda bars: SimpleNamespace(decision=Decision.NO_SETUP,
                                 reason_code=ReasonCode.NO_SETUP),
    lambda bars: SimpleNamespace(decision=Decision.NO_SETUP,
                                 reason_code=ReasonCode.NO_SETUP,
                                 detail=None, setup=None),
    # Codex round 2: a TICKET with a malformed setup; a raising attribute
    lambda bars: SimpleNamespace(decision=Decision.TICKET,
                                 reason_code=ReasonCode.SETUP_FOUND,
                                 detail="bad setup", setup=object()),
    lambda bars: SimpleNamespace(decision=Decision.TICKET,
                                 reason_code=ReasonCode.SETUP_FOUND,
                                 detail="float entry",
                                 setup=SimpleNamespace(side="Buy", entry=1.0,
                                                       stop=0.5)),
    lambda bars: BrokenDetail(),
    # Codex round 3: non-finite values; a property that changes after a read
    lambda bars: _ticket(SimpleNamespace(side="Buy", entry=Decimal("100"),
                                         stop=Decimal("NaN"))),
    lambda bars: _ticket(SimpleNamespace(side="Buy", entry=Decimal("Infinity"),
                                         stop=Decimal("90"))),
    lambda bars: _ticket(SimpleNamespace(side="Buy", entry=Decimal("100"),
                                         stop=Decimal("100"))),
])
def test_a_wrong_result_type_is_blocked_not_raised(tmp_path, bad):
    runner, _ = make_runner(tmp_path, rule=bad)
    runner.open(watch_items=[watch()])
    result = runner.run_cycle()[0]
    report = runner.close()
    assert result.decision is Decision.BLOCKED
    assert report.faults[0].category is FaultCategory.SPEC_MISMATCH


def test_a_raising_rule_stays_unhandled_not_spec_mismatch(tmp_path):
    """The new contract guard must not reclassify a raising rule.

    A rule that raises is a different defect from one that returns the wrong
    type, and the runner already had a category for it. Adding the type guard
    must leave it alone.
    """
    def boom(bars):
        raise RuntimeError("rule exploded")

    runner, _ = make_runner(tmp_path, rule=boom)
    runner.open(watch_items=[watch()])
    result = runner.run_cycle()[0]
    report = runner.close()
    assert result.decision is Decision.BLOCKED
    assert report.faults[0].category is FaultCategory.UNHANDLED_EXCEPTION
    assert "strategy raised" in result.detail


# -- parity: the adapter changes the type, not the signal ------------------

def _backtest_scan_sequence(bars, *, require_filter=True):
    """The setups `backtest_trend.backtest` finds, via its own call shape.

    `scripts/backtest_trend.py` walks the history and calls `scan(context,
    require_filter=..., entry_lookback=..., exit_lookback=..., ema_period=...)`
    on each growing prefix. This reproduces that sequence with the real
    `trend_following.scan`, so the adapter can be compared against the
    *backtest's* use of scan rather than against a single call.
    """
    from bybit_ai_exec.strategy.trend_following import (
        EMA_PERIOD,
        ENTRY_LOOKBACK,
        EXIT_LOOKBACK,
    )

    found = []
    index = max(ENTRY_LOOKBACK, EMA_PERIOD) + 10
    while index < len(bars) - 1:
        context = bars[:index + 1]
        setup, _reason = raw_scan(context, require_filter=require_filter,
                                  entry_lookback=ENTRY_LOOKBACK,
                                  exit_lookback=EXIT_LOOKBACK,
                                  ema_period=EMA_PERIOD)
        if setup is not None:
            found.append((index, setup.side, setup.entry, setup.stop,
                          setup.exit_level, setup.breakout_level))
        index += 1
    return found


@pytest.mark.parametrize("fixture", [flat, breakout])
def test_adapter_setups_equal_the_raw_scan(fixture):
    bars = fixture()
    setup, reason = raw_scan(bars)
    adapted = operate.b1_scan(bars)
    if setup is None:
        assert adapted.setup is None and adapted.detail == reason
        return
    s = adapted.setup
    assert (s.side, s.entry, s.stop, s.exit_level, s.breakout_level,
            s.ema, s.filtered) == (setup.side, setup.entry, setup.stop,
                                   setup.exit_level, setup.breakout_level,
                                   setup.ema, setup.filtered)


@pytest.mark.parametrize("fixture", [flat, breakout, trending])
def test_adapter_parity_with_backtest_trend_over_the_whole_walk(fixture):
    """Parity over the sequence, which is how `backtest_trend` uses `scan`.

    The backtest calls `scan` on every growing prefix; a single-call comparison
    would not catch an adapter that agreed at the final bar and disagreed
    earlier. The setups, their sides and their levels must be identical.

    `flat` and `breakout` find zero setups over the walk, so `trending` is the
    fixture that makes this test non-vacuous; it is asserted to find more than
    zero so the comparison cannot silently degrade to `[] == []` again.
    """
    bars = fixture()
    reference = _backtest_scan_sequence(bars)
    adapter_found = []
    index = max(200, 55) + 10
    while index < len(bars) - 1:
        result = operate.b1_scan(bars[:index + 1])
        if result.setup is not None:
            s = result.setup
            adapter_found.append((index, s.side, s.entry, s.stop,
                                  s.exit_level, s.breakout_level))
        index += 1
    if fixture is trending:
        assert len(reference) > 0, \
            "the parity fixture must produce setups, or the test is vacuous"
    assert adapter_found == reference, \
        f"the adapter disagrees with backtest_trend's use of scan on {fixture}"


def test_the_reason_text_is_kept_verbatim():
    """(None, reason) -> NO_SETUP with the reason text, not a paraphrase."""
    bars = flat()
    setup, reason = raw_scan(bars)
    assert setup is None
    adapted = operate.b1_scan(bars)
    assert adapted.decision is Decision.NO_SETUP
    assert adapted.detail == reason
    assert adapted.detail == "no breakout"

    # A different rejection path keeps its own text.
    short = bars[:10]
    _setup, short_reason = raw_scan(short)
    assert operate.b1_scan(short).detail == short_reason
    assert short_reason.startswith("need ")


def test_b1_setup_has_no_invented_target():
    s = operate.b1_scan(breakout()).setup
    assert not hasattr(s, "target")


def test_entry_is_read_once_so_a_later_change_cannot_crash(tmp_path):
    # Codex round 3: a property valid on the first read, raising afterwards.
    # The guard reads entry once and the cost check uses that copy, so the
    # cycle completes; any later read (alerting) is already fault-contained.
    runner, _ = make_runner(tmp_path, rule=lambda bars: _ticket(ChangingEntry()))
    runner.open(watch_items=[watch()])
    result = runner.run_cycle()[0]          # must not raise
    runner.close()
    assert result.decision in (Decision.TICKET, Decision.BLOCKED)
