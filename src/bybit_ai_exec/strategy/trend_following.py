"""B1: H4 trend following, Donchian entry and exit with a 200-EMA filter.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S2-0 and S2-3, candidate B1.

The plan's smoke baseline: 55-bar breakout entry, 20-bar exit, 200-EMA filter,
next-bar-open fills, 0.31% round-trip cost, no tuning. It produced 30 trades on
the included H4 file with mean gross +1.23% and net +0.92% per trade, and the
plan is explicit that thirty trades in one falling market cannot support any
claim — it shows B1 is worth testing properly and nothing more.

This module is the rule, not the test. It is deliberately the simplest thing
that could work, because the plan's whole point is that a simple rule tested
honestly beats a complex rule fitted to a window.

Why this family is worth testing at all, in the plan's own terms:

- The stop is near 1% or wider, so it clears the maker cost floor for most
  setups. That is the constraint that killed every scalping family.
- The holding period is days, so the round-trip cost is paid once per trade
  rather than once per hour.
- Trend following has a documented, if modest, premium in futures, and the
  mechanism (slow diffusion of information, hedging pressure) is not
  BTC-specific.

What it is not: a claim that it works. The gates decide that.

Pure functions over bars. No I/O, no network, no clock.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


class TrendError(ValueError):
    """A rule input that cannot be evaluated."""


def _d(value, field_name):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise TrendError(f"{field_name}: invalid numeric value") from None
    if not parsed.is_finite():
        raise TrendError(f"{field_name}: must be finite")
    return parsed


# The plan's declared parameters. Not tuned: these are the smoke baseline's
# numbers, kept so the test is a test of the plan's hypothesis rather than of a
# grid search.
ENTRY_LOOKBACK = 55
EXIT_LOOKBACK = 20
EMA_PERIOD = 200


@dataclass(frozen=True)
class TrendSetup:
    """One B1 signal: a breakout, with the filter's verdict attached.

    There is no `target`. The plan's exit is the 20-bar Donchian channel in the
    opposite direction, which is a *trailing* exit: a long leaves when price
    closes below the 20-bar low, and that level rises as the trend continues.
    Modelling it as a fixed target would be a different rule, and a worse one -
    it would cap the winners that pay for the losers.

    So the setup carries `exit_level`, the channel level that would trigger the
    exit at entry time, and the backtest walks it forward. The reward is
    whatever the trend gives, which is why this family has no fixed R:R and why
    its expectancy must be measured rather than computed.
    """

    side: str
    entry: Decimal
    stop: Decimal
    exit_level: Decimal
    breakout_level: Decimal
    ema: Decimal
    filtered: bool

    def __post_init__(self):
        if self.side not in ("Buy", "Sell"):
            raise TrendError("side must be Buy or Sell")
        for name in ("entry", "stop", "exit_level", "breakout_level", "ema"):
            object.__setattr__(self, name, _d(getattr(self, name), name))
        if self.side == "Buy" and not (self.stop < self.entry):
            raise TrendError("a Buy setup needs the stop below the entry")
        if self.side == "Sell" and not (self.stop > self.entry):
            raise TrendError("a Sell setup needs the stop above the entry")

    @property
    def stop_distance(self):
        return abs(self.entry - self.stop)


def ema(values, period=EMA_PERIOD):
    """Exponential moving average, seeded with the first value.

    Seeded rather than SMA-initialised because the caller passes a warmup and
    the seed's influence decays; a caller that passes too little warmup gets a
    number that is mostly seed, which is why `scan` refuses to run without it.
    """
    values = [_d(v, "value") for v in values]
    if not values:
        return None
    if period < 1:
        raise TrendError("period must be at least 1")
    alpha = Decimal(2) / (Decimal(period) + Decimal(1))
    current = values[0]
    for value in values[1:]:
        current = alpha * value + (Decimal(1) - alpha) * current
    return current


def donchian(bars, lookback):
    """The highest high and lowest low over the last `lookback` bars.

    Excludes the most recent bar, because the breakout is measured against the
    range *before* the bar that breaks it. Including it would make every bar its
    own breakout.
    """
    if lookback < 1:
        raise TrendError("lookback must be at least 1")
    window = list(bars)[-lookback - 1:-1]
    if len(window) < lookback:
        return None
    highs = [_d(b.high, "high") for b in window]
    lows = [_d(b.low, "low") for b in window]
    return max(highs), min(lows)


def scan(bars, *, entry_lookback=ENTRY_LOOKBACK, exit_lookback=EXIT_LOOKBACK,
         ema_period=EMA_PERIOD, require_filter=True, **_ignored):
    """Evaluate the last closed bar for a B1 signal.

    Returns `(setup, reason)`. A setup is returned only when the last bar closes
    beyond the Donchian channel; the EMA filter is recorded on the setup rather
    than silently dropping the signal, so a test can measure what the filter
    costs as well as what it buys.
    """
    bars = list(bars)
    need = max(entry_lookback, ema_period) + 2
    if len(bars) < need:
        return None, f"need {need} bars, have {len(bars)}"

    channel = donchian(bars, entry_lookback)
    if channel is None:
        return None, "not enough bars for the entry channel"
    upper, lower = channel

    last = bars[-1]
    close = _d(last.close, "close")
    ema_value = ema([b.close for b in bars], ema_period)
    if ema_value is None:
        return None, "no EMA"

    side = None
    level = None
    if close > upper:
        side, level = "Buy", upper
    elif close < lower:
        side, level = "Sell", lower
    else:
        return None, "no breakout"

    filtered = (close > ema_value) if side == "Buy" else (close < ema_value)
    if require_filter and not filtered:
        return None, f"breakout against the {ema_period}-EMA filter"

    # The stop is the opposite side of the channel, which is the plan's
    # "near 1% or wider" by construction: a 55-bar channel on H4 is wide.
    stop = lower if side == "Buy" else upper
    risk = abs(close - stop)
    if risk <= 0:
        return None, "zero stop distance"
    # The exit is the 20-bar channel, which is the plan's Donchian exit. For a
    # long it is the 20-bar *low*: the level whose breach ends the trade. It
    # sits below the entry by construction, which is why it is an exit level and
    # not a target.
    exit_channel = donchian(bars, exit_lookback)
    if exit_channel is None:
        return None, "not enough bars for the exit channel"
    exit_upper, exit_lower = exit_channel
    exit_level = exit_lower if side == "Buy" else exit_upper

    return TrendSetup(side=side, entry=close, stop=stop,
                      exit_level=exit_level, breakout_level=level,
                      ema=ema_value, filtered=filtered), "ok"


def exit_signal(bars, side, *, exit_lookback=EXIT_LOOKBACK):
    """Whether the Donchian exit has fired for an open position.

    The plan's exit is the 20-bar channel in the opposite direction, which is
    what makes the rule trend-following rather than target-taking: it stays in
    while the trend continues and leaves when the short channel turns.
    """
    if side not in ("Buy", "Sell"):
        raise TrendError("side must be Buy or Sell")
    channel = donchian(bars, exit_lookback)
    if channel is None:
        return False, "not enough bars for the exit channel"
    upper, lower = channel
    close = _d(bars[-1].close, "close")
    if side == "Buy":
        return close < lower, f"close {close} vs exit low {lower}"
    return close > upper, f"close {close} vs exit high {upper}"
