"""Six-phase decision funnel for B1, ported from ag-edgelab FUNNEL_MODEL.

CONTEXT -> LOCATION -> TRIGGER -> RISK -> EXECUTION -> OUTCOME

Every scanned bar is a candidate. Each candidate passes rules in order until
its FIRST reject, which is logged with a phase and a reason code. A candidate
that passes EXECUTION becomes a trade with an OUTCOME.

REPORT-ONLY. The gating rules here are exactly B1's frozen rules (the same
decisions `scripts/backtest_trend.backtest` makes; a test asserts the trades
are identical). Rules marked `gating=False` are diagnostic tags only: they
never reject a candidate, because adding them would be a new rule.

Flow is not quality (FUNNEL_MODEL.md): a selective rule may be good or bad.
The per-rule PASS/FAIL expectancy is the second view. For the gating EMA
filter, FAIL expectancy uses counterfactual outcomes of the rejected breakouts
(simulated with the same stop and exit, ignoring position occupancy); those
are hypothetical and never trades.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from bybit_ai_exec.b1_walkforward import _donchian_series, _ema_series
from bybit_ai_exec.gates import V0_MAX_COST_R
from bybit_ai_exec.strategy.trend_following import (
    EMA_PERIOD,
    ENTRY_LOOKBACK,
    EXIT_LOOKBACK,
)

PHASES = ("CONTEXT", "LOCATION", "TRIGGER", "RISK", "EXECUTION", "OUTCOME")

# Reason codes (closed vocabulary).
IN_POSITION = "IN_POSITION"
HISTORY_NOT_READY = "HISTORY_NOT_READY"
NO_BREAKOUT = "NO_BREAKOUT"
AGAINST_EMA = "AGAINST_EMA"
NON_POSITIVE_RISK = "NON_POSITIVE_RISK"

# Gating rules, in order, with their phase. Each is a frozen B1 rule.
RULES = (
    ("CONTEXT", "FLAT_V1", True, "one position at a time (backtest)"),
    ("CONTEXT", "HISTORY_READY_V1", True, "entry channel defined"),
    ("LOCATION", "DONCHIAN55_BREAKOUT_V1", True, "close beyond prior 55-bar channel"),
    ("TRIGGER", "EMA200_ALIGNED_V1", True, "close on the breakout side of EMA(200)"),
    ("RISK", "STOP_POSITIVE_V1", True, "stop distance > 0"),
    ("RISK", "COST_WITHIN_V0_CAP", False, "cost_r <= V0 cap (diagnostic tag only)"),
    ("EXECUTION", "FILL_AT_SIGNAL_CLOSE_V1", True, "B1-C: assumed filled"),
    ("OUTCOME", "EXIT_STOP_OR_TRAIL20_V1", True, "stop touch or 20-bar trail"),
)


@dataclass
class Candidate:
    index: int
    phase_reached: str
    rejected: bool
    reason: str | None = None
    side: str | None = None
    tags: dict = field(default_factory=dict)
    r: Decimal | None = None           # trade R (taken) or None
    hypothetical_r: Decimal | None = None  # counterfactual for AGAINST_EMA


def signal_series(bars, *, entry_lookback=ENTRY_LOOKBACK,
                  ema_period=EMA_PERIOD, require_filter=True):
    """B1 signal decision at every index: 'Buy', 'Sell' or None.

    Position occupancy is ignored here; this is the pure signal path that the
    causality attacks target. Index i uses bars[0..i] only (by construction of
    the series), which robustness.causality_attacks verifies empirically.
    """
    closes = [b.close for b in bars]
    ema = _ema_series(closes, ema_period)
    chan = _donchian_series([b.high for b in bars], [b.low for b in bars],
                            entry_lookback)
    out = [None] * len(bars)
    for i in range(len(bars)):
        if chan[i] is None:
            continue
        upper, lower = chan[i]
        if closes[i] > upper:
            side = "Buy"
        elif closes[i] < lower:
            side = "Sell"
        else:
            continue
        if require_filter and not ((closes[i] > ema[i]) if side == "Buy"
                                   else (closes[i] < ema[i])):
            continue
        out[i] = side
    return out


def _exit(bars, index, side, stop, exit_channel):
    for j in range(index + 1, len(bars)):
        bar = bars[j]
        ch = exit_channel[j]
        if side == "Buy":
            if bar.low <= stop:
                return j, stop, "STOP"
            if ch is not None and bar.close < ch[1]:
                return j, bar.close, "TRAIL"
        else:
            if bar.high >= stop:
                return j, stop, "STOP"
            if ch is not None and bar.close > ch[0]:
                return j, bar.close, "TRAIL"
    return len(bars) - 1, bars[-1].close, "OPEN_AT_END"


def run_funnel(bars, *, rt_cost, entry_lookback=ENTRY_LOOKBACK,
               exit_lookback=EXIT_LOOKBACK, ema_period=EMA_PERIOD):
    """Walk B1 through the funnel. Returns (candidates, trades).

    `trades` has the same dict shape as backtest_trend.backtest, plus
    `exit_type` and `cost_r`.
    """
    closes = [b.close for b in bars]
    ema = _ema_series(closes, ema_period)
    highs = [b.high for b in bars]
    lows = [b.low for b in bars]
    entry_ch = _donchian_series(highs, lows, entry_lookback)
    exit_ch = _donchian_series(highs, lows, exit_lookback)

    candidates, trades = [], []
    index = max(entry_lookback, ema_period) + 10
    while index < len(bars) - 1:
        if entry_ch[index] is None:
            candidates.append(Candidate(index, "CONTEXT", True, HISTORY_NOT_READY))
            index += 1
            continue
        upper, lower = entry_ch[index]
        entry = closes[index]
        if entry > upper:
            side, stop = "Buy", lower
        elif entry < lower:
            side, stop = "Sell", upper
        else:
            candidates.append(Candidate(index, "LOCATION", True, NO_BREAKOUT))
            index += 1
            continue
        risk = abs(entry - stop)
        aligned = (entry > ema[index]) if side == "Buy" else (entry < ema[index])
        if not aligned:
            hyp = None
            if risk > 0:
                j, px, _t = _exit(bars, index, side, stop, exit_ch)
                move = (px - entry) if side == "Buy" else (entry - px)
                hyp = move / risk - rt_cost / (risk / entry)
            candidates.append(Candidate(index, "TRIGGER", True, AGAINST_EMA,
                                        side=side, hypothetical_r=hyp))
            index += 1
            continue
        if risk <= 0:
            candidates.append(Candidate(index, "RISK", True, NON_POSITIVE_RISK,
                                        side=side))
            index += 1
            continue
        cost_r = rt_cost / (risk / entry)
        tags = {"COST_WITHIN_V0_CAP": cost_r <= V0_MAX_COST_R}
        j, px, exit_type = _exit(bars, index, side, stop, exit_ch)
        move = (px - entry) if side == "Buy" else (entry - px)
        r = move / risk - cost_r
        candidates.append(Candidate(index, "OUTCOME", False, None, side=side,
                                    tags=tags, r=r))
        trades.append({
            "side": side, "r": r, "stop_frac": risk / entry,
            "bars_held": j - index, "entry_utc": bars[index].open_utc,
            "exit_type": exit_type, "cost_r": cost_r,
        })
        # Bars index+1..j are spent inside the trade: logged, never scanned.
        for k in range(index + 1, min(j + 1, len(bars) - 1)):
            candidates.append(Candidate(k, "CONTEXT", True, IN_POSITION))
        index = j + 1
    return candidates, trades


def _mean(values):
    return (sum(values, Decimal(0)) / len(values)) if values else None


def _win(values):
    return (Decimal(sum(1 for v in values if v > 0)) / len(values)) if values else None


def flow_table(candidates):
    """Per phase: input, rejected-here (by reason), passed, flow_pct."""
    rows = []
    remaining = len(candidates)
    for phase in PHASES[:-1]:
        here = [c for c in candidates if c.rejected and c.phase_reached == phase]
        reasons = {}
        for c in here:
            reasons[c.reason] = reasons.get(c.reason, 0) + 1
        passed = remaining - len(here)
        rows.append({
            "phase": phase, "input": remaining, "rejected": len(here),
            "reasons": reasons, "passed": passed,
            "flow_pct": (Decimal(passed) * 100 / remaining) if remaining else None,
        })
        remaining = passed
    return rows


def rule_expectancy(candidates, trades):
    """PASS/FAIL expectancy per rule where both sides are measurable.

    EMA200_ALIGNED_V1: PASS = taken trades; FAIL = counterfactual outcomes of
    against-EMA breakouts (hypothetical). COST_WITHIN_V0_CAP and side and exit
    type: split of taken trades. REPORT-ONLY.
    """
    taken = [t["r"] for t in trades]
    against = [c.hypothetical_r for c in candidates
               if c.reason == AGAINST_EMA and c.hypothetical_r is not None]
    cost_pass = [t["r"] for t in trades if t["cost_r"] <= V0_MAX_COST_R]
    cost_fail = [t["r"] for t in trades if t["cost_r"] > V0_MAX_COST_R]

    def row(rule, p, f, note):
        return {"rule": rule, "pass_n": len(p), "pass_mean": _mean(p),
                "pass_win": _win(p), "fail_n": len(f), "fail_mean": _mean(f),
                "fail_win": _win(f), "note": note}

    return [
        row("EMA200_ALIGNED_V1", taken, against,
            "FAIL side is counterfactual (not trades)"),
        row("COST_WITHIN_V0_CAP", cost_pass, cost_fail,
            "diagnostic tag, not a gating rule"),
    ]
