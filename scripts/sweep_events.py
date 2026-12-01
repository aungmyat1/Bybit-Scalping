"""Causal setup-event detectors for the three-methods V0 cost screen.

Source: docs/06-plans/THREE_METHODS_PLAN.md (task cards T3-1 to T3-3) and two
read-only strategy contracts from the owner's MT5 repository:
ST_LARGE_SMC_V1 v1.1.3 (method M1) and ST_CRYPTO_CFD_SWEEP_RETEST_V1 v1.1.0
(method M3). The liquidity-sweep family (LSMC) has no rule text in the files
that were available, so it has no detector here; see specs/lsmc-crypto-v1.json.

What this module is for. V0 asks one question: at the stop distance the rule
itself produces, is the round-trip cost a small share of the risk? That needs
the events and their stop distances, not outcomes. So the detectors return
events with entry, stop and the contract's target levels, and nothing here
looks at what price did afterwards.

Causality. Every decision at M5 bar `i` uses bars `0..i` only:

- a fractal swing at `j` (k bars each side) is confirmed at bar `j + k`;
- an H1 or D1 bar is visible only once it has closed, at or before the close of
  bar `i`;
- levels are fixed at the bar that creates them and never re-read later.

The tests include a prefix-invariance check: truncating the series after bar
`i` must not change any event decided at or before `i`.

Interpretations the contracts leave open are named in the code with
"INTERPRETATION" and repeated in the specs and the evidence report.

Lives in scripts/ (not src/bybit_ai_exec/strategy/) because
tests/test_operate.py requires every module in that package to be a runnable
rule; these are research detectors, not rules the runner can dispatch.

Pure functions. No I/O, no clock, no network.
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bybit_ai_exec.strategy.opening_range_fade import Bar, atr_series  # noqa: E402

M5_MINUTES = 5
BARS_PER_UTC_DAY = 288

# M3 contract constants (ST_CRYPTO_CFD_SWEEP_RETEST_V1 v1.1.0).
M3_SWING_LENGTH = 5          # structure_params.swing_length, also BROKEN_M5_SWING
M3_RETEST_TTL_BARS = 3       # retest.max_bars_after_mss
M3_MIN_TP2_R = Decimal("1.5")

# M1 contract constants (ST_LARGE_SMC_V1 v1.1.3).
M1_SWING_K = 2               # rules.swings.k
M1_SWEEP_TO_CHOCH_BARS = 12  # rules.sweep_to_choch_window_m5_bars
M1_ATR_PERIOD = 14
M1_BUFFER_ATR_MULT = Decimal("0.35")
M1_BUFFER_PIP_MULT = Decimal("1.5")
M1_NEAR_POI_ATR_MULT = Decimal("0.5")
M1_POI_MAX_AGE_DAYS = 7      # "Preserve seven-day crypto expiry"
M1_MIN_RR = Decimal("2.0")

# pip = 10 * point (OD1014-FAST D2). Point is the Bybit tick size for the
# linear perpetual, which equals the contract's fallback point for both symbols.
POINT = {"BTCUSDT": Decimal("0.1"), "ETHUSDT": Decimal("0.01")}


# --------------------------------------------------------------------------
# Building blocks
# --------------------------------------------------------------------------

def aggregate(bars, minutes):
    """Aggregate M5 bars into complete bars of `minutes`, aligned to UTC.

    Only buckets holding every one of their M5 bars are emitted, so a gap in
    the source never yields a bar built from partial data. Returns Bars whose
    `open_utc` is the bucket open; the bucket closes at open + minutes.
    """
    per = minutes // M5_MINUTES
    step = timedelta(minutes=M5_MINUTES)
    out = []
    bucket = []
    bucket_open = None
    for bar in bars:
        stamp = bar.open_utc
        epoch_minutes = int(stamp.timestamp() // 60)
        start = epoch_minutes - epoch_minutes % minutes
        opened = datetime.fromtimestamp(start * 60, tz=timezone.utc)
        if bucket_open != opened:
            bucket, bucket_open = [], opened
        if bucket and stamp - bucket[-1].open_utc != step:
            bucket = [None]  # gap: poison this bucket, never emit it
        bucket.append(bar)
        if None not in bucket and len(bucket) == per:
            out.append(Bar(opened, bucket[0].open,
                           max(b.high for b in bucket),
                           min(b.low for b in bucket), bucket[-1].close))
    return out


def close_times(bars, minutes):
    return [b.open_utc + timedelta(minutes=minutes) for b in bars]


def fractal_flags(bars, k):
    """Strict fractal swing flags. Flag at j is only knowable at bar j + k."""
    n = len(bars)
    highs = [False] * n
    lows = [False] * n
    for j in range(k, n - k):
        window = range(j - k, j + k + 1)
        if all(bars[j].high > bars[x].high for x in window if x != j):
            highs[j] = True
        if all(bars[j].low < bars[x].low for x in window if x != j):
            lows[j] = True
    return highs, lows


def structure_states(bars, k):
    """Direction of the latest close-confirmed structural break after each bar.

    INTERPRETATION: both contracts name a structure authority (the repository's
    `market_structure` module) whose text was not available. This is the
    standard close-break reading of it: a fractal swing (k bars each side) is
    confirmed k bars late; a close above the latest unconsumed confirmed swing
    high is a bullish break (+1), a close below the latest unconsumed confirmed
    swing low is a bearish break (-1); a swing is consumed by the break it
    causes. State 0 means no break yet (UNRESOLVED). BOS and CHOCH are not
    distinguished, because both only set the direction.
    """
    highs, lows = fractal_flags(bars, k)
    state = 0
    sh = sl = None
    out = []
    for i, bar in enumerate(bars):
        j = i - k
        if j >= 0:
            if highs[j]:
                sh = bars[j].high
            if lows[j]:
                sl = bars[j].low
        if sh is not None and bar.close > sh:
            state, sh = 1, None
        elif sl is not None and bar.close < sl:
            state, sl = -1, None
        out.append(state)
    return out


@dataclass(frozen=True)
class SweepEvent:
    """One setup event with the contract's own stop, as prices."""

    method: str
    symbol: str
    index: int            # M5 bar index at which the event was decided (closed)
    time_utc: datetime    # open time of that bar
    side: str             # "Buy" or "Sell"
    entry: Decimal
    stop: Decimal
    tp1: Decimal | None
    tp2: Decimal | None
    flags: tuple          # sorted (name, bool/str) pairs; strata, not outcomes

    @property
    def stop_distance(self):
        return abs(self.entry - self.stop)

    @property
    def stop_frac(self):
        return self.stop_distance / self.entry

    def flag(self, name, default=None):
        return dict(self.flags).get(name, default)


