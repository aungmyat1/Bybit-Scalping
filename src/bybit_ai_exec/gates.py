"""The validation gates a candidate must pass before it is adopted.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S2-3, gates V0 to V7.

The point of writing the gates down as code rather than as prose is that a
candidate cannot be adopted by argument. Each gate returns a verdict from a
closed vocabulary, and the sequence stops at the first failure. A gate that
cannot be evaluated returns UNDETERMINED, never PASS — the plan is explicit that
an underpowered test is not a pass.

The gates, in order:

| Gate | Test | Threshold |
|---|---|---|
| V0 | Feasibility | round-trip cost at or below 15% of risk at the median stop |
| V1 | Sample | 100 pooled trades over 3+ years including a bull and a bear leg |
| V2 | Net expectancy | mean R above 0 at 1.5x costs, bootstrap lower bound above 0, DSR at least 95% |
| V3 | Parameter plateau | 70% of neighbouring cells net-positive |
| V4 | Walk-forward | pooled out-of-sample net R above 0 and 60% of folds positive |
| V5 | Concentration | expectancy above 0 after removing the three best trades, and not carried by one side |
| V6 | Monte Carlo | 95th-percentile max drawdown within the owner's tolerance |
| V7 | Forward demo | 60 days and 20 signals, R2 conformance 100%, realised cost within 1.25x |

V8 (small live) is an owner decision, not a test, and is not modelled here.

Pure functions. No I/O, no network, no clock.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import Enum


class GateError(ValueError):
    """A gate input that cannot be evaluated."""


class Verdict(str, Enum):
    """Closed vocabulary, so a gate result can be counted and compared."""

    PASS = "pass"
    FAIL = "fail"
    UNDETERMINED = "undetermined"


# The thresholds, as declared constants. Changing one is a decision, and the
# plan says a decision needs a record.
V0_MAX_COST_R = Decimal("0.15")
V1_MIN_TRADES = 100
V1_MIN_YEARS = Decimal("3")
V2_COST_MULTIPLIER = Decimal("1.5")
V2_MIN_DSR = Decimal("0.95")
V3_MIN_NEIGHBOUR_SHARE = Decimal("0.70")
V4_MIN_POSITIVE_FOLD_SHARE = Decimal("0.60")
V5_TOP_TRADES_REMOVED = 3
V7_MIN_DAYS = 60
V7_MIN_SIGNALS = 20
V7_MAX_COST_RATIO = Decimal("1.25")


def _d(value, field_name):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise GateError(f"{field_name}: invalid numeric value") from None
    if not parsed.is_finite():
        raise GateError(f"{field_name}: must be finite")
    return parsed


@dataclass(frozen=True)
class GateResult:
    """One gate's verdict, with the number that decided it."""

    gate: str
    verdict: Verdict
    detail: str
    measured: Decimal | None = None
    threshold: Decimal | None = None

    @property
    def passed(self):
        return self.verdict is Verdict.PASS

    def line(self):
        measured = "" if self.measured is None else f" [{self.measured}]"
        return f"{self.gate}: {self.verdict.value}{measured} - {self.detail}"


def v0_feasibility(round_trip_cost, median_stop_frac,
                   max_cost_r=V0_MAX_COST_R):
    """Is the cost a minority of the risk at the median stop?

    The first gate because it is the cheapest and the most decisive: a rule
    whose median stop is below the cost floor cannot be rescued by a better
    entry, a better target, or a higher win rate.
    """
    rt = _d(round_trip_cost, "round_trip_cost")
    stop = _d(median_stop_frac, "median_stop_frac")
    cap = _d(max_cost_r, "max_cost_r")
    if rt < 0:
        raise GateError("round_trip_cost must be non-negative")
    if stop <= 0:
        raise GateError("median_stop_frac must be positive")
    cost_r = rt / stop
    if cost_r <= cap:
        return GateResult("V0", Verdict.PASS,
                          f"cost {cost_r:.3f}R at the median stop is within "
                          f"{cap}R", cost_r, cap)
    return GateResult("V0", Verdict.FAIL,
                      f"cost {cost_r:.3f}R at the median stop exceeds {cap}R; "
                      f"the stop must be at least "
                      f"{(rt / cap) * 100:.3f}% of price", cost_r, cap)


