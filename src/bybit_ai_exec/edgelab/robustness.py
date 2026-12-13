"""Pre-OOS robustness gate, adapted from ag-edgelab PRE_OOS_ROBUSTNESS_GATE_V1.

Question: is a dev-history result distributed, stable and causal enough to
justify spending a non-renewable unseen window? It is NOT an edge verdict and
does not replace V0-V7 (docs/03-methodology/GATES.md).

Decision: PASS / FAIL / INSUFFICIENT_EVIDENCE, with a primary diagnosis and
secondary diagnoses (EdgeLab vocabulary). REPORT-ONLY.

By default (mode=EDGELAB) EdgeLab's own blocking rules apply: >= 200 trades,
>= 2 symbols, >= 3 years of >= 20 trades, leave-one-out relative delta <= 0.5,
top 5% of trades <= 50% of positive R. An axis that cannot be evaluated gives
INSUFFICIENT_EVIDENCE. The bootstrap is THIS REPO's (2,000 draws, seed 7,
one-sided 5th percentile), not EdgeLab's (5,000 draws, seed 20251005, 95% CI).

Other thresholds reuse this repo's declared gate constants where one exists
(V1_MIN_TRADES, V4_MIN_POSITIVE_FOLD_SHARE, V5_TOP_TRADES_REMOVED). The two
new ones (TEMPORAL_MAX_SHARE, TAIL_TOP_DECILE_MAX_SHARE) are written here as
constants; they were set by the maker while porting and were NOT
preregistered before B1's history was seen, so any FAIL they produce is a
diagnosis, not a decision (see EDGELAB_PORT.md).
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from decimal import Decimal

from bybit_ai_exec.gates import (
    V1_MIN_TRADES,
    V4_MIN_POSITIVE_FOLD_SHARE,
    V5_TOP_TRADES_REMOVED,
    v5_concentration,
)

PASS = "PASS"
FAIL = "FAIL"
INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"

# Diagnoses (closed vocabulary, EdgeLab names where they exist).
INSUFFICIENT_SAMPLE = "INSUFFICIENT_SAMPLE"
SIDE_DEPENDENCY = "SIDE_DEPENDENCY"
SYMBOL_AXIS_NOT_EVALUABLE = "SYMBOL_AXIS_NOT_EVALUABLE"
PERIOD_INSTABILITY = "PERIOD_INSTABILITY"
PERIOD_DEPENDENCY = "PERIOD_DEPENDENCY"
TEMPORAL_CONCENTRATION = "TEMPORAL_CONCENTRATION"
BOOTSTRAP_LOWER_NOT_POSITIVE = "BOOTSTRAP_LOWER_NOT_POSITIVE"
TOP_TRADE_DEPENDENCE = "TOP_TRADE_DEPENDENCE"
RARE_LARGE_WINNER = "RARE_LARGE_WINNER"
ASYMMETRIC_TAIL_DEPENDENCE = "ASYMMETRIC_TAIL_DEPENDENCE"
CAUSALITY_VIOLATION = "CAUSALITY_VIOLATION"
RECENT_DECAY = "RECENT_DECAY"
YEAR_AXIS_NOT_EVALUABLE = "YEAR_AXIS_NOT_EVALUABLE"
YEAR_DEPENDENCY = "YEAR_DEPENDENCY"
SYMBOL_DEPENDENCY = "SYMBOL_DEPENDENCY"
TAIL_DEPENDENCY = "TAIL_DEPENDENCY"

# Hard diagnoses make the decision FAIL; soft ones are reported only.
HARD = {SIDE_DEPENDENCY, PERIOD_INSTABILITY, PERIOD_DEPENDENCY,
        BOOTSTRAP_LOWER_NOT_POSITIVE, TOP_TRADE_DEPENDENCE, CAUSALITY_VIOLATION,
        YEAR_DEPENDENCY, SYMBOL_DEPENDENCY, TAIL_DEPENDENCY}

# Modes. EDGELAB (default) applies PRE_OOS_ROBUSTNESS_CONTRACT_V1's blocking
# rules. RELAXED is NON-EDGELAB (repo V1 floor, symbol axis skipped) and is
# never the default.
EDGELAB = "EDGELAB"
RELAXED = "RELAXED_NON_EDGELAB"

# EdgeLab PRE_OOS_ROBUSTNESS_CONTRACT_V1 values (preregistration.json).
MIN_POOLED_OBSERVATIONS = 200
MIN_DISTINCT_SYMBOLS = 2
MIN_DISTINCT_YEARS = 3
MIN_OBSERVATIONS_PER_SLICE = 20       # EdgeLab MIN_COMPARABLE_SAMPLE; per symbol and per year
MAX_LEAVE_ONE_OUT_RELATIVE_DELTA = Decimal("0.5")
MAX_TOP_5_PCT_POSITIVE_R_SHARE = Decimal("0.5")

ATTACK_RANDOM_BARS = 200
ATTACK_REPLACEMENT_CUTOFFS = 24

TEMPORAL_MAX_SHARE = Decimal("0.50")       # one year holding > 50% of positive R
TAIL_TOP_DECILE_MAX_SHARE = Decimal("1.00")  # top 10% trades > 100% of net R
BOOTSTRAP_DRAWS = 2000
BOOTSTRAP_SEED = 7


@dataclass
class GroupStat:
    key: str
    n: int
    mean: Decimal | None
    median: Decimal | None
    gross: Decimal
    pf: Decimal | None

    @property
    def status(self):
        if self.mean is None:
            return "EMPTY"
        return "POSITIVE" if self.mean > 0 else "NEGATIVE"


@dataclass
class RobustnessResult:
    decision: str
    primary: str | None
    secondary: list = field(default_factory=list)
    pooled: GroupStat | None = None
    by_side: list = field(default_factory=list)
    by_year: list = field(default_factory=list)
    leave_one_year_out: dict = field(default_factory=dict)
    bootstrap_lower: Decimal | None = None
    top_removed_mean: Decimal | None = None
    top_decile_share: Decimal | None = None
    temporal_max: tuple | None = None
    mode: str = "EDGELAB"
    by_symbol: list = field(default_factory=list)
    leave_one_symbol_out: dict = field(default_factory=dict)
    leave_one_year_out_delta: dict = field(default_factory=dict)
    top5pct_positive_share: Decimal | None = None
    causality: list = field(default_factory=list)
    notes: list = field(default_factory=list)


def group_stat(key, values):
    values = list(values)
    if not values:
        return GroupStat(key, 0, None, None, Decimal(0), None)
    s = sorted(values)
    n = len(s)
    median = s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
    wins = sum((v for v in s if v > 0), Decimal(0))
    losses = -sum((v for v in s if v < 0), Decimal(0))
    return GroupStat(key, n, sum(s, Decimal(0)) / n, median,
                     sum(s, Decimal(0)), (wins / losses) if losses else None)


def bootstrap_lower(values, *, draws=BOOTSTRAP_DRAWS, seed=BOOTSTRAP_SEED):
    """5th percentile of the resampled mean; identical to
    scripts/backtest_trend.bootstrap_lower (same seed and draw order)."""
    if len(values) < 2:
        return None
    rng = random.Random(seed)
    means = []
    for _ in range(draws):
        sample = [values[rng.randrange(len(values))] for _ in values]
        means.append(sum(sample) / len(sample))
    means.sort()
    return means[int(Decimal("0.05") * Decimal(len(means) - 1))]


def causality_attacks(bars, signal_fn, *, cutoffs=ATTACK_RANDOM_BARS, seed=11):
    """Attack the signal path for lookahead. Returns a list of
    (attack, passed, detail).

    NEW CODE, inspired by EdgeLab's causality attacks, not copied from them.

    Sample: EVERY bar where the full-history signal fires (so every decision
    that can become a trade is attacked), plus `cutoffs` random other bars
    (default 200). A peek that only alters signal bars is caught with
    certainty; one that turns a fraction p of quiet bars into signals escapes
    200 random bars with probability (1-p)^200, below 1% for p >= 2.3%.
    A2 uses up to ATTACK_REPLACEMENT_CUTOFFS cutoffs, since each cutoff
    checks every earlier signal at once.

    A1 truncation: signal at i computed on bars[:i+1] equals signal at i on
       the full history (sampled indices).
    A2 future replacement: bars after cutoff k replaced with a synthetic path;
       every signal at <= k must be unchanged.
    A3 one-bar shift: perturbing bar i+1 alone must not change the signal at i.
    """
    from dataclasses import replace as dc_replace

    full = signal_fn(bars)
    n = len(bars)
    rng = random.Random(seed)
    lo = n // 10
    pool = range(lo, n - 2)
    fired = {i for i in pool if full[i] is not None}
    quiet = [i for i in pool if i not in fired]
    picks = sorted(fired | set(rng.sample(quiet, min(cutoffs, len(quiet)))))
    a2_picks = sorted(rng.sample(picks, min(ATTACK_REPLACEMENT_CUTOFFS, len(picks))))
    results = []

    bad = [k for k in picks if signal_fn(bars[:k + 1])[k] != full[k]]
    results.append(("A1_TRUNCATION", not bad,
                    f"{len(picks)} bars ({len(fired)} signal bars + "
                    f"{len(picks) - len(fired)} random), {len(bad)} mismatches"))

    def scramble(seq, k):
        out = list(seq[:k + 1])
        for b in seq[k + 1:]:
            f = Decimal(rng.choice(["0.5", "2", "0.8", "1.3"]))
            out.append(dc_replace(b, open=b.open * f, high=b.high * f * 2,
                                  low=b.low * f / 2, close=b.close * f))
        return out

    mism = 0
    for k in a2_picks:
        attacked = signal_fn(scramble(bars, k))
        if attacked[:k + 1] != full[:k + 1]:
            mism += 1
    results.append(("A2_FUTURE_REPLACEMENT", mism == 0,
                    f"{len(a2_picks)} cutoffs, {mism} with a changed past signal"))

    mism = 0
    for k in picks:
        b = bars[k + 1]
        shifted = list(bars)
        shifted[k + 1] = dc_replace(b, high=b.high * 3, low=b.low / 3,
                                    close=b.close * 2)
        if signal_fn(shifted)[k] != full[k]:
            mism += 1
    results.append(("A3_ONE_BAR_SHIFT", mism == 0,
                    f"{len(picks)} bars, {mism} signals changed by bar i+1"))
    return results


def _rel_delta(base, other):
    if base is None or other is None or base == 0:
        return None
    return abs(other - base) / abs(base)


def evaluate(trades, *, causality=None, recent_n=None, mode=EDGELAB,
             default_symbol="BTCUSDT"):
    """Run the gate on backtest-shaped trades (dicts with r, side, entry_utc,
    optional symbol).

    mode=EDGELAB (default): EdgeLab PRE_OOS_ROBUSTNESS_CONTRACT_V1 blocking
    rules: >= 200 trades, >= 2 symbols, >= 3 years with >= 20 trades each;
    an axis that cannot be evaluated gives INSUFFICIENT_EVIDENCE.
    mode=RELAXED: NON-EDGELAB. This repo's V1 floor (100), symbol axis
    skipped. Diagnostic only; never the default.
    """
    if mode not in (EDGELAB, RELAXED):
        raise ValueError("mode must be EDGELAB or RELAXED")
    res = RobustnessResult(decision=INSUFFICIENT_EVIDENCE, primary=None)
    res.mode = mode
    values = [t["r"] for t in trades]
    res.pooled = group_stat("POOLED", values)
    base = res.pooled.mean
    blockers, diag = [], []

    min_n = MIN_POOLED_OBSERVATIONS if mode == EDGELAB else V1_MIN_TRADES
    if len(values) < min_n:
        blockers.append(INSUFFICIENT_SAMPLE)
        res.notes.append(f"{len(values)} trades < {min_n} required "
                         f"({'EdgeLab' if mode == EDGELAB else 'repo V1'}).")

    # Symbol axis.
    syms = {}
    for t in trades:
        syms.setdefault(t.get("symbol", default_symbol), []).append(t["r"])
    res.by_symbol = [group_stat(s, v) for s, v in sorted(syms.items())]
    if len(syms) < MIN_DISTINCT_SYMBOLS:
        res.notes.append(f"{len(syms)} symbol(s); leave-one-symbol-out needs "
                         f">= {MIN_DISTINCT_SYMBOLS}.")
        if mode == EDGELAB:
            blockers.append(SYMBOL_AXIS_NOT_EVALUABLE)
        else:
            diag.append(SYMBOL_AXIS_NOT_EVALUABLE)
    else:
        for s, v in syms.items():
            rest = [x for ss, vv in syms.items() if ss != s for x in vv]
            res.leave_one_symbol_out[s] = sum(rest, Decimal(0)) / len(rest)
        if any(len(v) < MIN_OBSERVATIONS_PER_SLICE for v in syms.values()):
            blockers.append(INSUFFICIENT_SAMPLE)
        lo = list(res.leave_one_symbol_out.values())
        if base is not None and (any((m > 0) != (base > 0) for m in lo) or any(
                (d := _rel_delta(base, m)) is not None
                and d > MAX_LEAVE_ONE_OUT_RELATIVE_DELTA for m in lo)):
            diag.append(SYMBOL_DEPENDENCY)

    for side in ("Buy", "Sell"):
        res.by_side.append(group_stat(side, [t["r"] for t in trades
                                              if t["side"] == side]))
    if base is not None and base > 0 and any(g.n and g.mean <= 0 for g in res.by_side):
        diag.append(SIDE_DEPENDENCY)

    # Year axis.
    years = {}
    for t in trades:
        years.setdefault(t["entry_utc"].year, []).append(t["r"])
    res.by_year = [group_stat(str(y), v) for y, v in sorted(years.items())]
    thin = [str(y) for y, v in years.items() if len(v) < MIN_OBSERVATIONS_PER_SLICE]
    if mode == EDGELAB and (len(years) < MIN_DISTINCT_YEARS or thin):
        blockers.append(YEAR_AXIS_NOT_EVALUABLE)
        res.notes.append(f"{len(years)} years; years under "
                         f"{MIN_OBSERVATIONS_PER_SLICE} trades: "
                         f"{', '.join(sorted(thin)) or 'none'}.")
    if res.by_year:
        pos_share = Decimal(sum(1 for g in res.by_year if g.mean > 0)) / len(res.by_year)
        if pos_share < V4_MIN_POSITIVE_FOLD_SHARE:
            diag.append(PERIOD_INSTABILITY)
    if len(years) > 1:
        for y in sorted(years):
            rest = [x for yy, vv in years.items() if yy != y for x in vv]
            res.leave_one_year_out[str(y)] = sum(rest, Decimal(0)) / len(rest)
        lo = res.leave_one_year_out
        if base is not None and base > 0 and any(m <= 0 for m in lo.values()):
            diag.append(PERIOD_DEPENDENCY)
        res.leave_one_year_out_delta = {k: _rel_delta(base, m) for k, m in lo.items()}
        if mode == EDGELAB and any(d is not None and d > MAX_LEAVE_ONE_OUT_RELATIVE_DELTA
                                   for d in res.leave_one_year_out_delta.values()):
            diag.append(YEAR_DEPENDENCY)
    positive_total = sum((g.gross for g in res.by_year if g.gross > 0), Decimal(0))
    if positive_total > 0:
        top = max(res.by_year, key=lambda g: g.gross)
        share = top.gross / positive_total
        res.temporal_max = (top.key, share)
        if share > TEMPORAL_MAX_SHARE:
            diag.append(TEMPORAL_CONCENTRATION)

    res.bootstrap_lower = bootstrap_lower(values)
    if res.bootstrap_lower is None or res.bootstrap_lower <= 0:
        diag.append(BOOTSTRAP_LOWER_NOT_POSITIVE)

    if values:
        v5 = v5_concentration(values, top_n=V5_TOP_TRADES_REMOVED)
        res.top_removed_mean = v5.measured
        if not v5.passed:
            diag.append(TOP_TRADE_DEPENDENCE)
    ordered = sorted(values, reverse=True)
    positives = [v for v in values if v > 0]
    if positives:
        k = max(1, len(ordered) * 5 // 100)
        res.top5pct_positive_share = (sum((v for v in ordered[:k] if v > 0), Decimal(0))
                                      / sum(positives, Decimal(0)))
        if res.top5pct_positive_share > MAX_TOP_5_PCT_POSITIVE_R_SHARE:
            diag.append(TAIL_DEPENDENCY)
    if res.pooled.gross > 0:
        decile = ordered[:max(1, len(ordered) // 10)]
        res.top_decile_share = sum(decile, Decimal(0)) / res.pooled.gross
        if res.top_decile_share > TAIL_TOP_DECILE_MAX_SHARE:
            diag.append(ASYMMETRIC_TAIL_DEPENDENCE)
    if base is not None and base > 0 and res.pooled.median < 0:
        diag.append(RARE_LARGE_WINNER)

    if recent_n and len(values) > recent_n:
        if sum(values[-recent_n:], Decimal(0)) <= 0 < base:
            diag.append(RECENT_DECAY)

    if causality is not None:
        res.causality = causality
        if not all(ok for _n, ok, _d in causality):
            diag.append(CAUSALITY_VIOLATION)

    hard = [d for d in diag if d in HARD]
    if CAUSALITY_VIOLATION in hard:
        res.decision, res.primary = FAIL, CAUSALITY_VIOLATION
    elif blockers:
        res.decision, res.primary = INSUFFICIENT_EVIDENCE, blockers[0]
    elif hard:
        res.decision, res.primary = FAIL, hard[0]
    else:
        res.decision = PASS
    allx = list(dict.fromkeys(blockers + diag))
    res.secondary = [d for d in allx if d != res.primary]
    return res
