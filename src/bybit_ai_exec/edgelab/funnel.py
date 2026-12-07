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

# The stable rule-id vocabulary (EDGELAB_PORT.md section 1). The MT5 EA exports
# these ids in `B1_funnel_<symbol>.csv`, so parity can compare per-bar rejects
# without translating. A Python reason code maps to exactly one rule id; the
# mapping is the contract between the two implementations.
RULE_IDS = {
    IN_POSITION: "FLAT_V1",
    HISTORY_NOT_READY: "HISTORY_READY_V1",
    NO_BREAKOUT: "DONCHIAN55_BREAKOUT_V1",
    AGAINST_EMA: "EMA200_ALIGNED_V1",
    NON_POSITIVE_RISK: "STOP_POSITIVE_V1",
}
PASS_ID = "PASS"
EXECUTION_ID = "FILL_AT_SIGNAL_CLOSE_V1"

# The channel ids are parameterised in the EA (D29) but the rule id stays the
# frozen name: the id names the rule, not the cell. A 40/20/150 cell is still
# `DONCHIAN55_BREAKOUT_V1` because it is the same rule with a different
# parameter, which is exactly how FUNNEL_MODEL treats a child funnel.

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
               exit_lookback=EXIT_LOOKBACK, ema_period=EMA_PERIOD,
               on_evaluation=None, non_trial=None):
    """Walk B1 through the funnel. Returns (candidates, trades).

    `trades` has the same dict shape as backtest_trend.backtest, plus
    `exit_type` and `cost_r`.
    """
    from bybit_ai_exec.accounting import require_accounting
    require_accounting("edgelab.funnel.run_funnel", on_evaluation,
                       non_trial=non_trial)
    if on_evaluation is not None:
        on_evaluation(entry_lookback, exit_lookback, ema_period)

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
            # The setup identifier: the entry bar's index. It is stable for a
            # given bars series, so membership in a population can be checked
            # without comparing R values, which can coincide by chance.
            "setup_id": index,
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


# ---------------------------------------------------------------------------
# T-E5: funnel metrics. All REPORT-ONLY (see EDGELAB_PORT.md section 6).
#
# Ranking rule: EXPECTANCY IN R FIRST, WIN RATE SECOND. A rule that lowers the
# win rate and raises expectancy is not weak, and a win-rate-only table says the
# opposite. Every row below carries both, with expectancy first.
# ---------------------------------------------------------------------------

def rule_id(candidate):
    """The stable rule id for a candidate's first reject (or PASS).

    The same vocabulary the MT5 EA exports (`RULE_IDS`, `PASS_ID`), so a Python
    row and an EA row name the same rule.
    """
    if not candidate.rejected:
        return PASS_ID
    return RULE_IDS[candidate.reason]


def _rule_order():
    """The gating rules in the order the funnel applies them."""
    return [rule for _phase, rule, gating, _note in RULES
            if gating and rule != "FILL_AT_SIGNAL_CLOSE_V1"]


def _pass_fail_rs(candidates, trades):
    """Per rule: the populations around it, for every metric below.

    The chain uses first-reject accounting. Each candidate stops at exactly one
    rule (or PASS), so for a given rule:

    - `seen_n`      candidates that reached it (stop at or after this rule)
    - `rejected_n`  candidates whose first reject is this rule
    - `passed_n`    seen_n - rejected_n (candidates that went on)
    - `pass_r`      R of the taken trades: the realised PASS side, and the only
                    population with an outcome
    - `fail_r`      counterfactual R of the rejected side, where one exists
                    (the EMA rule only); `fail_n` is then its length, else the
                    rejected count. A count-only reject has no R, and inventing
                    one would be a fabricated number.

    The last rule in the chain passes exactly the trades, so `passed_n ==
    len(pass_r)` there; a rule that removes no candidate (`HISTORY_READY_V1`,
    `STOP_POSITIVE_V1`) shows that too, which is the point.
    """
    order = _rule_order()
    taken = [t["r"] for t in trades]
    stops = [rule_id(c) for c in candidates]
    rows = {}
    for position, rule in enumerate(order):
        phase = next(p for p, r, _g, _n in RULES if r == rule)
        seen = [s for s in stops
                if s == PASS_ID or (s in order and order.index(s) >= position)]
        rejected = [s for s in stops if s == rule]
        fail_r = [c.hypothetical_r for c in candidates
                  if rule_id(c) == rule and c.hypothetical_r is not None]
        rows[rule] = {
            "rule": rule, "phase": phase,
            "seen_n": len(seen), "rejected_n": len(rejected),
            "passed_n": len(seen) - len(rejected),
            "pass_r": taken, "pass_n": len(taken),
            "fail_r": fail_r,
            "fail_n": len(fail_r) if fail_r else len(rejected),
            "fail_measurable": bool(fail_r),
        }
    # COST_WITHIN_V0_CAP is a tag, not a gate: its split is of taken trades.
    cost_pass = [t["r"] for t in trades if t["cost_r"] <= V0_MAX_COST_R]
    cost_fail = [t["r"] for t in trades if t["cost_r"] > V0_MAX_COST_R]
    rows["COST_WITHIN_V0_CAP"] = {
        "rule": "COST_WITHIN_V0_CAP", "phase": "RISK",
        "seen_n": len(trades), "rejected_n": len(cost_fail),
        "passed_n": len(cost_pass), "pass_r": cost_pass,
        "pass_n": len(cost_pass), "fail_r": cost_fail,
        "fail_n": len(cost_fail), "fail_measurable": True,
    }
    return rows


