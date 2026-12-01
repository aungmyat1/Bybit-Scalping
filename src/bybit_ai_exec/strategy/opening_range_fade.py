"""Opening Range Fade — liquidity sweep of the session opening range.

Rule source: "This Liquidity Scalping Strategy Will Transform Your Day Trading"
(The Secret Mindset / Trade FX), steps 1-6. Recorded in docs/archive/PLAYBOOK.md §9.

The thesis: most opening-range breakouts fail. Price pushes out of the range
into a nearby liquidity pool, fails to hold, and rotates back inside. The trade
is the fade of that failed breakout, not the breakout.

Pure functions only. Bars are passed in; no clock, no network, no I/O. This is
what keeps the module testable and what the import guard enforces.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from ..costs import (
    CostError,
    check_spread_gate,
    check_stop_viability,
    evaluate,
    round_trip_cost,
)
from ..scan import Decision, ReasonCode

# Defaults from the source plan. Every one is a parameter, none is magic.
OPENING_RANGE_BARS = 1        # one 5-minute candle defines the range
REVERSAL_MAX_BARS = 10        # must rotate back within ~5-10 candles
MIN_RR = Decimal("2")         # target ~2R
MIN_RANGE_TO_ATR = Decimal("0.15")   # range must be small vs ATR to have room
MAX_RANGE_TO_ATR = Decimal("0.85")   # ...but not so small it is noise


class StrategyError(ValueError):
    pass


def _d(value, field):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise StrategyError(f"{field}: invalid numeric value") from None
    if not parsed.is_finite():
        raise StrategyError(f"{field}: must be finite")
    return parsed


@dataclass(frozen=True)
class Bar:
    """One closed candle. `open_utc` is the bar's open time, always UTC."""

    open_utc: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal

    def __post_init__(self):
        if not isinstance(self.open_utc, datetime):
            raise StrategyError("open_utc must be a datetime")
        if self.open_utc.tzinfo is None:
            raise StrategyError("open_utc must be timezone-aware")
        object.__setattr__(self, "open_utc", self.open_utc.astimezone(timezone.utc))
        for name in ("open", "high", "low", "close"):
            object.__setattr__(self, name, _d(getattr(self, name), name))
        if self.high < self.low:
            raise StrategyError("high must not be below low")
        if not (self.low <= self.open <= self.high):
            raise StrategyError("open must lie within [low, high]")
        if not (self.low <= self.close <= self.high):
            raise StrategyError("close must lie within [low, high]")


@dataclass(frozen=True)
class OpeningRange:
    high: Decimal
    low: Decimal
    start_utc: datetime
    end_utc: datetime

    @property
    def width(self):
        return self.high - self.low

    @property
    def mid(self):
        return (self.high + self.low) / 2


@dataclass(frozen=True)
class Setup:
    """A confirmed fade. `side` is the direction of the trade, not the sweep."""

    side: str
    entry: Decimal
    stop: Decimal
    target: Decimal
    sweep_extreme: Decimal
    range_high: Decimal
    range_low: Decimal
    bars_to_reversal: int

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
    """What the strategy concluded. Mirrors scan.DecisionRecord's vocabulary."""

    decision: Decision
    reason_code: ReasonCode
    detail: str = ""
    setup: Setup | None = None
    _finalise_token: object = field(default=None, repr=False, compare=False)

    def __post_init__(self):
        if self.decision is Decision.TICKET and self._finalise_token is not _FINALISE_TOKEN:
            raise StrategyError("TICKET results must be created by finalise()")


_FINALISE_TOKEN = object()


def atr(bars, period=14):
    """Wilder's ATR over closed bars. Returns None when there is too little data."""
    if period <= 0:
        raise StrategyError("period must be positive")
    bars = list(bars)
    if len(bars) < period + 1:
        return None
    ranges = []
    for prev, cur in zip(bars, bars[1:]):
        tr = max(cur.high - cur.low,
                 abs(cur.high - prev.close),
                 abs(cur.low - prev.close))
        ranges.append(tr)
    # Wilder smoothing: seed with the simple mean, then recurse.
    value = sum(ranges[:period]) / period
    for tr in ranges[period:]:
        value = (value * (period - 1) + tr) / period
    return value


def true_range(prev, cur):
    """One bar's true range. The unit `atr` and `atr_step` both build on."""
    return max(cur.high - cur.low,
               abs(cur.high - prev.close),
               abs(cur.low - prev.close))