# --------------------------------------------------------------------------
# M3: previous-UTC-day sweep, M5 MSS, zero-touch retest
# --------------------------------------------------------------------------

def previous_day_levels(bars):
    """Map UTC date -> (PREV_UTC_DAY_HIGH, PREV_UTC_DAY_LOW) for that date.

    A date gets levels only when the previous UTC day holds exactly 288 closed
    M5 bars (REFERENCE_INCOMPLETE otherwise, no tolerance), as the contract says.
    """
    by_day = {}
    for bar in bars:
        by_day.setdefault(bar.open_utc.date(), []).append(bar)
    levels = {}
    for day, items in by_day.items():
        prev = by_day.get(day - timedelta(days=1))
        if prev is None or len(prev) != BARS_PER_UTC_DAY:
            continue
        levels[day] = (max(b.high for b in prev), min(b.low for b in prev))
    return levels


def detect_m3(bars, symbol="BTCUSDT"):
    """ST_CRYPTO_CFD_SWEEP_RETEST_V1 events: sweep -> MSS -> retest.

    Returns (events, counts) where `counts` records how many sequences reached
    each stage, so the funnel is visible. Events are decided at the retest bar,
    after it has closed.

    Contract transcription, with the interpretations marked:
    - level = previous UTC day high/low, complete-day rule, sweep candle must
      pierce strictly and close back inside, dual-side candles are skipped;
    - direction permission from H1 structure (swing_length 5, close break);
      H1 unresolved = no direction; a confirmed D1 break opposing H1 = no
      direction; D1 unresolved = H1 governs alone (INTERPRETATION of the
      structure authority, see `structure_states`);
    - BROKEN_M5_SWING = latest confirmed M5 swing (k=5) of the current UTC day,
      a swing low for a high sweep, a swing high for a low sweep, confirmed no
      later than the sweep candle;
    - MSS = a later closed candle closing beyond that swing; retest = first
      closed candle strictly after the MSS candle whose wick reaches the swing,
      within 3 candles; entry = the swing price, stop = sweep candle extreme
      with a zero buffer; TP1 = previous-day mid, TP2 = opposing previous-day
      extreme, TP2 must be at least 1.5R and both targets beyond entry.
    INTERPRETATION: after a sequence ends (event, retest window passed) a later
    sweep candle on the same UTC day may start another; the contract only says
    sequences die at day rotation. A new sweep candle while a sequence is open
    is ignored.
    """
    k = M3_SWING_LENGTH
    n = len(bars)
    levels = previous_day_levels(bars)
    swing_high_flag, swing_low_flag = fractal_flags(bars, k)

    h1 = aggregate(bars, 60)
    h1_close = close_times(h1, 60)
    h1_state = structure_states(h1, k)
    d1 = aggregate(bars, 1440)
    d1_close = close_times(d1, 1440)
    d1_state = structure_states(d1, k)

    counts = {"sweep_candidates": 0, "no_direction": 0, "dual_skipped": 0,
              "no_swing": 0, "mss": 0, "retest_expired": 0, "events": 0,
              "geometry_rejected": 0, "rr_rejected": 0, "no_reference_bars": 0}
    events = []
    seq = None
    day = None
    day_swing_low = day_swing_high = None  # (price) latest confirmed this day
    for i, bar in enumerate(bars):
        bar_day = bar.open_utc.date()
        if bar_day != day:
            day, seq = bar_day, None
            day_swing_low = day_swing_high = None
        j = i - k
        if j >= 0 and bars[j].open_utc.date() == bar_day:
            if swing_low_flag[j]:
                day_swing_low = bars[j].low
            if swing_high_flag[j]:
                day_swing_high = bars[j].high
        bar_close = bar.open_utc + timedelta(minutes=M5_MINUTES)

        if seq is not None and seq["stage"] == "mss":
            gap = i - seq["mss_i"]
            touched = (bar.high >= seq["swing"] if seq["side"] == "Sell"
                       else bar.low <= seq["swing"])
            if gap > M3_RETEST_TTL_BARS:
                counts["retest_expired"] += 1
                seq = None
            elif touched:
                ev = _m3_event(bars, i, seq, levels[bar_day], symbol, counts)
                seq = None
                if ev is not None:
                    events.append(ev)
                continue
        elif seq is not None:  # stage "sweep": wait for the MSS close
            broke = (bar.close < seq["swing"] if seq["side"] == "Sell"
                     else bar.close > seq["swing"])
            if broke:
                seq["stage"], seq["mss_i"] = "mss", i
                counts["mss"] += 1
            continue

        if seq is None and bar_day in levels:
            ph, pl = levels[bar_day]
            short = bar.high > ph and bar.close < ph
            long_ = bar.low < pl and bar.close > pl
            if short and long_:
                counts["dual_skipped"] += 1
                continue
            if not (short or long_):
                continue
            side = "Sell" if short else "Buy"
            counts["sweep_candidates"] += 1
            hn = bisect_right(h1_close, bar_close)
            dn = bisect_right(d1_close, bar_close)
            hs = h1_state[hn - 1] if hn else 0
            ds = d1_state[dn - 1] if dn else 0
            if hs == 0 or (ds != 0 and ds != hs) \
                    or (side == "Sell") != (hs == -1):
                counts["no_direction"] += 1
                continue
            swing = day_swing_low if short else day_swing_high
            if swing is None:
                counts["no_swing"] += 1
                continue
            seq = {"stage": "sweep", "side": side, "sweep_i": i,
                   "swing": swing, "extreme": bar.high if short else bar.low}
    return events, counts


