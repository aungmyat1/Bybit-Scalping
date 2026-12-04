"""FD-1a stage 2: pair ranking inside a window, plus the unfiltered baseline.

The card asks for this, in this order:

1. rank the pairs within each top window using **volume rank, spread,
   `range_to_cost >= 3`, ATR % and BTC correlation**;
2. output the **unfiltered baseline net expectancy per cell**.

The two are separate on purpose. The baseline is reported for every cell
*before* any filter, so a filter that improves the ranking but turns a positive
baseline negative is visible rather than hidden. Kill-first is the card's rule:
if the unfiltered core is at or below zero the card records `DEV_REJECTED` and
no filter is allowed to rescue it.

Sample floor (OD-b, open). The floor is a config value with **no default**.
While it is unset, `rank_pairs` refuses to label *any* pair as good: every
label is `FLOOR_UNSET` and `good` is False throughout. That is the whole point
of the rule — an unset floor cannot silently behave like a permissive one.

`n` is not chosen here either. Like stage 1, this module carries the count that
the config names and refuses to invent one.

**Guard (F-04).** `rank_pairs()` and `baselines()` both take a required
`data_class` and call `refuse_holdout()` before they touch their input, so a
protected or holdout population is refused before a single row is read. There is
no default class.

Pure functions. No clock, no network, no I/O. Deterministic ordering: the sort
key is explicit and every tie breaks on the pair's name, so two runs over the
same input produce the same order.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal

from bybit_ai_exec.edgelab.guard import refuse_holdout

# The card's eligibility threshold for the chance the window is worth the cost.
RANGE_TO_COST_MIN = Decimal("3")

# Closed label vocabulary.
GOOD = "GOOD"
INSUFFICIENT_SAMPLE = "INSUFFICIENT_SAMPLE"
FLOOR_UNSET = "FLOOR_UNSET"
RANGE_TO_COST_FAIL = "RANGE_TO_COST_FAIL"


class Stage2Error(ValueError):
    """A stage 2 input or configuration is not usable."""


def _d(value, field):
    try:
        parsed = Decimal(str(value))
    except Exception:  # noqa: BLE001
        raise Stage2Error(f"{field}: not a number") from None
    if not parsed.is_finite():
        raise Stage2Error(f"{field}: must be finite")
    return parsed


@dataclass(frozen=True)
class PairInput:
    """One candidate pair inside one window cell.

    Every field is an input the caller measured or declared; nothing is derived
    from a rule hidden in this module, so the ranking is reproducible from the
    row alone.
    """

    symbol: str
    window_key: tuple
    volume_rank: int
    spread_fraction: Decimal
    range_to_cost: Decimal
    atr_pct: Decimal
    btc_correlation: Decimal
    trades_n: int | None = None
    setups_n: int | None = None
    bars_n: int | None = None
    baseline_net_expectancy_r: Decimal | None = None

    def __post_init__(self):
        if not self.symbol:
            raise Stage2Error("symbol is required")
        if not isinstance(self.volume_rank, int) or isinstance(self.volume_rank, bool):
            raise Stage2Error("volume_rank must be an int")
        if self.volume_rank < 1:
            raise Stage2Error("volume_rank is 1-based; 1 is the highest volume")
        object.__setattr__(self, "window_key", tuple(self.window_key))
        for name in ("spread_fraction", "range_to_cost", "atr_pct",
                     "btc_correlation"):
            object.__setattr__(self, name, _d(getattr(self, name), name))
        if self.spread_fraction < 0:
            raise Stage2Error("spread_fraction must not be negative")
        if self.atr_pct < 0:
            raise Stage2Error("atr_pct must not be negative")
        for name in ("trades_n", "setups_n", "bars_n"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, int)
                                      or isinstance(value, bool) or value < 0):
                raise Stage2Error(f"{name} must be a non-negative int or None")
        if self.baseline_net_expectancy_r is not None:
            object.__setattr__(self, "baseline_net_expectancy_r",
                               _d(self.baseline_net_expectancy_r,
                                  "baseline_net_expectancy_r"))

    def count(self, n_definition):
        """The count the config named, or None while OD-b is open."""
        if n_definition is None:
            return None
        mapping = {"trades": self.trades_n, "setups": self.setups_n,
                   "bars": self.bars_n}
        if n_definition not in mapping:
            raise Stage2Error(
                f"n_definition must be one of {sorted(mapping)} or None")
        return mapping[n_definition]


@dataclass(frozen=True)
class PairRanking:
    pair: PairInput
    n: int | None
    n_definition: str | None
    eligible: bool
    good: bool
    label: str
    reasons: tuple
    rank: int | None = None

    def as_dict(self):
        return {
            "symbol": self.pair.symbol,
            "window_key": list(self.pair.window_key),
            "volume_rank": self.pair.volume_rank,
            "spread_fraction": str(self.pair.spread_fraction),
            "range_to_cost": str(self.pair.range_to_cost),
            "atr_pct": str(self.pair.atr_pct),
            "btc_correlation": str(self.pair.btc_correlation),
            "n": self.n,
            "n_definition": self.n_definition,
            "eligible": self.eligible,
            "good": self.good,
            "label": self.label,
            "reasons": list(self.reasons),
            "rank": self.rank,
            "baseline_net_expectancy_r": (
                None if self.pair.baseline_net_expectancy_r is None
                else str(self.pair.baseline_net_expectancy_r)),
        }


@dataclass(frozen=True)
class Baseline:
    """The unfiltered baseline, reported for every cell before any filter."""

    window_key: tuple
    members: int
    net_expectancy_r: Decimal | None
    positive_members: int
    note: str

    def as_dict(self):
        return {
            "window_key": list(self.window_key),
            "members": self.members,
            "net_expectancy_r": (None if self.net_expectancy_r is None
                                 else str(self.net_expectancy_r)),
            "positive_members": self.positive_members,
            "note": self.note,
        }


def _median(values):
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def baselines(pairs, *, data_class):
    """Unfiltered net expectancy per window cell.

    The mean of the members' `baseline_net_expectancy_r`, over the members that
    report one. A cell where no member reports one gets `None`, not zero:
    absence of a measurement is not a measurement of zero.

    The guard runs before the input is read (F-04).
    """
    refuse_holdout(data_class)
    grouped = {}
    for pair in pairs:
        grouped.setdefault(pair.window_key, []).append(pair)
    out = []
    for key in sorted(grouped):
        members = grouped[key]
        measured = [p.baseline_net_expectancy_r for p in members
                    if p.baseline_net_expectancy_r is not None]
        out.append(Baseline(
            window_key=key, members=len(members),
            net_expectancy_r=(sum(measured, Decimal(0)) / len(measured)
                              if measured else None),
            positive_members=sum(1 for v in measured if v > 0),
            note=("unfiltered: every member of the cell is included, before "
                  "the floor and before range_to_cost"),
        ))
    return out


def rank_pairs(pairs, *, data_class, sample_floor, n_definition=None,
               min_range_to_cost=RANGE_TO_COST_MIN):
    """Rank the pairs. Never labels a pair good while the floor is unset.

    `sample_floor=None` means the owner has not set it (OD-b open). The
    function then returns every pair with `label=FLOOR_UNSET`, `eligible=False`
    and `good=False`, and no ranks.

    `data_class` is required and has no default (F-04). The guard runs before
    `list(pairs)`, so a refused population is not even iterated.
    """
    refuse_holdout(data_class)
    pairs = list(pairs)
    min_ratio = _d(min_range_to_cost, "min_range_to_cost")
    if sample_floor is not None:
        if not isinstance(sample_floor, int) or isinstance(sample_floor, bool):
            raise Stage2Error("sample_floor must be an int or None")
        if sample_floor < 0:
            raise Stage2Error("sample_floor must not be negative")

    floor_unset = sample_floor is None
    scored = []
    for pair in pairs:
        reasons = []
        n = pair.count(n_definition)
        if floor_unset:
            label = FLOOR_UNSET
            reasons.append("sample floor is unset (OD-b open): ranking refuses "
                           "to label any cell as good")
        elif n is None:
            label = INSUFFICIENT_SAMPLE
            reasons.append("n is unavailable because n_definition is unset")
        elif n < sample_floor:
            label = INSUFFICIENT_SAMPLE
            reasons.append(f"n={n} below the sample floor {sample_floor}")
        elif pair.range_to_cost < min_ratio:
            label = RANGE_TO_COST_FAIL
            reasons.append(
                f"range_to_cost {pair.range_to_cost} below {min_ratio}")
        else:
            label = GOOD
        eligible = label in (GOOD, RANGE_TO_COST_FAIL)
        good = label == GOOD
        if label == RANGE_TO_COST_FAIL:
            reasons.append("eligible on sample but fails the cost ratio")
        scored.append(PairRanking(pair=pair, n=n, n_definition=n_definition,
                                  eligible=eligible, good=good, label=label,
                                  reasons=tuple(reasons)))

    # Deterministic order: good pairs first, then by volume rank, then a wider
    # ATR, then a higher range_to_cost, then a lower spread, then higher BTC
    # correlation, then the symbol name so two equal rows still order stably.
    def sort_key(ranking):
        pair = ranking.pair
        return (
            0 if ranking.good else 1,
            pair.volume_rank,
            -pair.atr_pct,
            -pair.range_to_cost,
            pair.spread_fraction,
            -pair.btc_correlation,
            pair.symbol,
        )

    ordered = sorted(scored, key=sort_key)
    if floor_unset:
        return [PairRanking(**{**r.__dict__, "rank": None}) for r in ordered]
    # Only good pairs are ranked; a non-good pair keeps rank None so nothing
    # downstream can mistake a labelled-as-weak row for a recommendation.
    out = []
    next_rank = 1
    for ranking in ordered:
        if ranking.good:
            out.append(PairRanking(**{**ranking.__dict__, "rank": next_rank}))
            next_rank += 1
        else:
            out.append(ranking)
    return out


def top_window(pairs, *, key_of=None):
    """The window key with the most pairs, or the lowest sorted key on a tie."""
    grouped = {}
    for pair in pairs:
        grouped.setdefault(pair.window_key, 0)
        grouped[pair.window_key] += 1
    if not grouped:
        return None
    best = max(grouped.values())
    return sorted(k for k, v in grouped.items() if v == best)[0]


def table_digest(rankings, baseline_rows):
    """Content hash of a stage 2 result, so two runs can be compared."""
    payload = json.dumps(
        {"rankings": [r.as_dict() for r in rankings],
         "baselines": [b.as_dict() for b in baseline_rows]},
        sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def render_rankings(rankings):
    header = ("rank", "symbol", "vol", "spread", "r2c", "atr%", "btc_corr",
              "n", "label", "baseline_r")
    lines = ["  ".join(f"{h:>10}" for h in header)]
    for r in rankings:
        lines.append("  ".join(f"{v:>10}" for v in (
            "-" if r.rank is None else r.rank,
            r.pair.symbol,
            r.pair.volume_rank,
            f"{r.pair.spread_fraction:.5f}",
            f"{r.pair.range_to_cost:.3f}",
            f"{r.pair.atr_pct:.4f}",
            f"{r.pair.btc_correlation:.3f}",
            "-" if r.n is None else r.n,
            r.label,
            "-" if r.pair.baseline_net_expectancy_r is None
            else f"{r.pair.baseline_net_expectancy_r:+.4f}",
        )))
    return "\n".join(lines)


def render_baselines(rows):
    header = ("window_key", "members", "net_expectancy_r", "positive")
    lines = ["  ".join(f"{h:>22}" for h in header)]
    for row in rows:
        lines.append("  ".join(f"{v:>22}" for v in (
            "|".join(row.window_key),
            row.members,
            "-" if row.net_expectancy_r is None
            else f"{row.net_expectancy_r:+.4f}",
            row.positive_members,
        )))
    return "\n".join(lines)
