"""B1 forward signal scanner: log every eligible signal, place nothing.

Track A2 of docs/06-plans/PROFIT_FIRST_PLAN.md. Run once per closed H4 bar. It
reads a bars CSV, scans each closed bar after the spec's forward start, and
appends to an append-only hash-chained log (`bybit_ai_exec.signal_log`):

- SCAN_HEARTBEAT, one per closed bar scanned, so a missed scan is visible;
- SIGNAL, one per eligible B1 signal, whether or not anyone trades it;
- OUTCOME, the paper result of an earlier SIGNAL once later closed bars resolve
  it, for B1-C (close entry) and B1-L (limit at the signal close);
- BLOCKED, any reason the scan could not run.

Fail closed: a missing spec, a spec whose sha256 does not match its pin, a spec
without `freeze_utc`, a broken log chain, missing or misaligned bars, and a
stale feed all stop the scan and exit non-zero. Nothing here imports an order
path, opens a network connection or reads credentials.

Usage:
    python scripts/b1_signal_scan.py --spec specs/b1-btcusdt-h4-v1.json
    python scripts/b1_signal_scan.py --spec specs/b1-btcusdt-h4-v1.json --report
    python scripts/b1_signal_scan.py --verify-anchor SEQ:HASH

Exit codes: 0 ok, 2 stale feed (BLOCKED logged), 3 log chain broken (nothing
written), 4 any other BLOCKED condition (spec, freeze, bars), 5 anchor mismatch
(--verify-anchor only).
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bybit_ai_exec import signal_log  # noqa: E402
from bybit_ai_exec.b1_walkforward import (  # noqa: E402
    _donchian_series,
    _ema_series,
)
from bybit_ai_exec.bars import BarSourceError, CsvBarSource  # noqa: E402
from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.spec import SpecError, load_pinned  # noqa: E402
from bybit_ai_exec.strategy import trend_following  # noqa: E402
from bybit_ai_exec.strategy.trend_following import (  # noqa: E402
    EMA_PERIOD,
    ENTRY_LOOKBACK,
    EXIT_LOOKBACK,
)

DEFAULT_BARS = ROOT / "data" / "BTCUSDT_240m_bars.csv"
DEFAULT_LOG = ROOT / signal_log.DEFAULT_PATH
SPAN = timedelta(hours=4)
BARS_PER_DAY = 6
COST_MODEL = "costs-v1"
VARIANTS = ["B1-C", "B1-L"]
# Same first-trade index as scripts/backtest_trend.py (EMA_PERIOD + 10): the
# 200-EMA is seeded with the first bar, so the earliest bars are mostly seed.
WARMUP_BARS = EMA_PERIOD + 10
CROSSCHECK_BARS = 6

EXIT_OK, EXIT_STALE, EXIT_CHAIN, EXIT_BLOCKED, EXIT_ANCHOR = 0, 2, 3, 4, 5


def _iso(stamp):
    return stamp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_utc(text):
    stamp = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("timestamp must carry a timezone")
    return stamp.astimezone(timezone.utc)


def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def expected_last_open(now):
    """Open time of the newest bar that must be closed at `now`."""
    now = now.astimezone(timezone.utc)
    current = now.replace(hour=now.hour // 4 * 4, minute=0, second=0,
                          microsecond=0)
    return current - SPAN


class _Blocked(Exception):
    def __init__(self, code, detail, exit_code=EXIT_BLOCKED, key=None):
        super().__init__(f"{code}: {detail}")
        self.code, self.detail, self.exit_code = code, detail, exit_code
        self.key = key or code


def _log_blocked(log_path, now, code, detail, spec_sha, key):
    """Append a BLOCKED event unless the same condition is already logged."""
    for record in signal_log.read_all(log_path):
        if record["event"] == signal_log.BLOCKED and \
                record["payload"].get("key") == key:
            return
    signal_log.append(log_path, signal_log.BLOCKED, {
        "reason_code": code, "detail": detail, "key": key,
        "spec_sha256": spec_sha,
        "scan_now_utc": _iso(now),
    }, now=now)


def _decisions(bars, params):
    """Per-bar decision, from precomputed indicator series.

    The series are the ones `b1_walkforward` already proves identical to
    `trend_following.ema` / `donchian`; the newest bars are cross-checked
    against `trend_following.scan` on every run (see `_crosscheck`).
    """
    closes = [b.close for b in bars]
    highs = [b.high for b in bars]
    lows = [b.low for b in bars]
    ema_values = _ema_series(closes, params["ema_period"])
    entry_ch = _donchian_series(highs, lows, params["entry_lookback"])
    exit_ch = _donchian_series(highs, lows, params["exit_lookback"])
    out = []
    for i in range(len(bars)):
        if i < WARMUP_BARS or entry_ch[i] is None:
            out.append((None, "WARMUP"))
            continue
        upper, lower = entry_ch[i]
        close = closes[i]
        if close > upper:
            side, stop, level = "Buy", lower, upper
        elif close < lower:
            side, stop, level = "Sell", upper, lower
        else:
            out.append((None, "NO_BREAKOUT"))
            continue
        ema_value = ema_values[i]
        ok = (close > ema_value) if side == "Buy" else (close < ema_value)
        if not ok:
            out.append((None, "AGAINST_EMA_FILTER"))
            continue
        if abs(close - stop) <= 0:
            out.append((None, "ZERO_STOP"))
            continue
        exit_level = exit_ch[i][1] if side == "Buy" else exit_ch[i][0]
        out.append(({"side": side, "entry": close, "stop": stop,
                     "breakout_level": level, "exit_level": exit_level,
                     "ema": ema_value}, "SIGNAL"))
    return out, exit_ch


def _crosscheck(bars, decisions, indexes, params):
    """Compare the fast series with `trend_following.scan` on the newest bars."""
    for i in indexes:
        if decisions[i][1] == "WARMUP":
            continue
        setup, _reason = trend_following.scan(
            bars[:i + 1], entry_lookback=params["entry_lookback"],
            exit_lookback=params["exit_lookback"],
            ema_period=params["ema_period"])
        mine = decisions[i][0]
        if (setup is None) != (mine is None) or (
                setup is not None and (
                    setup.side != mine["side"] or setup.stop != mine["stop"]
                    or setup.exit_level != mine["exit_level"])):
            raise _Blocked(
                "INDICATOR_MISMATCH",
                f"fast series and trend_following.scan disagree at bar "
                f"{_iso(bars[i].open_utc)}")


def _step_outcome(bar, exit_level, sig):
    """Exit check for one bar after entry. Same order as backtest_trend.py:
    the stop first (a bar that does both resolves to the stop), then the
    trailing channel at the close. Returns (reason, price) or None."""
    if sig["side"] == "Buy":
        if bar.low <= sig["stop"]:
            return "STOP", sig["stop"]
        if exit_level is not None and bar.close < exit_level[1]:
            return "CHANNEL_EXIT", bar.close
    else:
        if bar.high >= sig["stop"]:
            return "STOP", sig["stop"]
        if exit_level is not None and bar.close > exit_level[0]:
            return "CHANNEL_EXIT", bar.close
    return None


def derive_b1c_trades(records):
    """The B1-C trade list under the one-position rule, from the log alone.

    Same rule as scripts/backtest_trend.py: after an exit on bar i the next
    scan is bar i+1, so a signal is a trade only if no earlier trade is still
    open and the earlier trade's exit bar is strictly before the signal bar.
    Skipped signals are not trades and never occupy the position.

    Returns a dict: `trades` (one per taken signal: signal payload, seq,
    B1-C outcome or None, B1-L outcome or None), `skipped` (signal records),
    `busy_seq` (taken trade not yet resolved, or None), `last_exit` (datetime
    of the newest taken trade's exit bar, or None).
    """
    outcomes = {(r["payload"]["signal_seq"], r["payload"]["variant"]):
                r["payload"] for r in records
                if r["event"] == signal_log.OUTCOME}
    trades, skipped = [], []
    busy_seq, last_exit = None, None
    for rec in records:
        if rec["event"] != signal_log.SIGNAL:
            continue
        when = _parse_utc(rec["payload"]["bar_open_utc"])
        if busy_seq is not None or (last_exit is not None and when <= last_exit):
            skipped.append(rec)
            continue
        out_c = outcomes.get((rec["seq"], "B1-C"))
        trades.append({"seq": rec["seq"], "signal": rec["payload"],
                       "b1c": out_c, "b1l": outcomes.get((rec["seq"], "B1-L"))})
        if out_c is None:
            busy_seq = rec["seq"]
        else:
            last_exit = _parse_utc(out_c["exit_bar_open_utc"])
    return {"trades": trades, "skipped": skipped, "busy_seq": busy_seq,
            "last_exit": last_exit}


def _fill_status(next_bar, price):
    """B1-L: FILLED only if the next closed bar's range trades *through* the
    limit price (low < price < high). A bar that merely touches it is MISSED:
    a resting maker order is not assumed filled by a touch."""
    return "FILLED" if next_bar.low < price < next_bar.high else "MISSED"


def run_scan(bars_path, spec_path, log_path, now, pin_path=None, out=print):
    """One scan. Returns the process exit code."""
    log_path = Path(log_path)
    ok, bad_seq, reason = signal_log.verify_chain(log_path)
    if not ok:
        print(f"CHAIN BROKEN at seq {bad_seq}: {reason}. Nothing was written.",
              file=sys.stderr)
        return EXIT_CHAIN

    spec_sha = None
    try:
        return _run_scan(bars_path, spec_path, log_path, now, pin_path, out)
    except _Blocked as blocked:
        spec_sha = getattr(blocked, "spec_sha", None)
        _log_blocked(log_path, now, blocked.code, blocked.detail, spec_sha,
                     blocked.key)
        print(f"BLOCKED {blocked.code}: {blocked.detail}", file=sys.stderr)
        return blocked.exit_code


def _run_scan(bars_path, spec_path, log_path, now, pin_path, out):
    # 1. Spec: must exist, validate and match its pin.
    try:
        spec, _pin = load_pinned(spec_path, pin_path)
    except (SpecError, OSError, ValueError) as exc:
        raise _Blocked("SPEC_REFUSED", str(exc)) from None
    spec_sha = spec.sha256

    def blocked(code, detail, exit_code=EXIT_BLOCKED, key=None):
        error = _Blocked(code, detail, exit_code, key)
        error.spec_sha = spec_sha
        return error

    freeze_text = spec.payload.get("freeze_utc")
    if not freeze_text:
        raise blocked("NO_FREEZE_UTC",
                      "the spec has no freeze_utc, so there is no forward "
                      "start; scanning nothing")
    try:
        freeze = _parse_utc(freeze_text)
    except ValueError as exc:
        raise blocked("BAD_FREEZE_UTC", str(exc)) from None
    raw = spec.payload.get("params", {})
    params = {
        "entry_lookback": int(raw.get("entry_lookback", ENTRY_LOOKBACK)),
        "exit_lookback": int(raw.get("exit_lookback", EXIT_LOOKBACK)),
        "ema_period": int(raw.get("ema_period", EMA_PERIOD)),
    }

    # 2. Bars: closed only, aligned, contiguous.
    try:
        bars = CsvBarSource(bars_path, 240, now=lambda: now).bars()
    except BarSourceError as exc:
        raise blocked("BARS_MISSING", str(exc)) from None
    if not bars:
        raise blocked("BARS_EMPTY", f"no closed bars in {bars_path}")
    for earlier, later in zip(bars, bars[1:]):
        step = later.open_utc - earlier.open_utc
        if step != SPAN:
            raise blocked(
                "BAR_GAP_OR_DUPLICATE",
                f"bars {_iso(earlier.open_utc)} -> {_iso(later.open_utc)} are "
                f"not {SPAN} apart; indicators would be wrong",
                key=f"BAR_GAP_OR_DUPLICATE:{_iso(earlier.open_utc)}")
    if bars[0].open_utc.hour % 4 or bars[0].open_utc.minute:
        raise blocked("BARS_MISALIGNED", "bar opens are not on the H4 grid")
    data_start = spec.payload.get("data_start_utc")
    if data_start and _iso(bars[0].open_utc) != _iso(_parse_utc(data_start)):
        raise blocked(
            "BARS_START_MISMATCH",
            f"bars file starts at {_iso(bars[0].open_utc)}, the spec needs "
            f"{data_start}: the EMA is seeded from the first bar, so a "
            f"different start changes every indicator")
    data_sha = _sha256_file(bars_path)
    source = {"path": str(bars_path), "sha256": data_sha,
              "bars": len(bars), "last_bar_open_utc": _iso(bars[-1].open_utc)}

    # 3. What the log already holds (idempotency).
    records = signal_log.read_all(log_path)
    heartbeats = {r["payload"]["bar_open_utc"] for r in records
                  if r["event"] == signal_log.SCAN_HEARTBEAT}
    signals = {r["payload"]["bar_open_utc"]: r for r in records
               if r["event"] == signal_log.SIGNAL}
    done = {(r["payload"]["signal_seq"], r["payload"]["variant"])
            for r in records if r["event"] == signal_log.OUTCOME}
    # Open (unresolved) signals, keyed by seq; state is rebuilt from the log so a
    # restart loses nothing.
    index_of = {_iso(b.open_utc): i for i, b in enumerate(bars)}
    open_sigs = {}
    for bar_key, rec in signals.items():
        if not all((rec["seq"], v) in done for v in VARIANTS):
            if bar_key not in index_of:
                raise blocked("SIGNAL_BAR_MISSING",
                              f"logged signal bar {bar_key} is not in the bars "
                              f"file; the data changed under the log")
            open_sigs[rec["seq"]] = _signal_state(rec, index_of[bar_key])

    # 4. Decisions for every bar, cross-checked against trend_following.scan.
    decisions, exit_ch = _decisions(bars, params)
    first_new = [i for i, b in enumerate(bars)
                 if b.open_utc > freeze and _iso(b.open_utc) not in heartbeats]
    _crosscheck(bars, decisions, first_new[-CROSSCHECK_BARS:], params)

    rt_cost = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    appended = Counter()

    writer = signal_log.LogWriter(log_path)

    def put(event, payload):
        record = writer.append(event, payload, now=now)
        appended[event] += 1
        return record

    position = derive_b1c_trades(records)
    busy_seq, last_exit = position["busy_seq"], position["last_exit"]

    forward_start = next((i for i, b in enumerate(bars) if b.open_utc > freeze),
                         None)
    if forward_start is not None:
        for i in range(forward_start, len(bars)):
            bar = bars[i]
            # (a) resolve earlier signals against this bar.
            for seq in sorted(open_sigs):
                sig = open_sigs[seq]
                if i <= sig["index"]:
                    continue
                result = _step_outcome(bar, exit_ch[i], sig)
                if result is None:
                    continue
                for payload in _outcome_payloads(
                        seq, sig, bars, i, result, rt_cost, spec_sha):
                    if (seq, payload["variant"]) not in done:
                        put(signal_log.OUTCOME, payload)
                        done.add((seq, payload["variant"]))
                del open_sigs[seq]
                if seq == busy_seq:         # the taken trade exited on this bar
                    busy_seq, last_exit = None, bar.open_utc
            # (b) this bar's heartbeat and signal.
            key = _iso(bar.open_utc)
            if key in heartbeats:
                continue
            setup, reason_code = decisions[i]
            if setup is not None and key not in signals:
                unresolved = sorted(open_sigs)
                risk = abs(setup["entry"] - setup["stop"])
                # One-position rule (spec rules.skipped_in_position): skipped
                # while a taken trade is open or exited on this very bar.
                skipped = busy_seq is not None or (
                    last_exit is not None and bar.open_utc <= last_exit)
                record = put(signal_log.SIGNAL, _signal_payload(
                    setup, risk, bar, rt_cost, spec, spec_sha, source,
                    unresolved, skipped))
                if not skipped:
                    busy_seq = record["seq"]
                signals[key] = record
                open_sigs[record["seq"]] = _signal_state(record, i)
            put(signal_log.SCAN_HEARTBEAT, {
                "bar_open_utc": key,
                "signal": setup is not None,
                "reason_code": reason_code,
                "close": str(bar.close),
                "spec_sha256": spec_sha,
            })
            heartbeats.add(key)

    # 5. Stale feed: the newest closed bar must be the one that just closed.
    expected = expected_last_open(now)
    if bars[-1].open_utc < expected:
        error = blocked(
            "STALE_FEED",
            f"newest closed bar is {_iso(bars[-1].open_utc)}, expected "
            f"{_iso(expected)}; refresh the bars file",
            exit_code=EXIT_STALE, key=f"STALE_FEED:{_iso(expected)}")
        raise error

    out(f"scan ok: {appended[signal_log.SCAN_HEARTBEAT]} heartbeat(s), "
        f"{appended[signal_log.SIGNAL]} signal(s), "
        f"{appended[signal_log.OUTCOME]} outcome(s) appended; "
        f"head {signal_log.head_hash(log_path)[:16]}")
    return EXIT_OK


def _signal_state(record, index):
    """Rebuild what outcome resolution needs from a SIGNAL record."""
    p = record["payload"]
    state = {
        "side": p["side"],
        "entry": Decimal(p["reference_entry"]),
        "stop": Decimal(p["stop"]),
        "bar_open_utc": p["bar_open_utc"],
        "index": index,
    }
    return state


def _signal_payload(setup, risk, bar, rt_cost, spec, spec_sha, source,
                    unresolved, skipped_in_position):
    cost_frac_of_stop = risk / setup["entry"]
    return {
        "spec_sha256": spec_sha,
        "spec_id": spec.spec_id,
        "variants": list(VARIANTS),
        "bar_open_utc": _iso(bar.open_utc),
        "bar_close_utc": _iso(bar.open_utc + SPAN),
        "side": setup["side"],
        "reference_entry": setup["entry"],
        "stop": setup["stop"],
        "stop_distance": risk,
        "stop_frac": cost_frac_of_stop,
        "breakout_level": setup["breakout_level"],
        "exit_level_at_signal": setup["exit_level"],
        "ema": setup["ema"],
        "cost_model": COST_MODEL,
        "round_trip_cost_frac": rt_cost,
        "round_trip_cost_r": rt_cost / cost_frac_of_stop,
        "price_source": source,
        "unresolved_earlier_signal_seqs": unresolved,
        "skipped_in_position": skipped_in_position,
    }


def _outcome_payloads(seq, sig, bars, exit_index, result, rt_cost, spec_sha):
    reason, price = result
    entry, stop = sig["entry"], sig["stop"]
    risk = abs(entry - stop)
    move = (price - entry) if sig["side"] == "Buy" else (entry - price)
    cost_r = rt_cost / (risk / entry)
    gross_r = move / risk
    net_r = gross_r - cost_r
    signal_index = sig["index"]
    base = {
        "signal_seq": seq,
        "signal_bar_open_utc": sig["bar_open_utc"],
        "side": sig["side"],
        "reference_entry": entry,
        "stop": stop,
        "exit_reason": reason,
        "exit_bar_open_utc": _iso(bars[exit_index].open_utc),
        "exit_price": price,
        "bars_held": exit_index - signal_index,
        "gross_r": gross_r,
        "cost_r": cost_r,
        "spec_sha256": spec_sha,
    }
    c = dict(base, variant="B1-C", status="CLOSED", net_r=net_r)
    next_bar = bars[signal_index + 1]
    status = _fill_status(next_bar, entry)
    # Touch-only: the range reaches the limit exactly (low == price or
    # high == price) without trading through it. Analysis flag; the rule stays strict.
    touch_only = status == "MISSED" and next_bar.low <= entry <= next_bar.high
    l = dict(base, variant="B1-L", status=status,
             fill_bar_open_utc=_iso(bars[signal_index + 1].open_utc),
             hypothetical_net_r=net_r, touch_only=touch_only,
             net_r=net_r if status == "FILLED" else None)
    return [c, l]


# --- report -----------------------------------------------------------------

def _mean(values):
    return sum(values, Decimal(0)) / len(values) if values else None


def _fmt(value):
    return "n/a" if value is None else f"{value:+.3f}"


def summarise(records):
    """Report lines for the one-position B1-C trade list and B1-L, derived
    from the log alone (the `skipped_in_position` flag is cross-checked, not
    trusted)."""
    derived = derive_b1c_trades(records)
    trades, skipped = derived["trades"], derived["skipped"]
    sig_n = len(trades) + len(skipped)
    closed = [t for t in trades if t["b1c"] is not None]
    lines = [f"Signals: {sig_n} logged, {len(trades)} taken under the "
             f"one-position rule ({len(closed)} closed, "
             f"{len(trades) - len(closed)} open), {len(skipped)} "
             f"skipped_in_position"]
    flagged = {r["seq"] for r in records if r["event"] == signal_log.SIGNAL
               and r["payload"].get("skipped_in_position")}
    if flagged != {r["seq"] for r in skipped}:
        lines.append("WARNING: logged skipped_in_position flags disagree with "
                     "the trade list derived from the log; trust neither "
                     "until explained.")
    open_trades = [t for t in trades if t["b1c"] is None]
    beats = [_parse_utc(r["payload"]["bar_open_utc"]) for r in records
             if r["event"] == signal_log.SCAN_HEARTBEAT]
    newest = max(beats) if beats else None
    for t in open_trades:
        p = t["signal"]
        held = (int((newest - _parse_utc(p["bar_open_utc"])) / SPAN)
                if newest else 0)
        lines.append(f"  OPEN B1-C trade (not marked to market, not in the "
                     f"mean): signal bar {p['bar_open_utc']}, {p.get('side')}, "
                     f"entry {p.get('reference_entry')}, stop {p.get('stop')}, "
                     f"{held} bar(s) held")
    mean_c = _mean([Decimal(t["b1c"]["net_r"]) for t in closed])
    lines.append(f"B1-C resolved: {len(closed)} trades, mean net R "
                 f"{_fmt(mean_c)} (descriptive only)")
    resolved = [t for t in trades if t["b1l"] is not None]
    filled = [t for t in resolved if t["b1l"]["status"] == "FILLED"]
    missed = [t for t in resolved if t["b1l"]["status"] == "MISSED"]
    mean_filled = _mean([Decimal(t["b1l"]["net_r"]) for t in filled])
    zero = _mean([Decimal(t["b1l"]["net_r"]) if t["b1l"]["status"] == "FILLED"
                  else Decimal(0) for t in resolved])
    hypo = _mean([Decimal(t["b1l"]["hypothetical_net_r"]) for t in resolved])
    touch = [t for t in missed if t["b1l"].get("touch_only")]
    with_touch = _mean([Decimal(t["b1l"]["net_r"]) if t["b1l"]["status"] == "FILLED"
                        else Decimal(t["b1l"]["hypothetical_net_r"]) if t in touch
                        else Decimal(0) for t in resolved])
    lines.append(
        f"B1-L: {len(filled)} FILLED, {len(missed)} MISSED, "
        f"{len(skipped)} SKIPPED_IN_POSITION; mean net R per filled "
        f"{_fmt(mean_filled)}; per signal with MISSED as 0R {_fmt(zero)}; "
        f"per signal with MISSED at its hypothetical outcome {_fmt(hypo)} "
        f"(descriptive only)")
    lines.append(
        f"B1-L touch-only misses: {len(touch)} of {len(missed)} MISSED; per "
        f"signal if those {len(touch)} were fills (other misses 0R) "
        f"{_fmt(with_touch)} vs strict {_fmt(zero)} (analysis only; the "
        f"registered rule stays strict)")
    return lines


def build_report(log_path, now=None):
    """Text report of the log. Read-only. Returns (text, exit_code)."""
    now = now or datetime.now(timezone.utc)
    lines = [f"Signal log: {log_path}"]
    ok, bad_seq, reason = signal_log.verify_chain(log_path)
    if not ok:
        lines += [f"Chain: BROKEN at seq {bad_seq}: {reason}",
                  "The log is not evidence until this is explained."]
        return "\n".join(lines), EXIT_CHAIN
    records = signal_log.read_all(log_path)
    lines.append(f"Chain: OK ({len(records)} records, head "
                 f"{signal_log.head_hash(log_path)})")
    counts = Counter(r["event"] for r in records)
    lines.append("Events: " + ", ".join(
        f"{name}={counts.get(name, 0)}" for name in signal_log.EVENTS))
    lines += summarise(records)

    beats = sorted(_parse_utc(r["payload"]["bar_open_utc"]) for r in records
                   if r["event"] == signal_log.SCAN_HEARTBEAT)
    if beats:
        first, last = beats[0], beats[-1]
        per_day = Counter(b.date() for b in beats)
        days = (last.date() - first.date()).days + 1
        slots = int((last - first) / SPAN) + 1
        lines.append(f"Covered: {_iso(first)} .. {_iso(last)} "
                     f"({days} day(s), {len(beats)} heartbeat(s) for {slots} "
                     f"bar slot(s)); {len(beats) / days:.2f} scans/day")
        gaps = []
        day = first.date()
        while day <= last.date():
            expected = BARS_PER_DAY
            if day == first.date():
                expected = min(expected, BARS_PER_DAY - first.hour // 4)
            if day == last.date():
                expected = min(expected, last.hour // 4 + 1)
            if per_day.get(day, 0) < expected:
                gaps.append(f"{day} ({per_day.get(day, 0)}/{expected})")
            day += timedelta(days=1)
        lines.append("Days with fewer heartbeats than bars: "
                     + (", ".join(gaps) if gaps else "none"))
        behind = expected_last_open(now)
        if last < behind:
            lines.append(f"Latest heartbeat {_iso(last)} is older than the "
                         f"newest closed bar {_iso(behind)}: scan is behind.")
    else:
        lines.append("No heartbeats yet.")
    blocked = [r for r in records if r["event"] == signal_log.BLOCKED]
    for record in blocked[-5:]:
        p = record["payload"]
        lines.append(f"BLOCKED seq {record['seq']}: {p['reason_code']} - "
                     f"{p['detail']}")
    return "\n".join(lines), EXIT_OK


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--verify-anchor", default=None, metavar="SEQ:HASH",
                        help="check that the log's record at SEQ has this "
                             "record_hash and the chain verifies through it")
    parser.add_argument("--spec", default=None,
                        help="spec JSON; its .sha256 pin must sit beside it "
                             "unless --pin is given")
    parser.add_argument("--pin", default=None, help="pin file override")
    parser.add_argument("--bars", default=str(DEFAULT_BARS))
    parser.add_argument("--log", default=str(DEFAULT_LOG))
    parser.add_argument("--report", action="store_true",
                        help="print a read-only summary of the log and exit")
    parser.add_argument("--now", default=None,
                        help="ISO UTC time override (tests only)")
    args = parser.parse_args(argv)
    if args.verify_anchor:
        seq_text, _, anchor_hash = args.verify_anchor.partition(":")
        if not seq_text.isdigit() or not anchor_hash:
            parser.error("--verify-anchor takes SEQ:HASH, e.g. 120:ab12...")
        ok, message = signal_log.verify_anchor(
            args.log, int(seq_text), anchor_hash.strip().lower())
        print(("ANCHOR OK: " if ok else "ANCHOR FAILED: ") + message,
              file=sys.stdout if ok else sys.stderr)
        if ok:
            return EXIT_OK
        return EXIT_CHAIN if message.startswith("chain") else EXIT_ANCHOR
    if not args.spec:
        parser.error("--spec is required")
    now = _parse_utc(args.now) if args.now else datetime.now(timezone.utc)
    if args.report:
        text, code = build_report(args.log, now)
        print(text)
        return code
    return run_scan(args.bars, args.spec, args.log, now, pin_path=args.pin)


if __name__ == "__main__":
    raise SystemExit(main())
