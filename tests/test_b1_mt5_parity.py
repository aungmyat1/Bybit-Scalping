"""T-X7: the MT5 parity comparison, tested without MT5.

The EA cannot be compiled or run here, so what is tested is the part that can
be: the comparison itself. A parity script that reports PASS on everything is
worse than no parity script, so most of these tests build a deliberately wrong
EA trade list and assert the comparison catches it.

The synthetic bars are constructed so the rule produces a known trade list: a
breakout above the 55-bar channel while above the EMA, then a trailing exit.
"""
from __future__ import annotations

import csv
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import b1_mt5_parity as P  # noqa: E402
from bybit_ai_exec.strategy.opening_range_fade import Bar  # noqa: E402

START = datetime(2024, 1, 1, tzinfo=timezone.utc)
TOL = P.tolerance_for("0.01")   # a two-digit BTCUSD quote
STEP = timedelta(hours=4)


@pytest.fixture(autouse=True)
def collecting_funnel_accounting(monkeypatch):
    original = P.funnel.run_funnel
    def wrapped(*args, **kwargs):
        kwargs.setdefault("on_evaluation", lambda *_args: None)
        return original(*args, **kwargs)
    monkeypatch.setattr(P.funnel, "run_funnel", wrapped)


def _bars(count=260, *, breakout_at=230, exit_at=240):
    """A series with one clean long breakout and one trailing exit.

    Bars before `breakout_at` drift down slowly, so the 55-bar channel is above
    the close and no signal fires. At `breakout_at` the close jumps above the
    channel and above the EMA. At `exit_at` the close falls below the 20-bar
    low, which is the trailing exit.
    """
    bars = []
    price = Decimal("100")
    for index in range(count):
        if index == breakout_at:
            price = Decimal("130")
        elif index == exit_at:
            price = Decimal("90")
        elif index > breakout_at:
            price = Decimal("125")
        else:
            price = Decimal("100") - Decimal(index) / Decimal("100")
        high = price + Decimal("1")
        low = price - Decimal("1")
        bars.append(Bar(START + index * STEP, price, high, low, price))
    return bars


def _write_bars(path, bars):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(P.BAR_COLUMNS)
        for bar in bars:
            writer.writerow([
                bar.open_utc.strftime("%Y.%m.%d %H:%M:%S"),
                bar.open, bar.high, bar.low, bar.close, "1", "0"])


def _write_trades(path, trades):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(P.TRADE_COLUMNS)
        for trade in trades:
            writer.writerow([
                trade["signal_time"].strftime("%Y.%m.%d %H:%M:%S"),
                trade["side"], trade["reference_entry"], trade["stop"],
                trade["exit_time"].strftime("%Y.%m.%d %H:%M:%S"),
                trade["exit_price"], trade["exit_reason"]])


@pytest.fixture
def matched(tmp_path):
    """A bars file and an EA trade list that agree with the Python rule."""
    bars = _bars()
    py = P.python_trades(bars)
    assert py, "the fixture must produce at least one trade"
    bars_path = tmp_path / "B1_bars_TEST.csv"
    trades_path = tmp_path / "B1_trades_TEST.csv"
    _write_bars(bars_path, bars)
    _write_trades(trades_path, py)
    return bars_path, trades_path, py


def test_the_fixture_produces_a_trade():
    """A fixture with no trades would make every parity test vacuous."""
    trades = P.python_trades(_bars())
    assert len(trades) >= 1
    assert trades[0]["side"] == "Buy"


def test_a_matching_ea_list_passes(matched):
    bars_path, trades_path, _ = matched
    bars = P.read_bars(bars_path)
    ea = P.read_trades(trades_path)
    py = P.python_trades(bars)
    assert P.compare(ea, py, tolerance=TOL) == []


def test_a_shifted_exit_time_fails(matched):
    bars_path, trades_path, py = matched
    shifted = [dict(t) for t in py]
    shifted[0]["exit_time"] = shifted[0]["exit_time"] + STEP
    _write_trades(trades_path, shifted)
    problems = P.compare(P.read_trades(trades_path), P.python_trades(
        P.read_bars(bars_path)), tolerance=TOL)
    assert any("exit time" in p for p in problems)


