"""Descriptive metrics (OD-c = yes, D39): profit factor, walk-forward
efficiency and Monte Carlo drawdown.

**Descriptive only.** These numbers are reported beside a result. They never
set a gate, a label or a rank: nothing in `gates.py`, `stage1.py` or
`stage2.py` reads this module, and a test enforces that. Each metric is
produced only when the stage config's `descriptive_metrics` flag for it is
true.

All inputs are per-trade R values (Decimal or str). Monte Carlo resampling is
deterministic: it takes an explicit seed and never reads a clock.
"""
from __future__ import annotations

import random
from decimal import Decimal

from bybit_ai_exec.edgelab.stage_config import descriptive_metrics_enabled

DEFAULT_MC_PATHS = 1000
DEFAULT_MC_SEED = 20261207
DEFAULT_MC_QUANTILE = Decimal("0.95")


class DescriptiveError(ValueError):
    pass


def _rs(values):
    out = []
    for value in values:
        if isinstance(value, (float, bool)):
            raise DescriptiveError("R values must be Decimal, int or str, not float")
        d = Decimal(str(value)) if not isinstance(value, Decimal) else value
        if not d.is_finite():
            raise DescriptiveError("R values must be finite")
        out.append(d)
    return out


def profit_factor(r_values):
    """Gross win R / gross loss R; None when there are no losses."""
    rs = _rs(r_values)
    gross_win = sum((r for r in rs if r > 0), Decimal(0))
    gross_loss = -sum((r for r in rs if r < 0), Decimal(0))
    return gross_win / gross_loss if gross_loss > 0 else None


def walk_forward_efficiency(in_sample_r, out_of_sample_r):
    """Mean out-of-sample R / mean in-sample R; None when undefined.

    Undefined when either side is empty or the in-sample mean is not positive
    (a ratio against a non-positive base has no efficiency reading).
    """
    ins, oos = _rs(in_sample_r), _rs(out_of_sample_r)
    if not ins or not oos:
        return None
    mean_in = sum(ins, Decimal(0)) / len(ins)
    if mean_in <= 0:
        return None
    return (sum(oos, Decimal(0)) / len(oos)) / mean_in


def _max_drawdown(rs):
    peak = equity = worst = Decimal(0)
    for r in rs:
        equity += r
        peak = max(peak, equity)
        worst = max(worst, peak - equity)
    return worst


def monte_carlo_drawdown(r_values, *, paths=DEFAULT_MC_PATHS,
                         seed=DEFAULT_MC_SEED, quantile=DEFAULT_MC_QUANTILE):
    """The `quantile` max drawdown (in R) over `paths` bootstrap resamples."""
    rs = _rs(r_values)
    if not rs:
        return None
    if not isinstance(paths, int) or isinstance(paths, bool) or paths <= 0:
        raise DescriptiveError("paths must be a positive int")
    rng = random.Random(seed)
    drawdowns = sorted(
        _max_drawdown([rs[rng.randrange(len(rs))] for _ in rs])
        for _ in range(paths))
    index = min(len(drawdowns) - 1, int(Decimal(len(drawdowns)) * quantile))
    return drawdowns[index]


def describe(config, r_values, *, in_sample_r=None, out_of_sample_r=None):
    """The enabled metrics for one result, as a dict. Descriptive output only."""
    enabled = descriptive_metrics_enabled(config)
    out = {}
    if enabled["profit_factor"]:
        out["profit_factor"] = profit_factor(r_values)
    if enabled["wfe"]:
        out["wfe"] = (walk_forward_efficiency(in_sample_r, out_of_sample_r)
                      if in_sample_r is not None and out_of_sample_r is not None
                      else None)
    if enabled["monte_carlo_drawdown"]:
        out["monte_carlo_drawdown"] = monte_carlo_drawdown(r_values)
    return out