def atr_step(previous_atr, prev, cur, period=14):
    """Advance a Wilder ATR by one bar.

    Wilder smoothing is recursive, so the value at bar N depends only on the
    value at bar N-1 and the new true range. Recomputing the whole series for
    every bar is O(n) per bar and O(n^2) over a walk-forward, which is why a
    full-history scan of M15 bars took minutes instead of seconds.

    `previous_atr` must be the ATR at `prev`, not at `cur`.
    """
    if period <= 0:
        raise StrategyError("period must be positive")
    if previous_atr is None:
        return None
    return (previous_atr * (period - 1) + true_range(prev, cur)) / period


def atr_series(bars, period=14):
    """The ATR at every bar index, computed once in O(n).

    Index `i` holds the ATR as of `bars[i]`, or None where there is not yet
    enough history. A caller that needs the ATR at many points should use this
    rather than calling `atr` repeatedly.
    """
    if period <= 0:
        raise StrategyError("period must be positive")
    bars = list(bars)
    out = [None] * len(bars)
    if len(bars) < period + 1:
        return out
    ranges = [true_range(prev, cur) for prev, cur in zip(bars, bars[1:])]
    value = sum(ranges[:period]) / period
    out[period] = value
    for index in range(period + 1, len(bars)):
        value = (value * (period - 1) + ranges[index - 1]) / period
        out[index] = value
    return out


def opening_range(bars, count=OPENING_RANGE_BARS):
    """High/low of the first `count` closed bars of the session."""
    if count <= 0:
        raise StrategyError("count must be positive")
    window = list(bars)[:count]
    if len(window) < count:
        return None
    return OpeningRange(
        high=max(b.high for b in window),
        low=min(b.low for b in window),
        start_utc=window[0].open_utc,
        end_utc=window[-1].open_utc,
    )


def range_is_tradeable(rng, atr_value,
                       min_ratio=MIN_RANGE_TO_ATR,
                       max_ratio=MAX_RANGE_TO_ATR):
    """Step 1: the range must be small enough to expand, large enough to matter.

    A range near the full ATR has no room left; a range near zero is noise.
    """
    if rng is None or atr_value is None or atr_value <= 0:
        return False, "insufficient_data"
    ratio = rng.width / atr_value
    if ratio < min_ratio:
        return False, f"range_too_tight ({ratio:.3f} of ATR)"
    if ratio > max_ratio:
        return False, f"range_too_wide ({ratio:.3f} of ATR)"
    return True, f"range_to_atr={ratio:.3f}"


def find_sweep(bars, rng, max_bars=REVERSAL_MAX_BARS, range_bars=OPENING_RANGE_BARS,
               trigger_only=False):
    """Step 4-5: a bar that pierces the range and closes back inside it.

    Returns (side, sweep_extreme, bars_after_range, index) or None.

    A bullish fade follows a sweep *below* the range low that closes back above
    it: sell-side liquidity was taken and price rejected the break. A bearish
    fade is the mirror.

    `trigger_only` restricts the search to the final bar. A live runner must
    set it: the session grows one bar at a time, so a sweep found at offset 1
    is still "in the window" many bars later, and acting on it would enter at a
    price that no longer exists. The calibration leaves it False because it
    walks the session forward and scores each sweep once.
    """
    bars = list(bars)
    if len(bars) <= range_bars:
        return None
    if trigger_only:
        offset = len(bars) - 1 - range_bars
        if offset < 0 or offset >= max_bars:
            return None
        bar = bars[-1]
        if bar.low < rng.low and bar.close > rng.low:
            return "Buy", bar.low, offset + 1, len(bars) - 1
        if bar.high > rng.high and bar.close < rng.high:
            return "Sell", bar.high, offset + 1, len(bars) - 1
        return None
    tail = bars[range_bars:range_bars + max_bars]
    # Earliest first: a live runner acts on the first sweep it sees, and cannot
    # know that a later one is coming. Scanning backwards would pick the most
    # recent sweep in the window, which is look-ahead.
    for offset, bar in enumerate(tail):
        if bar.low < rng.low and bar.close > rng.low:
            return "Buy", bar.low, offset + 1, range_bars + offset
        if bar.high > rng.high and bar.close < rng.high:
            return "Sell", bar.high, offset + 1, range_bars + offset
    return None


