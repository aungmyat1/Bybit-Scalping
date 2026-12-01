"""Reversal Zone — the rule set from "Scalping Trading For Beginners".

Rule source: the course transcript recorded in `docs/archive/PLAYBOOK.md` §20. The
method is a three-step checklist, not a single trigger:

1. **Reversal zone.** Price reaches a higher-timeframe support or resistance
   zone built from at least two major swings. Zones, not razor-thin lines.
2. **Trend shift or overextension.** Structure shows a shift (a failed breakout,
   or a break of the prior swing) or a sharp flush that has exhausted momentum.
3. **Micro confirmation.** A clean, non-choppy candle pattern at the zone: an
   engulfing candle, a higher low, or a double bottom.

Then: stop beyond the prior swing, target at least 2R.

Why this family is worth testing when the sweep rules were not: it is the only
rule set in this project that came from a practitioner describing a *complete*
method rather than a single pattern. It also targets 2R rather than 1R, which
matters because the cost is charged once per trade regardless of target - a 2R
target halves the cost drag in R terms.

The honest caveat, recorded in `docs/archive/SCALPING_REALITY.md`: the course trades
CME ES/NQ futures, where the round-trip cost is 0.03-0.08R. On BTCUSDT perps at
VIP0 the same stop distance costs 0.47R. The rule set is being tested on an
instrument whose cost structure is 6-15x worse than the one it was designed for.

Pure functions only. Bars are passed in; no clock, no network, no I/O.
"""
from __future__ import annotations

from decimal import Decimal

from ..scan import Decision, ReasonCode
from .opening_range_fade import Bar, ScanResult, Setup, StrategyError, atr, finalise

# A zone needs at least two touches to be a zone rather than a line.
MIN_TOUCHES = 2
# How close two swings must be to count as the same zone, in ATR.
ZONE_TOLERANCE_ATR = Decimal("0.25")
# The confirmation candle must close back into the zone's direction by this much.
MIN_CONFIRM_ATR = Decimal("0.10")
MIN_RR = Decimal("2")
MAX_STOP_ATR = Decimal("2.5")


def swing_points(bars, lookback=2):
    """Local highs and lows, as (index, price, kind).

    A swing high is a bar whose high exceeds the `lookback` bars on each side.
    This is the standard fractal definition and it is deliberately causal: the
    swing at index `i` is only knowable at `i + lookback`, which the caller must
    respect by only using swings that are already confirmed.
    """
    bars = list(bars)
    out = []
    for i in range(lookback, len(bars) - lookback):
        window = bars[i - lookback:i + lookback + 1]
        high = bars[i].high
        low = bars[i].low
        if all(b.high <= high for b in window) and \
                sum(1 for b in window if b.high == high) == 1:
            out.append((i, high, "high"))
        if all(b.low >= low for b in window) and \
                sum(1 for b in window if b.low == low) == 1:
            out.append((i, low, "low"))
    return out


def find_zones(bars, atr_value, lookback=2, tolerance_atr=ZONE_TOLERANCE_ATR,
               min_touches=MIN_TOUCHES):
    """Cluster swing points into zones with at least `min_touches` members.

    Returns a list of (kind, low, high, touches). A zone is a band, not a line:
    the course is explicit that razor-thin levels are noise.
    """
    if atr_value is None or atr_value <= 0:
        return []
    tolerance = atr_value * tolerance_atr
    swings = swing_points(bars, lookback)
    zones = []
    for kind in ("high", "low"):
        prices = sorted(p for _, p, k in swings if k == kind)
        cluster = []
        for price in prices:
            if cluster and price - cluster[0] > tolerance:
                if len(cluster) >= min_touches:
                    zones.append((kind, cluster[0], cluster[-1], len(cluster)))
                cluster = []
            cluster.append(price)
        if len(cluster) >= min_touches:
            zones.append((kind, cluster[0], cluster[-1], len(cluster)))
    return zones


def structure_shifted(bars, lookback=2):
    """Whether the most recent confirmed swing broke the prior one.

    A higher high after a lower high is an upward shift; a lower low after a
    higher low is a downward shift. Returns "up", "down" or None.
    """
    swings = swing_points(bars, lookback)
    highs = [p for _, p, k in swings if k == "high"]
    lows = [p for _, p, k in swings if k == "low"]
    if len(highs) >= 2 and highs[-1] > highs[-2]:
        return "up"
    if len(lows) >= 2 and lows[-1] < lows[-2]:
        return "down"
    return None