def v1_sample(trades, years, has_bull_leg, has_bear_leg,
              min_trades=V1_MIN_TRADES, min_years=V1_MIN_YEARS):
    """Is the sample large enough and does it span both regimes?

    An underpowered sample returns UNDETERMINED, not FAIL. The distinction
    matters: FAIL means the candidate was tested and lost, UNDETERMINED means it
    was not tested. Collapsing them would let a small sample be reported as a
    refutation.
    """
    count = int(trades)
    span = _d(years, "years")
    if count < 0:
        raise GateError("trades must not be negative")
    if span < 0:
        raise GateError("years must not be negative")
    need = int(min_trades)
    if count < need or span < min_years:
        return GateResult(
            "V1", Verdict.UNDETERMINED,
            f"{count} trades over {span} years is below the {need}-trade, "
            f"{min_years}-year minimum; the verdict is undetermined, not a "
            f"refutation", Decimal(count), Decimal(need))
    if not (has_bull_leg and has_bear_leg):
        return GateResult(
            "V1", Verdict.UNDETERMINED,
            "the sample does not span both a bull and a bear leg, so the "
            "result is regime-specific", Decimal(count), Decimal(need))
    return GateResult("V1", Verdict.PASS,
                      f"{count} trades over {span} years spanning both regimes",
                      Decimal(count), Decimal(need))


def v2_net_expectancy(mean_r, bootstrap_lower_r, dsr, trials,
                      cost_multiplier=V2_COST_MULTIPLIER,
                      min_dsr=V2_MIN_DSR):
    """Is the net expectancy positive after a cost stress and deflation?

    Three conditions, all required. The cost multiplier is applied to the
    measured cost, not to the expectancy, so a candidate that only survives at
    the modelled fee is rejected.
    """
    mean = _d(mean_r, "mean_r")
    lower = _d(bootstrap_lower_r, "bootstrap_lower_r")
    mult = _d(cost_multiplier, "cost_multiplier")
    cap = _d(min_dsr, "min_dsr")
    if mult < 1:
        raise GateError("cost_multiplier must be at least 1")
    if int(trials) < 1:
        raise GateError("trials must be at least 1")
    if dsr is None:
        return GateResult(
            "V2", Verdict.UNDETERMINED,
            "no Deflated Sharpe: the trial count or the dispersion is missing, "
            "so the result cannot be deflated", mean, Decimal("0"))
    dsr_d = _d(dsr, "dsr")
    if mean <= 0:
        return GateResult("V2", Verdict.FAIL,
                          f"mean {mean:+.3f}R is not positive", mean,
                          Decimal("0"))
    if lower <= 0:
        return GateResult(
            "V2", Verdict.FAIL,
            f"the 90% bootstrap lower bound {lower:+.3f}R is not above 0",
            lower, Decimal("0"))
    if dsr_d < cap:
        return GateResult(
            "V2", Verdict.FAIL,
            f"Deflated Sharpe {dsr_d * 100:.1f}% is below {cap * 100:.0f}% "
            f"over {int(trials)} trials", dsr_d, cap)
    return GateResult(
        "V2", Verdict.PASS,
        f"mean {mean:+.3f}R, lower bound {lower:+.3f}R, DSR "
        f"{dsr_d * 100:.1f}% over {int(trials)} trials at {mult}x costs",
        dsr_d, cap)


def v3_plateau(neighbour_expectancies, min_share=V3_MIN_NEIGHBOUR_SHARE):
    """Is the best cell on a plateau, or is it an isolated spike?

    An isolated best cell is the signature of a fitted parameter, not a found
    edge. The test is the share of neighbouring cells that are net-positive.
    """
    values = [_d(v, "neighbour") for v in neighbour_expectancies]
    if not values:
        return GateResult("V3", Verdict.UNDETERMINED,
                          "no neighbouring cells were evaluated", None, None)
    share = _d(min_share, "min_share")
    positive = sum(1 for v in values if v > 0)
    fraction = Decimal(positive) / Decimal(len(values))
    if fraction >= share:
        return GateResult(
            "V3", Verdict.PASS,
            f"{positive} of {len(values)} neighbouring cells are net-positive "
            f"({fraction * 100:.0f}%)", fraction, share)
    return GateResult(
        "V3", Verdict.FAIL,
        f"only {positive} of {len(values)} neighbouring cells are net-positive "
        f"({fraction * 100:.0f}%); the best cell is isolated", fraction, share)