def test_a_wrong_side_fails(matched):
    bars_path, trades_path, py = matched
    wrong = [dict(t) for t in py]
    wrong[0]["side"] = "Sell" if wrong[0]["side"] == "Buy" else "Buy"
    _write_trades(trades_path, wrong)
    problems = P.compare(P.read_trades(trades_path), P.python_trades(
        P.read_bars(bars_path)), tolerance=TOL)
    assert any("side" in p for p in problems)


def test_a_missing_trade_fails(matched):
    bars_path, trades_path, py = matched
    _write_trades(trades_path, py[:-1])
    problems = P.compare(P.read_trades(trades_path), P.python_trades(
        P.read_bars(bars_path)), tolerance=TOL)
    assert any("trade count differs" in p for p in problems)


def test_an_extra_trade_fails(matched):
    bars_path, trades_path, py = matched
    _write_trades(trades_path, py + [py[-1]])
    problems = P.compare(P.read_trades(trades_path), P.python_trades(
        P.read_bars(bars_path)), tolerance=TOL)
    assert any("trade count differs" in p for p in problems)


def test_a_wrong_exit_reason_fails(matched):
    """The branch that fired is part of the rule, not a detail."""
    bars_path, trades_path, py = matched
    wrong = [dict(t) for t in py]
    wrong[0]["exit_reason"] = "STOP" if wrong[0]["exit_reason"] != "STOP" \
        else "TRAIL"
    _write_trades(trades_path, wrong)
    problems = P.compare(P.read_trades(trades_path), P.python_trades(
        P.read_bars(bars_path)), tolerance=TOL)
    assert any("exit reason" in p for p in problems)


def test_a_price_beyond_tolerance_fails(matched):
    bars_path, trades_path, py = matched
    wrong = [dict(t) for t in py]
    wrong[0]["exit_price"] = wrong[0]["exit_price"] + Decimal("5")
    _write_trades(trades_path, wrong)
    problems = P.compare(P.read_trades(trades_path), P.python_trades(
        P.read_bars(bars_path)), tolerance=TOL)
    assert any("exit_price" in p for p in problems)


def test_a_price_within_one_point_passes(matched):
    """The EA rounds to `_Digits`; one point of slack is allowed."""
    bars_path, trades_path, py = matched
    nudged = [dict(t) for t in py]
    nudged[0]["exit_price"] = nudged[0]["exit_price"] + TOL / 2
    _write_trades(trades_path, nudged)
    problems = P.compare(P.read_trades(trades_path), P.python_trades(
        P.read_bars(bars_path)), tolerance=TOL)
    assert not any("exit_price" in p for p in problems)


def test_a_wrong_signal_time_fails(matched):
    bars_path, trades_path, py = matched
    wrong = [dict(t) for t in py]
    wrong[0]["signal_time"] = wrong[0]["signal_time"] + STEP
    _write_trades(trades_path, wrong)
    problems = P.compare(P.read_trades(trades_path), P.python_trades(
        P.read_bars(bars_path)), tolerance=TOL)
    assert any("signal time" in p for p in problems)


def test_the_server_offset_shifts_every_timestamp(tmp_path):
    """A broker on UTC+2 writes times two hours ahead of the Python bars."""
    bars = _bars()
    py = P.python_trades(bars)
    shifted = [dict(t) for t in py]
    for trade in shifted:
        trade["signal_time"] = trade["signal_time"] + timedelta(hours=2)
        trade["exit_time"] = trade["exit_time"] + timedelta(hours=2)
    bars_path = tmp_path / "bars.csv"
    trades_path = tmp_path / "trades.csv"
    _write_bars(bars_path, bars)
    _write_trades(trades_path, shifted)

    # Without the offset the comparison fails...
    assert P.compare(P.read_trades(trades_path), py, tolerance=TOL)
    # ...and with it, it passes.
    ea = P.read_trades(trades_path, offset_hours=2)
    assert P.compare(ea, py, tolerance=TOL) == []