def _m3_event(bars, i, seq, levels, symbol, counts):
    ph, pl = levels
    mid = (ph + pl) / 2
    side, entry, stop = seq["side"], seq["swing"], seq["extreme"]
    risk = abs(stop - entry)
    if side == "Sell":
        tp1, tp2 = mid, pl
        geometry = risk > 0 and stop > entry and tp1 < entry and tp2 < entry
    else:
        tp1, tp2 = mid, ph
        geometry = risk > 0 and stop < entry and tp1 > entry and tp2 > entry
    if not geometry:
        counts["geometry_rejected"] += 1
        return None
    rr2 = abs(tp2 - entry) / risk
    if rr2 < M3_MIN_TP2_R:
        counts["rr_rejected"] += 1
        return None
    counts["events"] += 1
    return SweepEvent("M3", symbol, i, bars[i].open_utc, side, entry, stop,
                      tp1, tp2, (("rr_tp2", str(rr2)),))


# --------------------------------------------------------------------------
# M1: H1 bias, M5 sweep then CHOCH, H1 FVG point of interest
# --------------------------------------------------------------------------

def _h1_fvgs(h1):
    """Three-candle H1 imbalances, as (known_at_index, side, low, high, bar_i).

    Bullish: low of the third candle above the high of the first. Bearish is the
    mirror. Known when the third candle closes.
    """
    out = []
    for c in range(2, len(h1)):
        a, third = h1[c - 2], h1[c]
        if third.low > a.high:
            out.append((c, 1, a.high, third.low))
        elif third.high < a.low:
            out.append((c, -1, third.high, a.low))
    return out


