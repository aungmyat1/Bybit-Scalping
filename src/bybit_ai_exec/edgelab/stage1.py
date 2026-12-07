"""FD-1a stage 1: window scoring.

Input: bars plus a cost model. Output: one row per window cell, where a cell is
the cross product of the declared window dimensions.

Per cell (FUNNEL_DEV_CARD.md, stage 1):

- **setup density** — setups per 100 bars in the cell
- **net range divided by round-trip cost** — the card's `range_to_cost`, and its
  net form `(median_range - cost_in_price) / cost_in_price`
- **n** — reported as `None` with `n_definition` `None`

`n` is deliberately unresolved. OD-b is open and the card says "trades, setups
and bars are different counts; the owner fixes which one before OD-b is set".
This module therefore computes **all three** raw counts and refuses to pick one:
a cell carries `bars_n`, `setups_n`, `trades_n` and an `n` that stays `None`
until the config names a definition. Picking one here would pre-empt OD-b.

Deterministic and cacheable: the table is a pure function of (bar content, cost
fraction, dimensions, setup detector, ATR period, funding grid). No clock, no
network, no I/O. `table_digest()` is the content hash of the produced table and
is what the driver compares between two runs.

**Guard (F-04).** Every public function here that reads bars takes a required
`data_class` and calls `refuse_holdout()` **before** it touches its input, so a
protected or holdout series is refused without a single bar being read. There is
no default class: an unlabelled population is refused rather than assumed to be
development data.

FD-1a is tooling on synthetic fixtures (D34). Nothing here is a gate, a verdict
or an edge claim. `windows.py` supplies the session labels and `strategy.
opening_range_fade.atr_series` supplies the ATR series; neither is modified.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal

from bybit_ai_exec.edgelab.guard import refuse_holdout
from bybit_ai_exec.seal import refuse_sealed
from bybit_ai_exec.strategy.opening_range_fade import atr_series
from bybit_ai_exec.windows import classify

# The dimensions the card names. A configuration declares the subset it uses;
# the cross product is taken over that subset only.
ALL_DIMENSIONS = ("session", "hour", "weekday", "atr_regime",
                  "funding_proximity")
# Each dimension folded into the hour of the day, so a cell is small enough to
# hold a sample. Widening this is a config change, not a code change.
DEFAULT_DIMENSIONS = ("session", "hour", "atr_regime")

# ATR regime buckets: terciles of the ATR distribution over the scored bars.
# `warmup` holds bars that have no ATR yet, so they are visible rather than
# silently folded into `low`.
ATR_REGIMES = ("low", "mid", "high")
ATR_WARMUP = "warmup"

# Bybit perpetual funding on this venue settles every 8 hours. The grid is a
# parameter, not a reading of the funding series.
DEFAULT_FUNDING_HOURS = (0, 8, 16)
DEFAULT_PROXIMITY_MINUTES = 30

# The ATR period the regime uses. Same value the existing strategies use.
DEFAULT_ATR_PERIOD = 14

# The n definitions the owner may choose from (OD-b). No default: the config
# must name one before `n` becomes a number.
N_DEFINITIONS = ("trades", "setups", "bars")


class Stage1Error(ValueError):
    """A stage 1 input or configuration is not usable."""


@dataclass(frozen=True)
class CostModel:
    """The cost side of a stage 1 run, in the form the cell arithmetic needs.

    `round_trip_fraction` is `costs.round_trip_cost()` — fees both sides plus
    slippage, as a fraction of notional. The price-unit figure for a cell is
    that fraction times the cell's reference price, so the cell holds one
    number that does not depend on the reference price at all:

        range_to_cost = median(high - low) / (round_trip_fraction * ref_price)

    Neither spread nor funding is invented here. `costs-v1` as implemented in
    `costs.py` carries fee plus slippage; a spread term would have to be
    supplied by a caller who measured one.
    """

    round_trip_fraction: Decimal
    version: str = "costs-v1"

    def __post_init__(self):
        value = Decimal(str(self.round_trip_fraction))
        if not value.is_finite() or value <= 0:
            raise Stage1Error("round_trip_fraction must be finite and positive")
        object.__setattr__(self, "round_trip_fraction", value)
        if not self.version:
            raise Stage1Error("version is required")

    def cost_in_price(self, reference_price):
        price = Decimal(str(reference_price))
        if not price.is_finite() or price <= 0:
            raise Stage1Error("reference_price must be finite and positive")
        return self.round_trip_fraction * price


@dataclass(frozen=True)
class WindowCell:
    """One window cell: a dimension tuple with its counts and its ratio."""

    key: tuple
    dimensions: tuple
    bars_n: int
    setups_n: int
    trades_n: int | None
    n: int | None
    n_definition: str | None
    setup_density_pct: Decimal | None
    median_range: Decimal | None
    reference_price: Decimal | None
    cost_in_price: Decimal | None
    range_to_cost: Decimal | None
    net_range_over_cost: Decimal | None

    def as_dict(self):
        return {
            "dimensions": list(self.dimensions),
            "key": list(self.key),
            "bars_n": self.bars_n,
            "setups_n": self.setups_n,
            "trades_n": self.trades_n,
            "n": self.n,
            "n_definition": self.n_definition,
            "setup_density_pct": _s(self.setup_density_pct),
            "median_range": _s(self.median_range),
            "reference_price": _s(self.reference_price),
            "cost_in_price": _s(self.cost_in_price),
            "range_to_cost": _s(self.range_to_cost),
            "net_range_over_cost": _s(self.net_range_over_cost),
        }


def _s(value):
    """Decimal as a canonical string, or None. Never a float."""
    return None if value is None else str(value)


def _d(value, field):
    try:
        parsed = Decimal(str(value))
    except Exception:  # noqa: BLE001 - Decimal raises several types
        raise Stage1Error(f"{field}: not a number") from None
    if not parsed.is_finite():
        raise Stage1Error(f"{field}: must be finite")
    return parsed


# ---------------------------------------------------------------------------
# Dimension values
# ---------------------------------------------------------------------------

def _session_of(moment, releases=()):
    """The window label from `windows.classify`, so the vocabulary is shared."""
    return classify(moment, releases=releases).kind.value


def _atr_buckets(bars, period, *, causal=False):
    """Tercile bucket per bar: 'low' | 'mid' | 'high', or 'warmup'."""
    series = atr_series(bars, period)
    defined = sorted(v for v in series if v is not None)
    out = [ATR_WARMUP] * len(bars)
    if not defined:
        return out
    lower = defined[int(len(defined) / 3)]
    upper = defined[int(2 * len(defined) / 3)]

    def bucket(value):
        if value <= lower:
            return ATR_REGIMES[0]
        if value <= upper:
            return ATR_REGIMES[1]
        return ATR_REGIMES[2]

    history = []
    for index, value in enumerate(series):
        if value is not None:
            if causal:
                # Entry is at this bar's close. Only ATR observations available
                # by that close may determine its percentile label.
                import bisect
                bisect.insort(history, value)
                lo = history[len(history) // 3]
                hi = history[2 * len(history) // 3]
                out[index] = ("low" if value <= lo else
                              "mid" if value <= hi else "high")
            else:
                out[index] = bucket(value)
    return out


def _funding_bucket(moment, funding_hours, proximity_minutes):
    """'near' when the bar opens within `proximity_minutes` of a funding time.

    The distance is circular over the day, so 23:50 is 10 minutes from 00:00.
    """
    minute_of_day = moment.hour * 60 + moment.minute
    best = None
    for hour in funding_hours:
        target = int(hour) * 60
        delta = abs(minute_of_day - target) % (24 * 60)
        delta = min(delta, 24 * 60 - delta)
        best = delta if best is None else min(best, delta)
    if best is None:
        return "unavailable"
    return "near" if best <= int(proximity_minutes) else "far"


def dimension_values(bars, *, data_class, dimensions,
                     atr_period=DEFAULT_ATR_PERIOD,
                     funding_hours=DEFAULT_FUNDING_HOURS,
                     proximity_minutes=DEFAULT_PROXIMITY_MINUTES, releases=(),
                     causal_atr=False):
    """The value of every declared dimension at every bar index.

    The guard runs first, so a refused population is never iterated.
    """
    refuse_holdout(data_class)
    bars = refuse_sealed(bars, context="funnel window membership")
    unknown = set(dimensions) - set(ALL_DIMENSIONS)
    if unknown:
        raise Stage1Error(f"unknown dimensions: {sorted(unknown)}")
    if not dimensions:
        raise Stage1Error("at least one dimension is required")
    atr = (_atr_buckets(bars, atr_period, causal=causal_atr)
           if "atr_regime" in dimensions else None)
    funding = (funding_hours, proximity_minutes)
    rows = []
    for index, bar in enumerate(bars):
        values = {}
        for dimension in dimensions:
            if dimension == "session":
                values["session"] = _session_of(bar.open_utc, releases)
            elif dimension == "hour":
                values["hour"] = f"{bar.open_utc.hour:02d}"
            elif dimension == "weekday":
                values["weekday"] = bar.open_utc.strftime("%a")
            elif dimension == "atr_regime":
                values["atr_regime"] = atr[index]
            elif dimension == "funding_proximity":
                values["funding_proximity"] = _funding_bucket(
                    bar.open_utc, funding[0], funding[1])
        rows.append(tuple(values[d] for d in dimensions))
    return rows


def _median(values):
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def score_windows(bars, *, data_class, cost, setup_fn,
                  dimensions=DEFAULT_DIMENSIONS,
                  atr_period=DEFAULT_ATR_PERIOD,
                  funding_hours=DEFAULT_FUNDING_HOURS,
                  proximity_minutes=DEFAULT_PROXIMITY_MINUTES,
                  n_definition=None, releases=(), trade_records=None,
                  causal_atr=False):
    """Score every window cell. Deterministic; safe to cache on the inputs.

    `setup_fn(bars, index) -> bool` is the setup detector. It is required and
    has no default, so no rule is hidden in this module: the caller names the
    detector and it is part of the cache key.

    `data_class` is required and has no default (F-04). The guard runs before
    `list(bars)`, so a refused population is not even iterated.
    """
    refuse_holdout(data_class)
    # OD-3 (D39): a development stage refuses any sealed bar outright.
    bars = refuse_sealed(bars, context="funnel stage 1")
    if not bars:
        return []
    if not callable(setup_fn):
        raise Stage1Error("setup_fn must be callable")
    if n_definition is not None and n_definition not in N_DEFINITIONS:
        raise Stage1Error(
            f"n_definition must be one of {N_DEFINITIONS} or None")
    dimensions = tuple(dimensions)
    keys = dimension_values(bars, data_class=data_class, dimensions=dimensions,
                            atr_period=atr_period,
                            funding_hours=funding_hours,
                            proximity_minutes=proximity_minutes, releases=releases,
                            causal_atr=causal_atr)
    trade_counts = {}
    if trade_records is not None:
        seen = set()
        for trade in trade_records:
            index = trade["entry_index"]
            end = trade["exit_index"]
            if (type(index) is not int or type(end) is not int
                    or not 0 <= index <= end < len(bars)):
                raise Stage1Error("trade indices outside scored bars")
            if (trade["entry_utc"] != bars[index].open_utc
                    or trade["exit_utc"] != bars[end].open_utc
                    or trade["bars_held"] != end - index):
                raise Stage1Error("trade timestamps/duration disagree with bars")
            if index in seen:
                raise Stage1Error("duplicate trade entry")
            seen.add(index)
            trade_counts[keys[index]] = trade_counts.get(keys[index], 0) + 1
    buckets = {}
    for index, bar in enumerate(bars):
        cell = buckets.setdefault(keys[index], {"ranges": [], "closes": [],
                                                "bars": 0, "setups": 0})
        cell["ranges"].append(bar.high - bar.low)
        cell["closes"].append(bar.close)
        cell["bars"] += 1
        if setup_fn(bars, index):
            cell["setups"] += 1

    out = []
    for key in sorted(buckets):
        cell = buckets[key]
        reference = _median(cell["closes"])
        median_range = _median(cell["ranges"])
        cost_in_price = cost.cost_in_price(reference) if reference else None
        ratio = (median_range / cost_in_price) if cost_in_price else None
        # Net is defined as the gross ratio minus one, so the two columns can
        # never disagree by a rounding digit: the subtraction is exact.
        net_ratio = (ratio - 1) if ratio is not None else None
        density = (Decimal(cell["setups"]) * 100 / cell["bars"]
                   if cell["bars"] else None)
        counts = {"bars": cell["bars"], "setups": cell["setups"],
                  "trades": (trade_counts.get(key, 0)
                             if trade_records is not None else None)}
        n = counts[n_definition] if n_definition else None
        out.append(WindowCell(
            key=key, dimensions=dimensions,
            bars_n=cell["bars"], setups_n=cell["setups"],
            trades_n=counts["trades"],
            n=n, n_definition=n_definition,
            setup_density_pct=density, median_range=median_range,
            reference_price=reference, cost_in_price=cost_in_price,
            range_to_cost=ratio, net_range_over_cost=net_ratio))
    return out


def table_digest(cells):
    """Content hash of a window table. Two identical runs must agree."""
    payload = json.dumps([c.as_dict() for c in cells], sort_keys=True,
                         separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _cell_payload(cells):
    return [c.as_dict() for c in cells]


def to_json(cells):
    """Canonical JSON bytes for the table, for a cache entry or a diff."""
    return json.dumps(_cell_payload(cells), sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def render_table(cells, *, limit=None):
    """A fixed-width table for the driver's output. ASCII only."""
    header = ("session", "hour", "atr", "bars", "setups", "density%",
              "median_range", "range_to_cost", "net_over_cost")
    lines = ["  ".join(f"{h:>13}" for h in header)]
    for cell in cells[:limit] if limit else cells:
        row = (cell.key + ("",) * 3)[:3]
        lines.append("  ".join(f"{v:>13}" for v in (
            row[0], row[1], row[2],
            cell.bars_n, cell.setups_n,
            "-" if cell.setup_density_pct is None
            else f"{cell.setup_density_pct:.2f}",
            "-" if cell.median_range is None else f"{cell.median_range:.2f}",
            "-" if cell.range_to_cost is None else f"{cell.range_to_cost:.3f}",
            "-" if cell.net_range_over_cost is None
            else f"{cell.net_range_over_cost:.3f}",
        )))
    return "\n".join(lines)