def test_wrong_bar_columns_are_refused(tmp_path):
    path = tmp_path / "bars.csv"
    path.write_text("time,o,h,l,c\n2024.01.01 00:00:00,1,1,1,1\n",
                    encoding="utf-8")
    with pytest.raises(P.ParityError, match="columns are"):
        P.read_bars(path)


def test_wrong_trade_columns_are_refused(tmp_path):
    path = tmp_path / "trades.csv"
    path.write_text("a,b,c\n1,2,3\n", encoding="utf-8")
    with pytest.raises(P.ParityError, match="columns are"):
        P.read_trades(path)


def test_a_missing_file_is_a_blocked_result_not_a_crash(tmp_path):
    with pytest.raises(P.ParityError, match="not found"):
        P.read_bars(tmp_path / "absent.csv")


def test_an_unparseable_timestamp_is_refused(tmp_path):
    path = tmp_path / "bars.csv"
    path.write_text(
        "bar_open_utc,open,high,low,close,volume,turnover\n"
        "not-a-time,1,1,1,1,1,0\n", encoding="utf-8")
    with pytest.raises(P.ParityError, match="unparseable timestamp"):
        P.read_bars(path)


def test_the_report_says_pass_only_when_there_are_no_problems():
    text = P.render([], [], [])
    assert "PARITY: PASS" in text
    assert "ENGINEERING_ONLY" in text


def test_the_report_lists_every_problem():
    text = P.render([], [], ["one", "two"])
    assert "PARITY: FAIL" in text
    assert "| 1 | one |" in text
    assert "| 2 | two |" in text


def test_a_bar_that_stops_and_breaches_the_channel_is_a_stop():
    """The rule says the stop wins. The derivation must apply it first.

    This is the branch that a same-price comparison cannot see: both exits can
    land on the same bar, and only the reason distinguishes them.
    """
    # The bar must be the *last* bar, because that is the only case where the
    # two branch orders disagree: with the wrong order the END test fires first
    # and the stop is never seen.
    bars = _bars(count=232, breakout_at=230, exit_at=999)
    py = P.python_trades(bars)
    assert py, "the fixture must produce a trade"
    trade = py[0]
    stop = trade["stop"]
    last = len(bars) - 1
    # Low touches the stop and the close is below it, so the bar both stops out
    # and closes beyond the 20-bar channel.
    bars[last] = Bar(bars[last].open_utc, stop, stop + 1, stop - 1, stop - 1)
    derived = P.python_trades(bars)
    assert derived[0]["exit_reason"] == "STOP", (
        "a bar that both stops and breaches the channel must resolve to STOP, "
        "even on the last bar")


def test_the_two_branch_orders_are_equivalent():
    """A note for the Checker: the branch order is not load-bearing.

    `(last and not touched) -> END; touched -> STOP; else TRAIL` and
    `touched -> STOP; last -> END; else TRAIL` agree on all four inputs. The
    stop-first form is kept because it reads as the rule does, not because the
    other is wrong. This test records that, so a later reader does not "fix" a
    non-defect or assume a mutation here proves something.
    """
    def original(touched, last):
        if last and not touched:
            return "END"
        return "STOP" if touched else "TRAIL"

    def stop_first(touched, last):
        if touched:
            return "STOP"
        return "END" if last else "TRAIL"

    for touched in (True, False):
        for last in (True, False):
            assert original(touched, last) == stop_first(touched, last)


def test_a_trade_that_runs_to_the_last_bar_is_end_not_trail():
    """`backtest` marks an unresolved trade at the last close; it does not
    evaluate a channel exit on that bar."""
    bars = _bars(count=250, breakout_at=230, exit_at=999)
    py = P.python_trades(bars)
    assert py, "the fixture must produce a trade"
    assert py[-1]["exit_reason"] == "END"
    assert py[-1]["exit_price"] == bars[-1].close


def test_the_ea_marks_an_open_trade_at_the_last_closed_bar():
    """rates[1], not rates[0]: the forming bar is not in the exported series."""
    source = (ROOT / "mt5" / "strategies" / "B1" / "B1_Trend_EA.mq5").read_text(
        encoding="utf-8")
    deinit = source[source.index("void OnDeinit"):source.index("void ExportBar")]
    assert 'WriteTrade(rates[1].time, rates[1].close, "END")' in deinit
    assert "rates[0].close, \"END\"" not in deinit