def detect_m1(bars, symbol="BTCUSDT"):
    """ST_LARGE_SMC_V1 events: H1 bias, M5 sweep, CHOCH within 12 bars.

    Contract transcription, with the interpretations marked:
    - swings are strict fractals with k=2 (known k bars late);
    - H1 bias = direction of the latest close-confirmed H1 break (k=2);
      D1 is context only and is not applied;
    - sweep: a closed M5 candle whose wick goes beyond the latest known M5
      swing (low for long, high for short) and whose close is back inside;
      the swing must have been confirmed before the sweep candle;
    - CHOCH: within 12 M5 candles after the sweep, the first close beyond the
      latest known opposing M5 swing (swing high for long). INTERPRETATION:
      the latest swing is read at the CHOCH candle, strict inequality; the
      5-point tie tolerance is not applied;
    - entry = CHOCH candle close; stop anchor = sweep candle extreme; buffer =
      max(1.5 * pip, 0.35 * ATR14 M5 Wilder) through the CHOCH candle; short
      adds the live spread, which bars do not carry, so it is 0 here;
    - point of interest: an H1 fair value gap of the trade's direction, not
      older than 7 days and not closed through, whose band widened by 0.5 *
      ATR14(H1) contains the sweep wick. INTERPRETATION of "near POI". The
      AG_ORDER_BLOCK_V1 model needs AG_ENTRY_DISPLACEMENT_V1, which is not
      defined in the contract text, so order blocks and the displacement test
      are not applied. This makes `near_poi` a partial, FVG-only stratum.
    - target for the RR>=2 stratum: only the contract's H1 fallback (nearest
      confirmed H1 k=2 swing strictly beyond entry); the primary external
      liquidity tier needs the engine's target model and is not implemented.
    One event per sweep; a sweep while a sequence is open is ignored.
    """
    k = M1_SWING_K
    pip = POINT[symbol] * 10
    atrs = atr_series(bars, M1_ATR_PERIOD)
    sh_flag, sl_flag = fractal_flags(bars, k)
    h1 = aggregate(bars, 60)
    h1_close = close_times(h1, 60)
    h1_state = structure_states(h1, k)
    h1_atr = atr_series(h1, M1_ATR_PERIOD)
    fvgs = _h1_fvgs(h1)
    h1_sh, h1_sl = fractal_flags(h1, k)

    counts = {"sweeps": 0, "no_bias": 0, "choch": 0, "choch_window_passed": 0,
              "atr_not_ready": 0, "invalid_stop": 0, "events": 0,
              "near_poi": 0, "rr_ok": 0}
    events = []
    last_sh = last_sl = None
    seq = None
    for i, bar in enumerate(bars):
        j = i - k
        known_sh, known_sl = last_sh, last_sl  # confirmed before this bar
        if j >= 0:
            if sh_flag[j]:
                last_sh = bars[j].high
            if sl_flag[j]:
                last_sl = bars[j].low
        bar_close = bar.open_utc + timedelta(minutes=M5_MINUTES)

        if seq is not None:
            if i - seq["i"] > M1_SWEEP_TO_CHOCH_BARS:
                counts["choch_window_passed"] += 1
                seq = None
            else:
                level = last_sh if seq["side"] == "Buy" else last_sl
                broke = level is not None and (
                    bar.close > level if seq["side"] == "Buy"
                    else bar.close < level)
                if broke:
                    counts["choch"] += 1
                    ev = _m1_event(bars, i, seq, atrs, pip, h1, h1_close, h1_atr,
                                   fvgs, h1_sh, h1_sl, symbol, counts)
                    seq = None
                    if ev is not None:
                        events.append(ev)
                continue

        hn = bisect_right(h1_close, bar_close)
        bias = h1_state[hn - 1] if hn else 0
        long_ = known_sl is not None and bar.low < known_sl < bar.close
        short = known_sh is not None and bar.high > known_sh > bar.close
        if long_ == short:  # neither, or an ambiguous dual-side candle
            continue
        counts["sweeps"] += 1
        side = "Buy" if long_ else "Sell"
        if bias == 0 or (side == "Buy") != (bias == 1):
            counts["no_bias"] += 1
            continue
        seq = {"i": i, "side": side,
               "extreme": bar.low if long_ else bar.high, "hn": hn}
    return events, counts