def _drawdown_r(values):
    """Worst peak-to-trough decline of the cumulative R curve, in R."""
    peak, worst, run = Decimal(0), Decimal(0), Decimal(0)
    for value in values:
        run += value
        if run > peak:
            peak = run
        if peak - run > worst:
            worst = peak - run
    return worst


def _pf(values):
    gross_win = sum((v for v in values if v > 0), Decimal(0))
    gross_loss = -sum((v for v in values if v < 0), Decimal(0))
    if gross_loss == 0:
        return None if gross_win == 0 else Decimal("Infinity")
    return gross_win / gross_loss


def phase_rule_economics(candidates, trades):
    """Per phase and rule: PF, max drawdown R, avg win R, avg loss R.

    The four metrics describe the rule's PASS side: the realised trades that
    survived it. In B1's chain every gating rule up to OUTCOME keeps the same
    trade set (only EMA removes candidates that would otherwise have traded),
    so those rows repeat by construction — that is the finding, not a bug. The
    `fail_*` columns are filled only where the FAIL side has an outcome in R
    (the EMA counterfactual, and the cost split).
    """
    rows = []
    for rule, row in _pass_fail_rs(candidates, trades).items():
        wins = [v for v in row["pass_r"] if v > 0]
        losses = [v for v in row["pass_r"] if v < 0]
        fail_wins = [v for v in row["fail_r"] if v > 0]
        fail_losses = [v for v in row["fail_r"] if v < 0]
        rows.append({
            "phase": row["phase"], "rule": rule,
            "seen_n": row["seen_n"],
            "pass_n": row["pass_n"], "fail_n": row["fail_n"],
            "passed_n": row["passed_n"], "rejected_n": row["rejected_n"],
            "profit_factor": _pf(row["pass_r"]),
            "max_drawdown_r": _drawdown_r(row["pass_r"]),
            "avg_win_r": _mean(wins), "avg_loss_r": _mean(losses),
            "fail_profit_factor": _pf(row["fail_r"]) if row["fail_r"] else None,
            "fail_avg_win_r": _mean(fail_wins),
            "fail_avg_loss_r": _mean(fail_losses),
            "fail_is_counterfactual": rule == "EMA200_ALIGNED_V1",
        })
    return rows