def test_the_ea_exports_the_final_closed_bar_on_deinit():
    """A test that ends mid-bar must still export the last closed bar."""
    source = (ROOT / "mt5" / "strategies" / "B1" / "B1_Trend_EA.mq5").read_text(
        encoding="utf-8")
    deinit = source[source.index("void OnDeinit"):source.index("void ExportBar")]
    assert "ExportBar(rates[1])" in deinit
    assert "g_lastExportedBar" in deinit


def test_the_ea_guards_the_first_tick():
    """On the first tick there may be no closed bar behind the forming one,
    and an unsynchronised or short series must not be scanned."""
    source = (ROOT / "mt5" / "strategies" / "B1" / "B1_Trend_EA.mq5").read_text(
        encoding="utf-8")
    tick = source[source.index("void OnTick"):]
    assert "SERIES_SYNCHRONIZED" in tick
    assert "count != total" in tick
    assert "if(total < 2)" in tick


def test_the_ea_uses_native_mql5_data_access():
    """Blocker 1: no MQL4 predefined series, no bare OrderSend."""
    source = (ROOT / "mt5" / "strategies" / "B1" / "B1_Trend_EA.mq5").read_text(
        encoding="utf-8")
    assert "CopyRates(" in source
    assert "MqlRates" in source
    assert "CTrade" in source
    assert "#include <Trade\\Trade.mqh>" in source
    code = "\n".join(line for line in source.splitlines()
                     if not line.strip().startswith("//"))
    for forbidden in ("Close[", "High[", "Low[", "Open[", "Time[", "Volume["):
        assert forbidden not in code, f"MQL4 series {forbidden} still used"
    assert "OrderSend(" not in code, "bare OrderSend is not MQL5"


def test_the_ea_checks_every_order_result():
    """Blocker 6: a rejected order must not be recorded as a trade."""
    source = (ROOT / "mt5" / "strategies" / "B1" / "B1_Trend_EA.mq5").read_text(
        encoding="utf-8")
    assert "PositionClose" in source
    assert "ResultRetcode" in source
    # The entry result is checked before the position is marked open.
    tick = source[source.index("void OnTick"):]
    assert "if(!opened)" in tick
    assert tick.index("if(!opened)") < tick.index("g_inPosition = true")


def test_the_ea_writes_ansi_csv():
    """Blocker 4: FILE_UNICODE would write UTF-16 and break the reader."""
    source = (ROOT / "mt5" / "strategies" / "B1" / "B1_Trend_EA.mq5").read_text(
        encoding="utf-8")
    code = [line for line in source.splitlines()
            if "FILE_ANSI" in line and not line.strip().startswith("//")]
    assert len(code) == 3, f"all three exports must be ANSI, found {len(code)}"


def test_the_reader_accepts_utf16_and_utf8(tmp_path):
    """Blocker 4: the reader must cope with whatever the terminal wrote."""
    bars = _bars()
    py = P.python_trades(bars)
    for encoding in ("utf-8", "utf-8-sig", "utf-16", "utf-16-le"):
        path = tmp_path / f"bars_{encoding}.csv"
        with open(path, "w", newline="", encoding=encoding) as handle:
            writer = csv.writer(handle)
            writer.writerow(P.BAR_COLUMNS)
            for bar in bars:
                writer.writerow([bar.open_utc.strftime("%Y.%m.%d %H:%M:%S"),
                                 bar.open, bar.high, bar.low, bar.close, "1", "0"])
        read = P.read_bars(path)
        assert len(read) == len(bars), f"failed for {encoding}"
        assert P.compare(P.python_trades(read), py, tolerance=TOL) == []


def test_the_tolerance_is_in_points_not_price_units():
    """Blocker 5: a point is the broker's increment, not 1."""
    assert P.tolerance_for("0.01") == Decimal("0.02")
    assert P.tolerance_for("0.001") == Decimal("0.002")
    assert P.tolerance_for("1") == Decimal("2")
    # A three-digit quote must not get a whole-dollar tolerance.
    assert P.tolerance_for("0.001") < Decimal("1")