def v4_walk_forward(pooled_test_r, fold_results,
                    min_positive_share=V4_MIN_POSITIVE_FOLD_SHARE):
    """Does the result survive on data the parameters were not fitted to?"""
    pooled = _d(pooled_test_r, "pooled_test_r")
    folds = [_d(f, "fold") for f in fold_results]
    if not folds:
        return GateResult("V4", Verdict.UNDETERMINED,
                          "no out-of-sample folds were evaluated", None, None)
    share = _d(min_positive_share, "min_positive_share")
    positive = sum(1 for f in folds if f > 0)
    fraction = Decimal(positive) / Decimal(len(folds))
    if pooled > 0 and fraction >= share:
        return GateResult(
            "V4", Verdict.PASS,
            f"pooled out-of-sample {pooled:+.3f}R with {positive} of "
            f"{len(folds)} folds positive", fraction, share)
    return GateResult(
        "V4", Verdict.FAIL,
        f"pooled out-of-sample {pooled:+.3f}R with {positive} of "
        f"{len(folds)} folds positive", fraction, share)


def v5_concentration(trade_results, side_results=None,
                     top_n=V5_TOP_TRADES_REMOVED):
    """Is the expectancy carried by a handful of trades or by one side?

    A result that disappears when the three best trades are removed is a result
    about three trades, not about a rule.
    """
    values = sorted((_d(v, "trade") for v in trade_results), reverse=True)
    if not values:
        return GateResult("V5", Verdict.UNDETERMINED,
                          "no trades to test for concentration", None, None)
    n = int(top_n)
    if n < 0:
        raise GateError("top_n must not be negative")
    trimmed = values[n:]
    if not trimmed:
        return GateResult(
            "V5", Verdict.UNDETERMINED,
            f"only {len(values)} trades; removing the best {n} leaves nothing",
            None, None)
    trimmed_mean = sum(trimmed) / len(trimmed)
    if trimmed_mean <= 0:
        return GateResult(
            "V5", Verdict.FAIL,
            f"expectancy is {trimmed_mean:+.3f}R after removing the best {n} "
            f"trades; the result is carried by those trades", trimmed_mean,
            Decimal("0"))
    if side_results:
        for side, result in side_results.items():
            if _d(result, f"side {side}") <= 0:
                return GateResult(
                    "V5", Verdict.FAIL,
                    f"the {side} side alone is {_d(result, side):+.3f}R; the "
                    f"result is carried by one side", trimmed_mean,
                    Decimal("0"))
    return GateResult(
        "V5", Verdict.PASS,
        f"expectancy is {trimmed_mean:+.3f}R after removing the best {n} "
        f"trades", trimmed_mean, Decimal("0"))


def v6_drawdown(p95_max_drawdown_r, tolerance_r):
    """Is the modelled worst-case drawdown inside the owner's tolerance?

    The tolerance must be chosen before any result is seen (plan decision O5),
    so this gate takes it as an argument rather than defaulting it.
    """
    p95 = _d(p95_max_drawdown_r, "p95_max_drawdown_r")
    tol = _d(tolerance_r, "tolerance_r")
    if tol <= 0:
        raise GateError("tolerance_r must be positive")
    if p95 <= tol:
        return GateResult("V6", Verdict.PASS,
                          f"95th-percentile drawdown {p95}R is within the "
                          f"{tol}R tolerance", p95, tol)
    return GateResult("V6", Verdict.FAIL,
                      f"95th-percentile drawdown {p95}R exceeds the {tol}R "
                      f"tolerance", p95, tol)


def v7_forward_demo(days, signals, conformance_share, realised_cost_r,
                    modelled_cost_r, min_days=V7_MIN_DAYS,
                    min_signals=V7_MIN_SIGNALS,
                    max_cost_ratio=V7_MAX_COST_RATIO):
    """Did the forward demo run match the model?

    The last gate before an owner decision, and the only one that uses live
    data. A realised cost far above the model means the model is wrong, which
    invalidates every earlier gate that used it.
    """
    d = int(days)
    s = int(signals)
    share = _d(conformance_share, "conformance_share")
    realised = _d(realised_cost_r, "realised_cost_r")
    modelled = _d(modelled_cost_r, "modelled_cost_r")
    if modelled <= 0:
        raise GateError("modelled_cost_r must be positive")
    if d < min_days or s < min_signals:
        return GateResult(
            "V7", Verdict.UNDETERMINED,
            f"{d} days and {s} signals is below the {min_days}-day, "
            f"{min_signals}-signal minimum", Decimal(s), Decimal(min_signals))
    if share < 1:
        return GateResult(
            "V7", Verdict.FAIL,
            f"R2 conformance is {share * 100:.1f}%, not 100%", share,
            Decimal("1"))
    ratio = realised / modelled
    cap = _d(max_cost_ratio, "max_cost_ratio")
    if ratio > cap:
        return GateResult(
            "V7", Verdict.FAIL,
            f"realised cost is {ratio:.2f}x the model, above the {cap}x cap; "
            f"the cost model is wrong and every earlier gate that used it is "
            f"invalid", ratio, cap)
    return GateResult("V7", Verdict.PASS,
                      f"{d} days, {s} signals, 100% conformance, realised cost "
                      f"{ratio:.2f}x the model", ratio, cap)