def selection_effect(candidates, trades):
    """Per rule: selection effect in R first, then win rate, then parent delta.

    `selection_effect_r` = PASS mean R - FAIL mean R. `selection_effect_pp` =
    PASS win% - FAIL win%. `delta_expectancy_vs_parent_r` = this rule's PASS
    mean R minus its parent rule's PASS mean R, where the parent is the
    preceding gating rule in the chain. A rule whose FAIL side has no outcome in
    R (a count-only reject) gets `selection_effect_r = None` and a
    `not_measurable` reason: inventing an R for a candidate that never traded
    would be a fabricated number, which is worse than a blank.
    """
    rows = _pass_fail_rs(candidates, trades)
    order = _rule_order()
    out = []
    previous_pass_mean = None
    for rule in order + ["COST_WITHIN_V0_CAP"]:
        row = rows[rule]
        pass_mean = _mean(row["pass_r"])
        fail_mean = _mean(row["fail_r"]) if row["fail_measurable"] else None
        pass_win = _win(row["pass_r"])
        fail_win = _win(row["fail_r"]) if row["fail_measurable"] else None
        meas = fail_mean is not None
        out.append({
            "rule": rule, "phase": row["phase"],
            "seen_n": row["seen_n"], "rejected_n": row["rejected_n"],
            "passed_n": row["passed_n"],
            "pass_n": row["pass_n"], "fail_n": row["fail_n"],
            "selection_effect_r": (pass_mean - fail_mean) if meas else None,
            "selection_effect_pp": ((pass_win - fail_win) * 100
                                    if pass_win is not None
                                    and fail_win is not None else None),
            "pass_mean_r": pass_mean, "fail_mean_r": fail_mean,
            "pass_win": pass_win, "fail_win": fail_win,
            "delta_expectancy_vs_parent_r": (
                pass_mean - previous_pass_mean
                if pass_mean is not None and previous_pass_mean is not None
                else None),
            "not_measurable": None if meas else
            "FAIL side has no outcome in R (count-only reject)",
        })
        if rule in order and pass_mean is not None:
            previous_pass_mean = pass_mean
    return out


def outcome_metrics(candidates, trades):
    """OUTCOME: stop-before-trail %, and avg win/loss R per exit type.

    "Stop-before-trail" is the share of trades whose exit was the stop rather
    than the trailing channel — the fraction of the rule's exits that took the
    loss branch. Reported per exit type so a rule change can be compared on the
    same axis (FUNNEL_MODEL: complete OUTCOME measures for each exit rule).
    """
    stops = sum(1 for t in trades if t["exit_type"] == "STOP")
    by_type = {}
    for trade in trades:
        by_type.setdefault(trade["exit_type"], []).append(trade["r"])
    rows = []
    for exit_type, values in sorted(by_type.items()):
        wins = [v for v in values if v > 0]
        losses = [v for v in values if v < 0]
        rows.append({
            "exit_type": exit_type, "n": len(values),
            "mean_r": _mean(values), "avg_win_r": _mean(wins),
            "avg_loss_r": _mean(losses),
            "profit_factor": _pf(values),
        })
    return {
        "stop_share": (Decimal(stops) / len(trades)) if trades else None,
        "stop_n": stops, "trail_n": len(trades) - stops,
        "by_exit_type": rows,
    }


def load_config(path):
    """The versioned funnel config: thresholds and the sample floor."""
    import json
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def diagnose(selection, *, config, on_evaluation=None, non_trial=None):
    """Diagnostic labels from `funnel_config_v1.json`.

    `INSUFFICIENT_SAMPLE` when the rule's two populations are below the floor.
    Otherwise `IMPROVING` / `WEAK_FUNNEL_CANDIDATE` / `NEUTRAL` from the
    selection-effect thresholds, in R. A rule whose FAIL side is not measurable
    gets `INSUFFICIENT_SAMPLE` with a `not_measurable` reason. REPORT-ONLY: the
    thresholds are PROPOSED and the config says so.
    """
    from bybit_ai_exec.accounting import require_accounting
    require_accounting("edgelab.funnel.diagnose", on_evaluation,
                       non_trial=non_trial)
    if on_evaluation is not None:
        on_evaluation("funnel_diagnosis", len(selection))

    floor = int(config["sample_floor"])
    improving = Decimal(str(config["selection_effect_r"]["improving_min"]))
    weak = Decimal(str(config["selection_effect_r"]["weak_max"]))
    out = []
    for row in selection:
        n = row["pass_n"] + row["fail_n"]
        effect = row["selection_effect_r"]
        if effect is None or n < floor:
            label = "INSUFFICIENT_SAMPLE"
        elif effect >= improving:
            label = "IMPROVING"
        elif effect <= weak:
            label = "WEAK_FUNNEL_CANDIDATE"
        else:
            label = "NEUTRAL"
        out.append({"rule": row["rule"], "phase": row["phase"],
                    "label": label, "n": n,
                    "selection_effect_r": effect,
                    "reason": row["not_measurable"]})
    return out