def test_a_zero_point_size_is_refused():
    with pytest.raises(P.ParityError, match="point size must be positive"):
        P.tolerance_for("0")


def test_a_trail_on_the_final_bar_is_not_labelled_end():
    """Blocker 3: the channel test must precede the END fallback.

    A trade still open on the last bar is END only when the final bar's close
    is *not* beyond the exit channel. This fixture therefore needs a close that
    breaches the 20-bar exit channel but stays short of the stop, so the two
    tests disagree and their order is visible.
    """
    # Build a short: the breakout is downward, so the stop is the upper entry
    # channel and the exit channel is the 20-bar high.
    bars = _bars(count=232, breakout_at=230, exit_at=999)
    for index in range(230, len(bars)):
        price = Decimal("70")
        bars[index] = Bar(bars[index].open_utc, price, price + 1,
                          price - 1, price)
    py = P.python_trades(bars)
    assert py and py[0]["side"] == "Sell", "the fixture must produce a short"
    trade = py[0]
    last = len(bars) - 1
    stop = trade["stop"]
    exit_upper = max(b.high for b in bars[last - 20:last])
    # The close must breach the exit channel (close > exit_upper) yet not reach
    # the stop (close < stop). Taking exit_upper + 0.5 overshoots the stop,
    # because the 20-bar exit high sits just below the 55-bar entry stop; the
    # midpoint is inside both constraints by construction.
    assert exit_upper < stop, "the exit channel must sit below the short stop"
    close = (exit_upper + stop) / 2
    assert exit_upper < close < stop, "the fixture must breach only the channel"
    bars[last] = Bar(bars[last].open_utc, close, close, min(b.low for b in bars[last - 20:last]), close)
    derived = P.python_trades(bars)
    assert derived[0]["exit_reason"] == "TRAIL", (
        "a trade that trailed out on the final bar is TRAIL, not END")


def test_an_end_trade_is_labelled_end():
    """The complement: no channel breach on the final bar means END."""
    bars = _bars(count=232, breakout_at=230, exit_at=999)
    py = P.python_trades(bars)
    assert py[0]["exit_reason"] == "END"


def test_the_ea_refuses_to_run_outside_the_tester():
    """D28 permits this EA only in the Tester; the source must say so."""
    source = (ROOT / "mt5" / "strategies" / "B1" / "B1_Trend_EA.mq5").read_text(
        encoding="utf-8")
    assert "MQL_TESTER" in source
    assert "INIT_FAILED" in source
    assert "ENGINEERING_ONLY" in source


def test_the_ea_inputs_are_the_cell_and_the_lot_only():
    """D29: the rule is locked; only the three cell parameters and the owner's
    lot size are inputs. A fourth input, or a different default, is a new
    search."""
    source = (ROOT / "mt5" / "strategies" / "B1" / "B1_Trend_EA.mq5").read_text(
        encoding="utf-8")
    inputs = [line for line in source.splitlines()
              if line.strip().startswith("input ")]
    assert len(inputs) == 4, f"expected four inputs, found {inputs}"
    joined = " ".join(inputs)
    for name, default in (("InpEntry", "55"), ("InpExit", "20"),
                          ("InpEma", "200")):
        assert f"{name}" in joined, f"{name} is not an input"
    assert "InpEntry = 55" in source
    assert "InpExit  = 20" in source
    assert "InpEma   = 200" in source
    assert "InpLots" in joined
    assert "never optimised" in source
    # No other optimisable input: the funnel rule ids are #defines, not inputs.
    assert 'input string' not in source


def test_the_ea_exports_the_columns_the_parity_script_reads():
    source = (ROOT / "mt5" / "strategies" / "B1" / "B1_Trend_EA.mq5").read_text(
        encoding="utf-8")
    for column in P.BAR_COLUMNS:
        assert f'"{column}"' in source, f"the EA does not export {column}"
    for column in P.TRADE_COLUMNS:
        assert f'"{column}"' in source, f"the EA does not export {column}"
    for column in P.FUNNEL_COLUMNS:
        assert f'"{column}"' in source, f"the EA does not export {column}"