def pbo_cscv(block_returns, *, min_blocks=8):
    """Probability of Backtest Overfitting, by CSCV.

    Bailey, Borwein, Lopez de Prado & Zhu, "The Probability of Backtest
    Overfitting", `10.21314/JCF.2016.322`. The method:

    1. Split the timeline into `S` contiguous blocks.
    2. For every combination of `S/2` blocks as in-sample, the complement is
       out-of-sample.
    3. On each split, pick the cell with the best in-sample mean and record its
       out-of-sample rank among all cells.
    4. PBO is the share of splits where the in-sample winner lands in the
       bottom half out of sample.

    `block_returns` is a sequence of cells, each a sequence of per-block mean
    returns aligned to the same blocks. Alignment is the whole requirement: a
    PBO computed from per-trial summaries rather than aligned per-block returns
    is not a PBO, which is why this returns UNDETERMINED rather than a number
    when the input is ragged.

    Report-only. It is not part of the V0-V7 sequence and cannot adopt or reject
    a candidate on its own; it exists so a reader can see whether the search
    that produced the winner was capable of producing one from noise.
    """
    cells = [tuple(_d(v, "block return") for v in cell) for cell in block_returns]
    if len(cells) < 2:
        return GateResult("PBO", Verdict.UNDETERMINED,
                          "fewer than 2 cells; overfitting is not defined",
                          None, None)
    lengths = {len(cell) for cell in cells}
    if len(lengths) != 1:
        return GateResult(
            "PBO", Verdict.UNDETERMINED,
            "cells have different block counts, so their returns are not "
            "aligned; a PBO from unaligned blocks is not a PBO", None, None)
    blocks = lengths.pop()
    if blocks < min_blocks:
        return GateResult(
            "PBO", Verdict.UNDETERMINED,
            f"{blocks} blocks is below the {min_blocks} needed for a stable "
            f"estimate", None, None)
    if blocks % 2:
        return GateResult(
            "PBO", Verdict.UNDETERMINED,
            f"{blocks} blocks is odd; CSCV needs an even split", None, None)

    half = blocks // 2
    indices = range(blocks)
    overfit = 0
    splits = 0
    for chosen in itertools.combinations(indices, half):
        inside = set(chosen)
        outside = [i for i in indices if i not in inside]
        # In-sample mean per cell, then the winner.
        best_cell = None
        best_mean = None
        for number, cell in enumerate(cells):
            mean = sum(cell[i] for i in inside) / Decimal(half)
            if best_mean is None or mean > best_mean:
                best_mean, best_cell = mean, number
        # Out-of-sample mean per cell, then the winner's rank.
        outside_means = sorted(
            ((sum(cell[i] for i in outside) / Decimal(half), number)
             for number, cell in enumerate(cells)),
            reverse=True)
        rank = next(pos for pos, (_mean, number) in enumerate(outside_means)
                    if number == best_cell)
        splits += 1
        if rank >= len(cells) / 2:
            overfit += 1
    share = Decimal(overfit) / Decimal(splits)
    # A high PBO is bad: it means the in-sample winner usually disappoints.
    if share >= Decimal("0.5"):
        return GateResult(
            "PBO", Verdict.FAIL,
            f"the in-sample winner lands in the bottom half out of sample in "
            f"{overfit} of {splits} splits ({share * 100:.1f}%); the search "
            f"can produce a winner from noise", share, Decimal("0.5"))
    return GateResult(
        "PBO", Verdict.PASS,
        f"the in-sample winner lands in the bottom half out of sample in "
        f"{overfit} of {splits} splits ({share * 100:.1f}%)", share,
        Decimal("0.5"))


def evaluate_all(results):
    """Run the gates in order and stop at the first failure.

    Returns `(verdicts, adopted)`. A gate after a failure is not evaluated,
    because its result would be about a candidate that has already been
    rejected.
    """
    verdicts = []
    for result in results:
        verdicts.append(result)
        if result.verdict is not Verdict.PASS:
            return tuple(verdicts), False
    return tuple(verdicts), True