def _m1_event(bars, i, seq, atrs, pip, h1, h1_close, h1_atr, fvgs, h1_sh,
              h1_sl, symbol, counts):
    atr = atrs[i]
    if atr is None or atr <= 0:
        counts["atr_not_ready"] += 1
        return None
    entry = bars[i].close
    buffer = max(M1_BUFFER_PIP_MULT * pip, M1_BUFFER_ATR_MULT * atr)
    if seq["side"] == "Buy":
        stop = seq["extreme"] - buffer
        valid = stop < entry
    else:
        stop = seq["extreme"] + buffer
        valid = stop > entry
    if not valid:
        counts["invalid_stop"] += 1
        return None
    risk = abs(entry - stop)

    close_at = bars[i].open_utc + timedelta(minutes=M5_MINUTES)
    hn = bisect_right(h1_close, close_at)
    near = False
    if hn and h1_atr[hn - 1]:
        band = M1_NEAR_POI_ATR_MULT * h1_atr[hn - 1]
        want = 1 if seq["side"] == "Buy" else -1
        sweep_bar = bars[seq["i"]]
        for known, side, lo, hi in fvgs:
            if known >= hn or side != want:
                continue
            if close_at - h1_close[known] > timedelta(days=M1_POI_MAX_AGE_DAYS):
                continue
            # not closed through since it formed
            later = h1[known + 1:hn]
            if side == 1 and any(b.close < lo for b in later):
                continue
            if side == -1 and any(b.close > hi for b in later):
                continue
            if sweep_bar.low <= hi + band and sweep_bar.high >= lo - band:
                near = True
                break
    rr_ok = None
    target = _h1_fallback_target(h1, hn, entry, seq["side"], h1_sh, h1_sl)
    if target is not None:
        rr_ok = abs(target - entry) / risk >= M1_MIN_RR
    counts["events"] += 1
    counts["near_poi"] += int(near)
    counts["rr_ok"] += int(bool(rr_ok))
    return SweepEvent("M1", symbol, i, bars[i].open_utc, seq["side"], entry,
                      stop, None, target,
                      (("near_poi_fvg", near), ("rr_ok_h1_fallback", rr_ok)))


def _h1_fallback_target(h1, hn, entry, side, sh_flag, sl_flag, k=M1_SWING_K,
                        lookback=200):
    """Nearest confirmed H1 swing strictly beyond entry (contract fallback)."""
    best = None
    for j in range(max(0, hn - lookback), hn - k):
        if side == "Buy" and sh_flag[j] and h1[j].high > entry:
            if best is None or h1[j].high < best:
                best = h1[j].high
        if side == "Sell" and sl_flag[j] and h1[j].low < entry:
            if best is None or h1[j].low > best:
                best = h1[j].low
    return best