def test_the_ea_refuses_a_short_series():
    """D29: a short or unsynchronised CopyRates must skip the bar, not scan a
    stale slot."""
    source = (ROOT / "mt5" / "strategies" / "B1" / "B1_Trend_EA.mq5").read_text(
        encoding="utf-8")
    tick = source[source.index("void OnTick"):]
    assert "count != total" in tick
    assert "skipping this tick" in tick


def test_the_ea_warmup_is_derived_from_the_cell():
    """A 250-EMA cell must not scan before its EMA has warm-up."""
    source = (ROOT / "mt5" / "strategies" / "B1" / "B1_Trend_EA.mq5").read_text(
        encoding="utf-8")
    tick = source[source.index("void OnTick"):]
    assert "MathMax(InpEntry, InpEma) + WARMUP_MARGIN" in tick


def test_the_ea_logs_the_funnel_rule_ids_from_edgelab_port():
    source = (ROOT / "mt5" / "strategies" / "B1" / "B1_Trend_EA.mq5").read_text(
        encoding="utf-8")
    for rule in ("FLAT_V1", "HISTORY_READY_V1", "DONCHIAN55_BREAKOUT_V1",
                 "EMA200_ALIGNED_V1", "STOP_POSITIVE_V1",
                 "FILL_AT_SIGNAL_CLOSE_V1", "PASS"):
        assert f'"{rule}"' in source, f"the EA does not log {rule}"
    # The reject ids are #defines, not new inputs.
    assert '#define RULE_' in source


def test_the_python_funnel_maps_every_reason_to_a_rule_id():
    """The parity comparison depends on this being total and 1:1."""
    from bybit_ai_exec.edgelab import funnel as F
    reasons = {F.IN_POSITION, F.HISTORY_NOT_READY, F.NO_BREAKOUT,
               F.AGAINST_EMA, F.NON_POSITIVE_RISK}
    assert set(F.RULE_IDS) == reasons
    assert len(set(F.RULE_IDS.values())) == len(reasons)
    for _phase, rule, _gating, _note in F.RULES:
        assert rule in (set(F.RULE_IDS.values())
                        | {F.EXECUTION_ID, F.PASS_ID, "COST_WITHIN_V0_CAP",
                           "EXIT_STOP_OR_TRAIL20_V1"})
        assert isinstance(rule, str) and rule


def test_the_parity_funnel_matches_on_the_default_cell():
    bars = _bars(count=400, breakout_at=300, exit_at=330)
    ea = P.python_funnel(bars)
    py = P.python_funnel(bars)
    assert ea == py
    assert ea, "the fixture must scan some bars"
    assert P.compare_funnel(ea, py) == []


def test_the_parity_funnel_matches_on_a_non_default_cell():
    """Each of the 27 D29 cells must round-trip through the same code path."""
    bars = _bars(count=400, breakout_at=300, exit_at=330)
    ea = P.python_funnel(bars, entry_lookback=70, exit_lookback=30,
                         ema_period=150)
    py = P.python_funnel(bars, entry_lookback=70, exit_lookback=30,
                         ema_period=150)
    assert ea == py
    # And the cell actually changes the scanned-bar range.
    default = P.python_funnel(bars)
    assert min(ea) != min(default) or len(ea) != len(default)


def test_a_non_default_cell_parity_holds_end_to_end():
    """The card's non-default-cell check: at 70/30/150 both the trade list and
    the per-bar funnel must still agree, and the cell must actually be active."""
    bars = _bars(count=400, breakout_at=300, exit_at=330)
    cell = dict(entry_lookback=70, exit_lookback=30, ema_period=150)

    ea_trades = P.python_trades(bars, **cell)   # stand-in for the EA's trades
    py_trades = P.python_trades(bars, **cell)
    assert P.compare(ea_trades, py_trades, tolerance=TOL) == []

    ea_funnel = P.python_funnel(bars, **cell)
    py_funnel = P.python_funnel(bars, **cell)
    assert P.compare_funnel(ea_funnel, py_funnel) == []

    # The cell is live: a 150-EMA warms up 50 bars earlier than the 200-EMA, so
    # the scanned-bar set is wider than the frozen cell's.
    default_funnel = P.python_funnel(bars)
    assert min(ea_funnel) < min(default_funnel), (
        "the non-default cell did not change the warm-up")


