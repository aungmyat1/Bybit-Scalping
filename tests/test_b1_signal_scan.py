"""The B1 forward scanner: closed bars only, fail closed, and the same strategy
the backtest measured."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import b1_signal_scan as scan  # noqa: E402
from bybit_ai_exec import signal_log  # noqa: E402
from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.spec import canonical, digest  # noqa: E402

T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
SPAN = timedelta(hours=4)
FREEZE = T0 - timedelta(hours=1)
RT = round_trip_cost(entry_is_maker=True, exit_is_maker=True)


def _spec_payload(freeze=FREEZE.strftime("%Y-%m-%dT%H:%M:%SZ")):
    payload = {
        "schema_version": 1, "spec_id": "test-b1", "strategy": "trend_following",
        "category": "linear", "symbol": "BTCUSDT", "timeframe": "240",
        "params": {"entry_lookback": 55, "exit_lookback": 20, "ema_period": 200},
        "cost": {"min_stop_frac": "0.01", "max_cost_r": "0.5",
                 "entry_is_maker": True, "exit_is_maker": True},
        "windows": [{"name": "forward"}],
    }
    if freeze is not None:
        payload["freeze_utc"] = freeze
    return payload


def _write_spec(tmp_path, payload=None, name="spec"):
    payload = payload or _spec_payload()
    path = tmp_path / f"{name}.json"
    path.write_bytes(canonical(payload))
    path.with_suffix(".sha256").write_text(digest(payload) + "\n", encoding="ascii")
    return path


def _bar(i, o, h, l, c):
    return (T0 + i * SPAN, o, h, l, c)


def _flat(n):
    return [_bar(i, 100, 101, 99, 100) for i in range(n)]


def _write_bars(tmp_path, rows, name="bars.csv"):
    path = tmp_path / name
    with open(path, "w", newline="", encoding="utf-8") as handle:
        handle.write("bar_open_utc,open,high,low,close,volume,turnover\n")
        for stamp, o, h, l, c in rows:
            handle.write(f"{stamp:%Y-%m-%dT%H:%M:%SZ},{o},{h},{l},{c},1,1\n")
    return path


def _now_after(rows):
    """One minute after the last bar in `rows` closed."""
    return rows[-1][0] + SPAN + timedelta(minutes=1)


# Breakout at index 220 on a flat series: close 105 over a 101 channel, stop 99.
BREAKOUT = _bar(220, 100, 106, 100, 105)
STOP_BAR = _bar(222, 99.5, 100, 98, 99.5)


def _series(bar221):
    rows = _flat(220) + [BREAKOUT, bar221, STOP_BAR]
    return rows


def _events(log, event):
    return [r for r in signal_log.read_all(log) if r["event"] == event]


def _run(tmp_path, rows, now=None, spec=None, log=None):
    bars = _write_bars(tmp_path, rows)
    log = log or tmp_path / "var" / "log.jsonl"
    spec = spec or _write_spec(tmp_path)
    code = scan.run_scan(bars, spec, log, now or _now_after(rows),
                         out=lambda *_: None)
    return code, log


# --- strategy behaviour on hand-built bars -----------------------------------

def test_known_breakout_gives_one_signal_and_the_hand_calculated_outcome(tmp_path):
    rows = _series(_bar(221, 105, 107, 104, 106))
    code, log = _run(tmp_path, rows)
    assert code == 0
    signals = _events(log, signal_log.SIGNAL)
    assert len(signals) == 1
    p = signals[0]["payload"]
    assert p["bar_open_utc"] == scan._iso(BREAKOUT[0])
    assert (p["side"], p["reference_entry"], p["stop"], p["stop_distance"]) == \
        ("Buy", "105", "99", "6")
    assert p["variants"] == ["B1-C", "B1-L"] and p["cost_model"] == "costs-v1"
    # Cost in R by hand: round-trip cost fraction * entry / stop distance.
    assert Decimal(p["round_trip_cost_r"]) == RT * Decimal(105) / Decimal(6)
    assert len(p["price_source"]["sha256"]) == 64
    assert p["spec_sha256"] == digest(_spec_payload())

    outcomes = {o["payload"]["variant"]: o["payload"]
                for o in _events(log, signal_log.OUTCOME)}
    c = outcomes["B1-C"]
    # Stopped at 99 on bar 222: move -6 on risk 6 = -1R gross, minus the cost.
    expected = Decimal(-1) - RT * Decimal(105) / Decimal(6)
    assert (c["exit_reason"], c["exit_price"], c["bars_held"]) == ("STOP", "99", 2)
    assert Decimal(c["gross_r"]) == -1
    assert Decimal(c["net_r"]) == expected
    # Bar 221 trades from 104 to 107, through 105: the limit fills.
    assert outcomes["B1-L"]["status"] == "FILLED"
    assert Decimal(outcomes["B1-L"]["net_r"]) == expected
    # One heartbeat per closed bar scanned, signal flag only on the breakout.
    beats = _events(log, signal_log.SCAN_HEARTBEAT)
    assert len(beats) == len(rows)
    flagged = [b["payload"] for b in beats if b["payload"]["signal"]]
    assert [f["bar_open_utc"] for f in flagged] == [scan._iso(BREAKOUT[0])]
    assert {b["payload"]["reason_code"] for b in beats} == {
        "WARMUP", "NO_BREAKOUT", "SIGNAL"}
    assert signal_log.verify_chain(log)[0]


def test_limit_that_the_next_bar_never_trades_through_is_missed(tmp_path):
    # Bar 221 gaps above 105 and never trades back: low 106 > limit 105.
    rows = _series(_bar(221, 107, 108, 106, 106))
    _code, log = _run(tmp_path, rows)
    outcomes = {o["payload"]["variant"]: o["payload"]
                for o in _events(log, signal_log.OUTCOME)}
    expected = Decimal(-1) - RT * Decimal(105) / Decimal(6)
    assert outcomes["B1-L"]["status"] == "MISSED"
    assert outcomes["B1-L"]["touch_only"] is False      # price simply not reached
    assert outcomes["B1-L"]["net_r"] is None
    assert Decimal(outcomes["B1-L"]["hypothetical_net_r"]) == expected
    assert outcomes["B1-C"]["status"] == "CLOSED"       # close-entry is unaffected


def test_a_bar_that_only_touches_the_limit_is_missed(tmp_path):
    rows = _series(_bar(221, 105, 107, 105, 106))        # low == limit: touch only
    _code, log = _run(tmp_path, rows)
    status = {o["payload"]["variant"]: o["payload"]["status"]
              for o in _events(log, signal_log.OUTCOME)}
    assert status["B1-L"] == "MISSED"


def test_signal_then_outcome_arrives_in_a_later_run_without_duplicates(tmp_path):
    rows = _series(_bar(221, 105, 107, 104, 106))
    bars_path = tmp_path / "bars.csv"
    log = tmp_path / "var" / "log.jsonl"
    spec = _write_spec(tmp_path)
    # Run 1: data ends at bar 221; the trade is still open.
    early = rows[:222]
    _write_bars(tmp_path, early)
    assert scan.run_scan(bars_path, spec, log, _now_after(early),
                         out=lambda *_: None) == 0
    assert len(_events(log, signal_log.SIGNAL)) == 1
    assert _events(log, signal_log.OUTCOME) == []
    # Run 2: the stop bar has closed.
    _write_bars(tmp_path, rows)
    assert scan.run_scan(bars_path, spec, log, _now_after(rows),
                         out=lambda *_: None) == 0
    assert len(_events(log, signal_log.OUTCOME)) == 2
    assert len(_events(log, signal_log.SIGNAL)) == 1
    assert len(_events(log, signal_log.SCAN_HEARTBEAT)) == len(rows)
    # Run 3: nothing new, nothing written.
    before = log.read_bytes()
    assert scan.run_scan(bars_path, spec, log, _now_after(rows),
                         out=lambda *_: None) == 0
    assert log.read_bytes() == before


def test_open_bar_is_never_scanned(tmp_path):
    rows = _series(_bar(221, 105, 107, 104, 106)) + [_bar(223, 99, 150, 99, 140)]
    now = rows[-1][0] + timedelta(hours=1)               # bar 223 still forming
    code, log = _run(tmp_path, rows, now=now)
    assert code == 0
    opens = {b["payload"]["bar_open_utc"]
             for b in _events(log, signal_log.SCAN_HEARTBEAT)}
    assert scan._iso(rows[-1][0]) not in opens
    assert len(opens) == len(rows) - 1
    # Its 140 close would have been a breakout signal had it been scanned.
    assert len(_events(log, signal_log.SIGNAL)) == 1


def test_bars_before_the_forward_start_are_not_scanned(tmp_path):
    rows = _series(_bar(221, 105, 107, 104, 106))
    spec = _write_spec(tmp_path, _spec_payload(scan._iso(rows[219][0])))
    code, log = _run(tmp_path, rows, spec=spec)
    assert code == 0
    opens = [b["payload"]["bar_open_utc"]
             for b in _events(log, signal_log.SCAN_HEARTBEAT)]
    assert opens[0] == scan._iso(rows[220][0])        # first bar opening after freeze
    assert len(opens) == 3


# --- fail closed --------------------------------------------------------------

def test_stale_feed_logs_blocked_exits_nonzero_and_does_not_repeat(tmp_path):
    rows = _series(_bar(221, 105, 107, 104, 106))
    now = _now_after(rows) + timedelta(hours=8)          # two bars should exist
    code, log = _run(tmp_path, rows, now=now)
    assert code == scan.EXIT_STALE
    blocked = _events(log, signal_log.BLOCKED)
    assert len(blocked) == 1 and blocked[0]["payload"]["reason_code"] == "STALE_FEED"
    # The bars that did exist were still scanned.
    assert len(_events(log, signal_log.SCAN_HEARTBEAT)) == len(rows)
    bars_path = tmp_path / "bars.csv"
    assert scan.run_scan(bars_path, _write_spec(tmp_path), log, now,
                         out=lambda *_: None) == scan.EXIT_STALE
    assert len(_events(log, signal_log.BLOCKED)) == 1      # same condition, one record


def test_spec_pin_mismatch_refuses_and_scans_nothing(tmp_path):
    rows = _series(_bar(221, 105, 107, 104, 106))
    spec = _write_spec(tmp_path)
    changed = _spec_payload()
    changed["params"]["entry_lookback"] = 40            # edited after it was pinned
    spec.write_bytes(canonical(changed))
    code, log = _run(tmp_path, rows, spec=spec)
    assert code == scan.EXIT_BLOCKED
    assert [e["payload"]["reason_code"] for e in _events(log, signal_log.BLOCKED)] \
        == ["SPEC_REFUSED"]
    assert _events(log, signal_log.SCAN_HEARTBEAT) == []
    assert _events(log, signal_log.SIGNAL) == []


def test_missing_spec_or_pin_refuses(tmp_path):
    rows = _flat(230)
    code, log = _run(tmp_path, rows, spec=tmp_path / "absent.json")
    assert code == scan.EXIT_BLOCKED
    spec = _write_spec(tmp_path)
    spec.with_suffix(".sha256").unlink()
    code, log = _run(tmp_path, rows, spec=spec, log=tmp_path / "var" / "b.jsonl")
    assert code == scan.EXIT_BLOCKED
    assert _events(log, signal_log.SCAN_HEARTBEAT) == []


def test_spec_without_freeze_utc_logs_blocked_and_scans_nothing(tmp_path):
    rows = _series(_bar(221, 105, 107, 104, 106))
    spec = _write_spec(tmp_path, _spec_payload(freeze=None))
    code, log = _run(tmp_path, rows, spec=spec)
    assert code == scan.EXIT_BLOCKED
    blocked = _events(log, signal_log.BLOCKED)
    assert [b["payload"]["reason_code"] for b in blocked] == ["NO_FREEZE_UTC"]
    assert _events(log, signal_log.SCAN_HEARTBEAT) == []


def test_missing_bars_file_and_gapped_bars_are_blocked(tmp_path):
    spec = _write_spec(tmp_path)
    log = tmp_path / "var" / "log.jsonl"
    code = scan.run_scan(tmp_path / "nope.csv", spec, log,
                         T0 + timedelta(days=100), out=lambda *_: None)
    assert code == scan.EXIT_BLOCKED
    rows = _flat(230)
    del rows[100]                                        # one missing bar
    code, log2 = _run(tmp_path, rows, log=tmp_path / "var" / "gap.jsonl")
    assert code == scan.EXIT_BLOCKED
    assert _events(log2, signal_log.BLOCKED)[0]["payload"]["reason_code"] \
        == "BAR_GAP_OR_DUPLICATE"
    assert _events(log2, signal_log.SCAN_HEARTBEAT) == []


def test_broken_chain_stops_the_scan_and_writes_nothing(tmp_path):
    rows = _series(_bar(221, 105, 107, 104, 106))
    code, log = _run(tmp_path, rows)
    assert code == 0
    lines = log.read_bytes().split(b"\n")[:-1]
    del lines[5]
    log.write_bytes(b"\n".join(lines) + b"\n")
    before = log.read_bytes()
    code, _ = _run(tmp_path, rows, log=log)
    assert code == scan.EXIT_CHAIN
    assert log.read_bytes() == before


# --- report ---------------------------------------------------------------------

def test_report_counts_chain_and_gap_days(tmp_path):
    log = tmp_path / "log.jsonl"
    now = datetime(2026, 1, 3, 12, tzinfo=timezone.utc)
    day = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for k in range(18):                                  # three days of bars...
        if k == 8:
            continue                                     # ...with one missed
        signal_log.append(log, signal_log.SCAN_HEARTBEAT, {
            "bar_open_utc": scan._iso(day + k * SPAN), "signal": False,
            "reason_code": "NO_BREAKOUT"}, now=now)
    text, code = scan.build_report(log, now)
    assert code == 0
    assert "Chain: OK" in text and "SCAN_HEARTBEAT=17" in text
    assert "2026-01-02 (5/6)" in text
    assert "2026-01-01" not in text.split("fewer heartbeats than bars:")[1]
    lines = log.read_bytes().split(b"\n")[:-1]
    del lines[2]
    log.write_bytes(b"\n".join(lines) + b"\n")
    text, code = scan.build_report(log, now)
    assert code == scan.EXIT_CHAIN and "BROKEN at seq 3" in text


def test_report_on_a_scanned_log_and_cli_entrypoint(tmp_path, capsys):
    rows = _series(_bar(221, 105, 107, 104, 106))
    _code, log = _run(tmp_path, rows)
    assert scan.main(["--spec", str(tmp_path / "spec.json"), "--report",
                      "--log", str(log), "--now",
                      scan._iso(_now_after(rows))]) == 0
    text = capsys.readouterr().out
    assert "SIGNAL=1" in text and "OUTCOME=2" in text and "B1-C resolved: 1" in text


# --- the forward machinery measures the same strategy as the backtest ----------

def test_scanner_reproduces_the_backtest_trade_list_on_real_bars(tmp_path):
    from backtest_trend import backtest
    from stop_distribution import load_bars

    data = ROOT / "data" / "BTCUSDT_240m_bars.csv"
    bars = load_bars(data)
    reference = backtest(bars, rt_cost=RT)
    assert len(reference) == 149

    freeze = scan._iso(bars[0].open_utc - timedelta(minutes=1))
    spec = _write_spec(tmp_path, _spec_payload(freeze))
    log = tmp_path / "var" / "log.jsonl"
    now = bars[-1].open_utc + SPAN + timedelta(minutes=1)
    assert scan.run_scan(data, spec, log, now, out=lambda *_: None) == 0

    index_of = {scan._iso(b.open_utc): i for i, b in enumerate(bars)}
    records = signal_log.read_all(log)
    outcomes = {r["payload"]["signal_seq"]: r["payload"] for r in records
                if r["event"] == signal_log.OUTCOME
                and r["payload"]["variant"] == "B1-C"}
    # One position at a time, as the backtest takes them: a signal is a trade
    # only if it comes after the previous trade's exit bar, and the final bar is
    # never an entry.
    mine, last_exit = [], -1
    for rec in records:
        if rec["event"] != signal_log.SIGNAL:
            continue
        i = index_of[rec["payload"]["bar_open_utc"]]
        if i <= last_exit or i >= len(bars) - 1:
            continue
        outcome = outcomes.get(rec["seq"])
        if outcome is None:                      # still open at the end of the data
            mine.append((rec["payload"]["bar_open_utc"], None))
            last_exit = len(bars)
        else:
            mine.append((rec["payload"]["bar_open_utc"], Decimal(outcome["net_r"])))
            last_exit = index_of[outcome["exit_bar_open_utc"]]

    # The summariser derives the same list from the log alone, and the flags the
    # scanner wrote at logging time are the same decision.
    derived = scan.derive_b1c_trades(records)
    taken = [t for t in derived["trades"]
             if index_of[t["signal"]["bar_open_utc"]] < len(bars) - 1]
    assert len(taken) == 149
    assert [t["signal"]["bar_open_utc"] for t in taken] == [s for s, _ in mine]
    flagged = {r["seq"] for r in records if r["event"] == signal_log.SIGNAL
               and r["payload"]["skipped_in_position"]}
    assert flagged == {r["seq"] for r in derived["skipped"]}
    text = "\n".join(scan.summarise(records))
    assert "B1-C resolved: 149 trades, mean net R +0.221" in text
    assert "WARNING" not in text
    assert [stamp for stamp, _ in mine] == [scan._iso(t["entry_utc"]) for t in reference]
    resolved = [(s, r) for s, r in mine if r is not None]
    assert [r for _, r in resolved] == [t["r"] for t in reference[:len(resolved)]]
    # A trade open at the end of the data has no OUTCOME yet; the backtest closes
    # it at the last close. That is the only difference allowed.
    assert len(reference) - len(resolved) in (0, 1)
    mean = sum((t["r"] for t in reference), Decimal(0)) / len(reference)
    assert f"{mean:+.3f}" == "+0.221"
    if len(resolved) == len(reference):
        mean_mine = sum((r for _, r in resolved), Decimal(0)) / len(resolved)
        assert f"{mean_mine:+.3f}" == "+0.221"


# --- strict B1-L touch rule, both sides ----------------------------------------

def _short_series(bar221):
    # Flat 99..101 channel, then a close at 95 under it: Sell, limit 95, stop 101.
    return _flat(220) + [_bar(220, 100, 100, 94, 95), bar221,
                         _bar(222, 96, 102, 95, 101)]


def _b1l_status(tmp_path, rows):
    _code, log = _run(tmp_path, rows)
    assert len(_events(log, signal_log.SIGNAL)) == 1
    return {o["payload"]["variant"]: o["payload"]
            for o in _events(log, signal_log.OUTCOME)}["B1-L"]


def test_strict_touch_rule_on_the_long_side(tmp_path):
    # Limit 105. High exactly 105 (touch from below), low exactly 105 (touch from above).
    for k, bar in enumerate([_bar(221, 104, 105, 103, 104),
                             _bar(221, 106, 107, 105, 106)]):
        sub = tmp_path / f"long{k}"
        sub.mkdir()
        b1l = _b1l_status(sub, _series(bar))
        assert b1l["status"] == "MISSED" and b1l["net_r"] is None
        assert b1l["hypothetical_net_r"] is not None
        assert b1l["touch_only"] is True
    sub = tmp_path / "longfill"
    sub.mkdir()
    filled = _b1l_status(sub, _series(_bar(221, 105, 107, 104, 106)))
    assert filled["status"] == "FILLED" and filled["touch_only"] is False


def test_strict_touch_rule_on_the_short_side(tmp_path):
    # Limit 95. High exactly 95 (touch), low exactly 95 (touch), and a fill.
    cases = [(_bar(221, 94, 95, 93, 94), "MISSED"),
             (_bar(221, 96, 97, 95, 96), "MISSED"),
             (_bar(221, 95, 97, 94, 96), "FILLED")]
    for k, (bar, expected) in enumerate(cases):
        sub = tmp_path / f"short{k}"
        sub.mkdir()
        rows = _short_series(bar)
        _code, log = _run(sub, rows)
        sig = _events(log, signal_log.SIGNAL)[0]["payload"]
        assert (sig["side"], sig["reference_entry"], sig["stop"]) == ("Sell", "95", "101")
        b1l = {o["payload"]["variant"]: o["payload"]
               for o in _events(log, signal_log.OUTCOME)}["B1-L"]
        assert b1l["status"] == expected
        assert b1l["touch_only"] is (expected == "MISSED")


# --- skipped_in_position (spec rules.skipped_in_position) ---------------------

# Long taken at 220. Bar 223 stops it (low 88 <= 99) and also closes under the
# 55-bar low, a Sell signal on the exit bar itself: skipped. Bar 224 closes under
# the channel again after the exit: taken, and still open at the end of the data.
def _position_series():
    return _flat(220) + [BREAKOUT, _bar(221, 105, 107, 104, 106),
                         _bar(222, 105, 106, 104, 105),
                         _bar(223, 99.5, 100, 88, 90),
                         _bar(224, 90, 91, 84, 85)]


def _flags(log):
    return [(s["payload"]["bar_open_utc"], s["payload"]["skipped_in_position"])
            for s in _events(log, signal_log.SIGNAL)]


def test_signal_on_the_exit_bar_is_skipped_and_the_next_one_is_taken(tmp_path):
    rows = _position_series()
    code, log = _run(tmp_path, rows)
    assert code == 0
    assert _flags(log) == [(scan._iso(rows[220][0]), False),
                           (scan._iso(rows[223][0]), True),
                           (scan._iso(rows[224][0]), False)]
    # Every signal is still logged, skipped or not, with its outcome.
    outcomes = _events(log, signal_log.OUTCOME)
    # The skipped signal is logged with its own flag; its outcome follows when
    # its stop or channel resolves (not yet here), the taken first trade has one.
    assert _events(log, signal_log.SIGNAL)[0]["seq"] in {
        o["payload"]["signal_seq"] for o in outcomes}


def test_signal_while_a_trade_is_open_is_skipped(tmp_path):
    rows = _series(_bar(221, 105, 107, 104, 106))[:222] + \
        [_bar(222, 106, 110, 105, 109), _bar(223, 109, 110, 108, 109)]
    _code, log = _run(tmp_path, rows)
    assert _flags(log) == [(scan._iso(rows[220][0]), False),
                           (scan._iso(rows[222][0]), True)]


def test_skip_flags_are_the_same_when_the_scan_is_split_across_runs(tmp_path):
    rows = _position_series()
    whole = tmp_path / "whole"
    whole.mkdir()
    _code, log_whole = _run(whole, rows)
    split = tmp_path / "split"
    split.mkdir()
    bars, log = split / "bars.csv", split / "log.jsonl"
    spec = _write_spec(split)
    for end in (222, 224, len(rows)):          # trade open, then exit bar, then rest
        _write_bars(split, rows[:end])
        assert scan.run_scan(bars, spec, log, _now_after(rows[:end]),
                             out=lambda *_: None) == 0
    assert _flags(log) == _flags(log_whole)


def test_derived_trade_list_agrees_with_the_logged_flags(tmp_path):
    _code, log = _run(tmp_path, _position_series())
    derived = scan.derive_b1c_trades(signal_log.read_all(log))
    assert [t["seq"] for t in derived["trades"]] == [
        s["seq"] for s in _events(log, signal_log.SIGNAL)
        if not s["payload"]["skipped_in_position"]]
    assert len(derived["skipped"]) == 1
    assert derived["busy_seq"] == derived["trades"][-1]["seq"]


# --- summariser ----------------------------------------------------------------

def _hand_log(path):
    """A: taken, B1-L filled +2R, exit on bar 5. B: signal on bar 5 (the exit
    bar), skipped. C: bar 6, taken, B1-L MISSED with hypothetical +1R."""
    now = datetime(2026, 12, 3, tzinfo=timezone.utc)
    stamps = [scan._iso(T0 + k * SPAN) for k in range(8)]

    def sig(bar):
        signal_log.append(path, signal_log.SIGNAL, {
            "bar_open_utc": stamps[bar], "side": "Buy",
            "reference_entry": "100", "stop": "99"}, now=now)

    def out(seq, variant, exit_bar, status, net, hyp):
        signal_log.append(path, signal_log.OUTCOME, {
            "signal_seq": seq, "variant": variant, "status": status,
            "exit_bar_open_utc": stamps[exit_bar], "net_r": net,
            "hypothetical_net_r": hyp}, now=now)

    sig(1)                                                   # seq 1  (A)
    out(1, "B1-C", 5, "CLOSED", "2", None)                   # seq 2
    out(1, "B1-L", 5, "FILLED", "2", "2")                    # seq 3
    sig(5)                                                   # seq 4  (B, exit bar)
    sig(6)                                                   # seq 5  (C)
    out(5, "B1-C", 7, "CLOSED", "1", None)                   # seq 6 (keyed to seq 5 below)
    out(5, "B1-L", 7, "MISSED", None, "1")                   # seq 7


def test_summariser_derives_trades_and_b1l_means_from_the_log_alone(tmp_path):
    log = tmp_path / "hand.jsonl"
    _hand_log(log)
    lines = scan.summarise(signal_log.read_all(log))
    text = "\n".join(lines)
    assert "Signals: 3 logged, 2 taken under the one-position rule (2 closed, 0 open), 1 skipped_in_position" in text
    assert "B1-C resolved: 2 trades, mean net R +1.500" in text
    assert "B1-L: 1 FILLED, 1 MISSED, 1 SKIPPED_IN_POSITION" in text
    assert "per filled +2.000" in text
    assert "MISSED as 0R +1.000" in text                    # (2 + 0) / 2
    assert "hypothetical outcome +1.500" in text            # (2 + 1) / 2
    # The hand log has no skipped flags at all, so the cross-check warns.
    assert "WARNING" in text


def test_summariser_on_an_empty_log_does_not_divide_by_zero():
    lines = scan.summarise([])
    assert "B1-C resolved: 0 trades, mean net R n/a" in "\n".join(lines)


def test_report_includes_the_summary_and_no_warning_on_a_scanned_log(tmp_path):
    _code, log = _run(tmp_path, _position_series())
    text, code = scan.build_report(log, datetime(2026, 12, 3, tzinfo=timezone.utc))
    assert code == 0
    assert "3 logged, 2 taken under the one-position rule (1 closed, 1 open), 1 skipped_in_position" in text
    assert "WARNING" not in text


# --- --verify-anchor -------------------------------------------------------------

def test_verify_anchor_cli(tmp_path, capsys):
    _code, log = _run(tmp_path, _position_series())
    records = signal_log.read_all(log)
    good = f"{records[10]['seq']}:{records[10]['record_hash']}"
    assert scan.main(["--verify-anchor", good, "--log", str(log)]) == 0
    assert "ANCHOR OK" in capsys.readouterr().out
    bad = f"{records[10]['seq']}:{'0' * 64}"
    assert scan.main(["--verify-anchor", bad, "--log", str(log)]) == scan.EXIT_ANCHOR
    assert "ANCHOR FAILED" in capsys.readouterr().err
    beyond = f"{len(records) + 5}:{records[-1]['record_hash']}"
    assert scan.main(["--verify-anchor", beyond, "--log", str(log)]) == scan.EXIT_ANCHOR
    with pytest.raises(SystemExit):
        scan.main(["--verify-anchor", "nonsense", "--log", str(log)])
    with pytest.raises(SystemExit):
        scan.main(["--log", str(log)])                      # no --spec, no anchor


def test_verify_anchor_detects_truncation_rewrite_and_early_break(tmp_path, capsys):
    _code, log = _run(tmp_path, _position_series())
    records = signal_log.read_all(log)
    anchor = f"{records[-1]['seq']}:{records[-1]['record_hash']}"
    lines = log.read_bytes().split(b"\n")[:-1]
    # Tail truncation leaves a valid shorter chain; the anchor still catches it.
    short = tmp_path / "short.jsonl"
    short.write_bytes(b"\n".join(lines[:-3]) + b"\n")
    assert signal_log.verify_chain(short)[0]
    assert scan.main(["--verify-anchor", anchor, "--log", str(short)]) == scan.EXIT_ANCHOR
    # A break before the anchor is a chain failure, not just a mismatch.
    broken = tmp_path / "broken.jsonl"
    broken.write_bytes(b"\n".join(lines[:4] + lines[5:]) + b"\n")
    assert scan.main(["--verify-anchor", anchor, "--log", str(broken)]) == scan.EXIT_CHAIN
    # A break after the anchor leaves the anchor valid.
    early = f"3:{records[2]['record_hash']}"
    tail_broken = tmp_path / "tail.jsonl"
    tail_broken.write_bytes(b"\n".join(lines[:8] + lines[9:]) + b"\n")
    assert scan.main(["--verify-anchor", early, "--log", str(tail_broken)]) == 0
    assert "broken later" in capsys.readouterr().out


def test_summariser_reports_touch_only_misses_as_analysis(tmp_path):
    log = tmp_path / "touch.jsonl"
    now = datetime(2026, 12, 3, tzinfo=timezone.utc)
    stamps = [scan._iso(T0 + k * SPAN) for k in range(12)]
    plan = [(1, 3, "FILLED", "2", "2", False),
            (4, 6, "MISSED", None, "1.5", True),       # touch only
            (7, 9, "MISSED", None, "-1", False)]       # not reached
    for k, (bar, ex, status, net, hyp, touch) in enumerate(plan):
        signal_log.append(log, signal_log.SIGNAL, {
            "bar_open_utc": stamps[bar], "skipped_in_position": False}, now=now)
        seq = len(signal_log.read_all(log))
        for variant in ("B1-C", "B1-L"):
            signal_log.append(log, signal_log.OUTCOME, {
                "signal_seq": seq, "variant": variant,
                "status": "CLOSED" if variant == "B1-C" else status,
                "exit_bar_open_utc": stamps[ex], "net_r": net or hyp,
                "hypothetical_net_r": hyp, "touch_only": touch}, now=now)
    text = "\n".join(scan.summarise(signal_log.read_all(log)))
    assert "touch-only misses: 1 of 2 MISSED" in text
    # strict (2 + 0 + 0) / 3 = +0.667 ; with the touch-only miss as a fill (2 + 1.5 + 0) / 3
    assert "if those 1 were fills (other misses 0R) +1.167 vs strict +0.667" in text
    assert "registered rule stays strict" in text


def test_bars_not_starting_at_the_spec_data_start_are_blocked(tmp_path):
    rows = _series(_bar(221, 105, 107, 104, 106))
    payload = _spec_payload()
    payload["data_start_utc"] = scan._iso(rows[1][0])        # file starts one bar earlier
    code, log = _run(tmp_path, rows, spec=_write_spec(tmp_path, payload))
    assert code == scan.EXIT_BLOCKED
    assert [e["payload"]["reason_code"] for e in _events(log, signal_log.BLOCKED)] \
        == ["BARS_START_MISMATCH"]
    assert _events(log, signal_log.SCAN_HEARTBEAT) == []
    payload["data_start_utc"] = scan._iso(rows[0][0])        # matching start scans
    sub = tmp_path / "ok"
    sub.mkdir()
    code, log = _run(sub, rows, spec=_write_spec(sub, payload))
    assert code == 0 and _events(log, signal_log.SIGNAL)


def test_report_lists_every_open_trade_without_marking_it_to_market(tmp_path):
    _code, log = _run(tmp_path, _position_series())
    text, _ = scan.build_report(log, datetime(2026, 12, 3, tzinfo=timezone.utc))
    open_lines = [l for l in text.splitlines() if "OPEN B1-C trade" in l]
    assert len(open_lines) == 1
    line = open_lines[0]
    assert scan._iso(T0 + 224 * SPAN) in line and "Sell" in line
    assert "entry 85" in line and "0 bar(s) held" in line
    assert "not marked to market" in line
    assert "B1-C resolved: 1 trades" in text           # the open one is not in the mean