def confirmation_candle(bars, side, atr_value, min_confirm=MIN_CONFIRM_ATR):
    """The last bar confirms in `side`'s direction.

    A bullish confirmation is an engulfing or strong-bodied close above the
    prior bar's high; a bearish one is the mirror. The course names engulfing
    candles, higher lows and double bottoms; this implements the engulfing and
    strong-close forms, which are the two that can be tested mechanically.
    """
    if atr_value is None or atr_value <= 0 or len(bars) < 2:
        return False
    prior, last = bars[-2], bars[-1]
    floor = atr_value * min_confirm
    if side == "Buy":
        engulfing = last.close > prior.high and last.open <= prior.close
        strong = last.close > prior.high and (last.close - last.open) >= floor
        return bool(engulfing or strong)
    engulfing = last.close < prior.low and last.open >= prior.close
    strong = last.close < prior.low and (last.open - last.close) >= floor
    return bool(engulfing or strong)


def build_setup(bars, zone, atr_value, min_rr=MIN_RR,
                max_stop_atr=MAX_STOP_ATR):
    """Stop beyond the zone, target `min_rr` times the risk.

    The stop goes beyond the zone band, not beyond the confirmation candle's
    wick: the zone is the structural level, and a stop inside it would be
    stopped by the same test that created the setup.
    """
    kind, low, high, _touches = zone
    entry = bars[-1].close
    if kind == "low":
        side = "Buy"
        stop = low
        risk = entry - stop
        if risk <= 0:
            return None, "stop_not_below_entry"
        target = entry + risk * min_rr
    else:
        side = "Sell"
        stop = high
        risk = stop - entry
        if risk <= 0:
            return None, "stop_not_above_entry"
        target = entry - risk * min_rr
    if atr_value is not None and atr_value > 0 and risk > atr_value * max_stop_atr:
        return None, f"stop_too_wide ({risk / atr_value:.2f} ATR)"
    setup = Setup(side=side, entry=entry, stop=stop, target=target,
                  sweep_extreme=stop, range_high=high, range_low=low,
                  bars_to_reversal=1)
    if setup.rr < min_rr:
        return None, f"rr_below_min ({setup.rr:.2f} < {min_rr})"
    return setup, "ok"


def scan(bars, *, bid=None, ask=None, win_prob=None, atr_period=14,
         lookback=2, min_rr=MIN_RR, min_touches=MIN_TOUCHES,
         tolerance_atr=ZONE_TOLERANCE_ATR, atr_value=None, max_bars=200,
         **_ignored):
    """Run the three-step checklist over the bars closed so far.

    `max_bars` bounds the history the zone search sees. A zone is a recent
    structural feature; scanning the whole history is both wrong (a level from
    a thousand bars ago is not the level price is testing) and quadratic, which
    made a full walk-forward take minutes per fold.
    """
    bars = list(bars)
    if len(bars) < lookback * 2 + 3:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "not enough closed bars")
    if max_bars and len(bars) > max_bars:
        bars = bars[-max_bars:]

    if atr_value is None:
        atr_value = atr(bars, atr_period)
    if atr_value is None:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "insufficient_data")

    # Step 1: is price at a zone?
    zones = find_zones(bars, atr_value, lookback, tolerance_atr, min_touches)
    if not zones:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          "no zone with enough touches")

    last = bars[-1]
    at_zone = [z for z in zones
               if z[1] <= last.close <= z[2]
               or abs(last.close - z[1]) <= atr_value * tolerance_atr
               or abs(last.close - z[2]) <= atr_value * tolerance_atr]
    if not at_zone:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          "price is not at a zone")

    # Step 2: has structure shifted, or is the move overextended?
    shift = structure_shifted(bars, lookback)
    if shift is None:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          "no structure shift")

    # Step 3: does the last bar confirm in the shift's direction?
    side = "Buy" if shift == "up" else "Sell"
    if not confirmation_candle(bars, side, atr_value):
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          "no confirmation candle")

    # The zone must be on the correct side of the trade.
    matching = [z for z in at_zone
                if (side == "Buy" and z[0] == "low")
                or (side == "Sell" and z[0] == "high")]
    if not matching:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          "the zone is on the wrong side of the shift")

    setup, why = build_setup(bars, matching[0], atr_value, min_rr)
    if setup is None:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP, why)

    return finalise(setup, bid=bid, ask=ask, win_prob=win_prob)