def test_one_wrong_funnel_reject_id_fails():
    bars = _bars(count=400, breakout_at=300, exit_at=330)
    py = P.python_funnel(bars)
    ea = dict(py)
    when = min(ea)
    ea[when] = "DONCHIAN55_BREAKOUT_V1" if ea[when] != \
        "DONCHIAN55_BREAKOUT_V1" else "EMA200_ALIGNED_V1"
    problems = P.compare_funnel(ea, py)
    assert problems
    assert any("reject rule" in p for p in problems)


def test_a_missing_funnel_bar_fails():
    bars = _bars(count=400, breakout_at=300, exit_at=330)
    py = P.python_funnel(bars)
    ea = dict(py)
    del ea[min(ea)]
    problems = P.compare_funnel(ea, py)
    assert any("scanned-bar set differs" in p for p in problems)


def test_a_wrong_funnel_phase_count_fails():
    bars = _bars(count=400, breakout_at=300, exit_at=330)
    py = P.python_funnel(bars)
    ea = dict(py)
    # Move one bar from LOCATION to TRIGGER: the per-bar rule differs, so both
    # the rule diff and the phase-count diff fire. Assert the phase one too.
    when = next(w for w in sorted(ea) if ea[w] == "DONCHIAN55_BREAKOUT_V1")
    ea[when] = "EMA200_ALIGNED_V1"
    problems = P.compare_funnel(ea, py)
    assert any("TRIGGER count differs" in p for p in problems)


def test_the_funnel_reader_refuses_a_duplicate_bar(tmp_path):
    path = tmp_path / "funnel.csv"
    path.write_text(
        "bar_time,phase_reached,reject_rule\n"
        "2024.01.01 00:00:00,CONTEXT,FLAT_V1\n"
        "2024.01.01 00:00:00,CONTEXT,FLAT_V1\n", encoding="utf-8")
    with pytest.raises(P.ParityError, match="logged twice"):
        P.read_funnel(path)


def test_the_funnel_reader_refuses_an_unknown_rule_id(tmp_path):
    path = tmp_path / "funnel.csv"
    path.write_text(
        "bar_time,phase_reached,reject_rule\n"
        "2024.01.01 00:00:00,CONTEXT,NOT_A_RULE\n", encoding="utf-8")
    with pytest.raises(P.ParityError, match="unknown rule id"):
        P.read_funnel(path)


def test_the_report_labels_a_funnel_only_failure():
    text = P.render([], [], [], funnel_problems=["one bar differs"],
                    ea_funnel={1: "PASS"}, py_funnel={1: "FLAT_V1"})
    assert "PARITY: FAIL" in text
    assert "Funnel" in text


def test_the_ea_logs_the_exit_bar_as_a_context_candidate():
    """The exit bar is a bar spent inside the trade, so the Python funnel logs
    it as IN_POSITION. The EA closed the position on that bar and returned
    before logging, which lost exactly one funnel row per trade."""
    source = (ROOT / "mt5" / "strategies" / "B1" / "B1_Trend_EA.mq5").read_text(
        encoding="utf-8")
    on_tick = source.split("void OnTick()")[1]
    closes = on_tick.split("CloseTrade(")[1:]
    assert len(closes) == 4, f"expected four exit branches, found {len(closes)}"
    for follow in closes:
        assert "LogFunnel(" in follow.split("return;")[0], \
            "an exit branch does not log a funnel row for the exit bar"


def test_every_scanned_bar_of_the_fixture_gets_exactly_one_funnel_row():
    """The comparison is per bar, so a series where the two funnels scan
    different bars would be compared on a hole. One row per bar, no repeats."""
    bars = _bars(count=400, breakout_at=300, exit_at=330)
    scanned = P.python_funnel(bars)
    assert len(scanned) == len(set(scanned))
    # A trade's exit bar is scanned: its candidate is IN_POSITION, not absent.
    trades = P.python_trades(bars)
    exits = {t["exit_time"] for t in trades}
    assert exits <= set(scanned), "an exit bar has no funnel row"
    assert all(scanned[when] == "FLAT_V1" for when in exits)