def build_setup(bars, rng, sweep, min_rr=MIN_RR, range_bars=OPENING_RANGE_BARS):
    """Step 6: stop beyond the sweep extreme, target 2R, reject a wide stop."""
    side, extreme, bars_to_reversal, _ = sweep
    bars = list(bars)
    entry = bars[range_bars + bars_to_reversal - 1].close
    if side == "Buy":
        stop = extreme
        risk = entry - stop
        if risk <= 0:
            return None, "stop_not_below_entry"
        target = entry + risk * min_rr
    else:
        stop = extreme
        risk = stop - entry
        if risk <= 0:
            return None, "stop_not_above_entry"
        target = entry - risk * min_rr
    setup = Setup(side=side, entry=entry, stop=stop, target=target,
                  sweep_extreme=extreme, range_high=rng.high,
                  range_low=rng.low, bars_to_reversal=bars_to_reversal)
    if setup.rr < min_rr:
        return None, f"rr_below_min ({setup.rr:.2f} < {min_rr})"
    return setup, "ok"


def finalise(setup, *, bid=None, ask=None, win_prob=None,
             entry_is_maker=True, exit_is_maker=True):
    """The mandatory gate every strategy must pass before emitting a TICKET.

    Extracted so no strategy can return a ticket without it. A strategy that
    builds its own ScanResult can forget the gate; one that calls this cannot.

    Order matters: the spread gate first (it is a market condition), then the
    stop-viability gate (it is a structural property of the setup), then the
    EV gate (which is meaningless if the cost alone exceeds the risk).
    """
    if bid is not None and ask is not None:
        spread = check_spread_gate(bid, ask, setup.stop_distance)
        if not spread.allowed:
            return ScanResult(Decision.BLOCKED, ReasonCode.SPREAD_TOO_WIDE,
                              f"{spread.reason} "
                              f"({spread.spread_pct_of_sl:.1f}% of SL)")

    viability = check_stop_viability(
        setup.entry, setup.stop,
        round_trip_cost(entry_is_maker=entry_is_maker,
                        exit_is_maker=exit_is_maker))
    if not viability.allowed:
        return ScanResult(Decision.BLOCKED, ReasonCode.COST_TOO_HIGH,
                          viability.reason)

    if win_prob is not None:
        try:
            verdict = evaluate(setup.entry, setup.stop, setup.rr, win_prob)
        except CostError as exc:
            return ScanResult(Decision.BLOCKED, ReasonCode.COST_TOO_HIGH, str(exc))
        if not verdict.passed:
            code = (ReasonCode.COST_TOO_HIGH
                    if verdict.reason.startswith("FEE_FLOOR")
                    else ReasonCode.NET_EV_NEGATIVE)
            return ScanResult(Decision.BLOCKED, code, verdict.reason)

    return ScanResult(Decision.TICKET, ReasonCode.SETUP_FOUND,
                      f"{setup.side} {setup.rr:.2f}R, cost "
                      f"{viability.cost_r:.2f}R", setup,
                      _finalise_token=_FINALISE_TOKEN)


def scan(bars, *, bid=None, ask=None, win_prob=None, atr_period=14,
         range_bars=OPENING_RANGE_BARS, max_bars=REVERSAL_MAX_BARS,
         min_rr=MIN_RR, min_ratio=MIN_RANGE_TO_ATR, max_ratio=MAX_RANGE_TO_ATR,
         atr_value=None, trigger_only=False):
    """Run the full rule set over one session's bars.

    Returns a ScanResult carrying the same Decision/ReasonCode vocabulary the
    scan layer records, so a strategy verdict is journaled without translation.

    `atr_value` lets a caller that holds more history than the session supply
    the ATR it computed over that history. A live runner has the warmup bars, so
    its ATR is not the session-only ATR; passing it in keeps the rule identical
    between live and calibration.
    """
    bars = list(bars)
    if len(bars) < range_bars + 1:
        return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE,
                          "not enough closed bars")

    rng = opening_range(bars, range_bars)
    if atr_value is None:
        atr_value = atr(bars, atr_period)
    ok, why = range_is_tradeable(rng, atr_value, min_ratio, max_ratio)
    if not ok:
        if why == "insufficient_data":
            return ScanResult(Decision.BLOCKED, ReasonCode.DATA_STALE, why)
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP, why)

    sweep = find_sweep(bars, rng, max_bars, range_bars,
                       trigger_only=trigger_only)
    if sweep is None:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP,
                          "no sweep of the opening range")

    setup, why = build_setup(bars, rng, sweep, min_rr, range_bars)
    if setup is None:
        return ScanResult(Decision.NO_SETUP, ReasonCode.NO_SETUP, why)

    return finalise(setup, bid=bid, ask=ask, win_prob=win_prob)
