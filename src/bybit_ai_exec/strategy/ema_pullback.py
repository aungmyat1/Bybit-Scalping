"""EMA Trend Pullback with RSI filter.

Rule source: docs/PLAYBOOK.md section 1, strategy S2.

Thesis: in a clean intraday trend, a pullback into the 9/21 EMA zone that is not
exhausted will resume in the trend direction. This is a continuation rule, the
structural opposite of the Opening Range Fade, so a negative result here says
something different about the market.

Pure functions only. Bars are passed in; no clock, no network, no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from ..scan import Decision, ReasonCode
from .opening_range_fade import Bar, StrategyError, _d

# Defaults from the source plan. Every one is a parameter.
FAST_EMA = 9
SLOW_EMA = 21
BIAS_EMA = 50
RSI_PERIOD = 14
RSI_OVERBOUGHT = Decimal("70")
RSI_OVERSOLD = Decimal("30")
MIN_RR = Decimal("1.5")
STOP_BUFFER_ATR = Decimal("0.25")
# A stop wider than this many ATRs is no longer a scalp: the target it implies
# is further than an intraday pullback usually travels.
MAX_STOP_ATR = Decimal("2.0")


@dataclass(frozen=True)
class Setup:
    side: str
    entry: Decimal
    stop: Decimal
    target: Decimal
    fast_ema: Decimal
    slow_ema: Decimal
    rsi: Decimal

    @property
    def stop_distance(self):
        return abs(self.entry - self.stop)

    @property
    def reward_distance(self):
        return abs(self.target - self.entry)

    @property
    def rr(self):
        dist = self.stop_distance
        return self.reward_distance / dist if dist else Decimal("0")


@dataclass(frozen=True)
class ScanResult:
    decision: Decision
    reason_code: ReasonCode
    detail: str = ""
    setup: Setup | None = None


def ema(values, period):
    """Exponential moving average. Returns the full series, seeded with an SMA."""
    if period <= 0:
        raise StrategyError("period must be positive")
    values = [_d(v, "value") for v in values]
    if len(values) < period:
        return []
    seed = sum(values[:period]) / period
    multiplier = Decimal(2) / Decimal(period + 1)
    out = [seed]
    for value in values[period:]:
        out.append((value - out[-1]) * multiplier + out[-1])
    return out


def rsi(closes, period=RSI_PERIOD):
    """Wilder's RSI. Returns the full series aligned to the input tail."""
    if period <= 0:
        raise StrategyError("period must be positive")
    closes = [_d(c, "close") for c in closes]
    if len(closes) < period + 1:
        return []
    gains, losses = [], []
    for prev, cur in zip(closes, closes[1:]):
        delta = cur - prev
        gains.append(max(delta, Decimal("0")))
        losses.append(max(-delta, Decimal("0")))
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    out = []
    for index in range(period, len(gains) + 1):
        if index > period:
            avg_gain = (avg_gain * (period - 1) + gains[index - 1]) / period
            avg_loss = (avg_loss * (period - 1) + losses[index - 1]) / period
        if avg_loss == 0:
            out.append(Decimal("100"))
        else:
            rs = avg_gain / avg_loss
            out.append(Decimal("100") - (Decimal("100") / (Decimal("1") + rs)))
    return out


def atr(bars, period=14):
    """Wilder's ATR over closed bars."""
    bars = list(bars)
    if len(bars) < period + 1:
        return None
    ranges = []
    for prev, cur in zip(bars, bars[1:]):
        ranges.append(max(cur.high - cur.low,
                          abs(cur.high - prev.close),
                          abs(cur.low - prev.close)))
    value = sum(ranges[:period]) / period
    for tr in ranges[period:]:
        value = (value * (period - 1) + tr) / period
    return value


def scan(bars, *, min_rr=MIN_RR, fast=FAST_EMA, slow=SLOW_EMA,
         bias_period=BIAS_EMA, rsi_period=RSI_PERIOD,
         stop_buffer_atr=STOP_BUFFER_ATR, max_stop_atr=MAX_STOP_ATR):
    """Run the rule over one session's bars.

    Gates, in order:
      1. 1H-equivalent bias: price on the correct side of the slow EMA.
      2. Pullback: the last bar's low/high touched the 9/21 zone.
      3. RSI not exhausted.
      4. Rejection: the bar closed back in the trend direction.
    """
    bars = list(bars)
    if len(bars) < max(slow, bias_period, rsi_period) + 2:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "not enough closed bars")

    closes = [b.close for b in bars]
    fast_series = ema(closes, fast)
    slow_series = ema(closes, slow)
    bias_series = ema(closes, bias_period)
    rsi_series = rsi(closes, rsi_period)
    atr_value = atr(bars, 14)
    if not (fast_series and slow_series and bias_series and rsi_series):
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "indicator warmup incomplete")
    if atr_value is None or atr_value <= 0:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "ATR unavailable")

    last = bars[-1]
    fast_now, slow_now = fast_series[-1], slow_series[-1]
    bias_now, rsi_now = bias_series[-1], rsi_series[-1]

    # Gate 1: directional bias.
    if last.close > bias_now and fast_now > slow_now:
        side = "Buy"
    elif last.close < bias_now and fast_now < slow_now:
        side = "Sell"
    else:
        return ScanResult(Decision.NO_SETUP, ReasonCode.BIAS_NEUTRAL,
                          "no clean trend bias")

    # Gate 2: the bar must have traded into the 9/21 zone.
    zone_low, zone_high = min(fast_now, slow_now), max(fast_now, slow_now)
    touched = last.low <= zone_high and last.high >= zone_low
    if not touched:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          "no pullback into the 9/21 zone")

    # Gate 3: RSI must not be exhausted.
    if side == "Buy" and rsi_now > RSI_OVERBOUGHT:
        return ScanResult(Decision.NO_SETUP, ReasonCode.EXTENDED,
                          f"RSI {rsi_now:.1f} overbought")
    if side == "Sell" and rsi_now < RSI_OVERSOLD:
        return ScanResult(Decision.NO_SETUP, ReasonCode.EXTENDED,
                          f"RSI {rsi_now:.1f} oversold")

    # Gate 4: rejection candle closing in the trend direction.
    if side == "Buy" and last.close <= last.open:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          "no bullish rejection close")
    if side == "Sell" and last.close >= last.open:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          "no bearish rejection close")

    entry = last.close
    buffer = atr_value * stop_buffer_atr
    if side == "Buy":
        stop = min(last.low, zone_low) - buffer
        risk = entry - stop
        if risk <= 0:
            return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                              "stop not below entry")
        target = entry + risk * min_rr
    else:
        stop = max(last.high, zone_high) + buffer
        risk = stop - entry
        if risk <= 0:
            return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                              "stop not above entry")
        target = entry - risk * min_rr

    setup = Setup(side=side, entry=entry, stop=stop, target=target,
                  fast_ema=fast_now, slow_ema=slow_now, rsi=rsi_now)
    # The target is built at min_rr by construction, so an RR comparison here
    # would be dead code. The real constraint from the playbook is that the
    # stop must not be so wide that the trade is no longer a scalp.
    if setup.stop_distance > atr_value * max_stop_atr:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          f"stop_too_wide ({setup.stop_distance / atr_value:.2f} ATR)")
    return ScanResult(Decision.TICKET, ReasonCode.SETUP_FOUND,
                      f"{side} pullback, RSI {rsi_now:.1f}, RR {setup.rr:.2f}",
                      setup)
