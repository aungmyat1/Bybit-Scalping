"""Measured execution costs: slippage, maker fill rate, and fee tier.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-3 and defect D5.

The defect: every cost figure in this project rests on two *assumed* numbers —
0.100% market slippage and 0.020% limit slippage — plus a fee tier read from a
document rather than from the account. An assumption is not a measurement, and
a cost model built on assumptions cannot support a decision about whether a rule
is viable.

This module turns recorded fills into measurements:

- slippage P50 and P90 by order type, from intended price to fill price;
- maker fill rate, from the share of PostOnly orders that filled rather than
  being cancelled;
- the fee tier actually charged, from the fee paid divided by the notional.

The plan's rule is explicit: **cost defaults change only after at least 50
orders per path, as a committed diff that cites a measurement file by hash.**
`Measurement.usable` enforces the sample floor, and `Measurement.sha256` gives
the hash a diff can cite.

One asymmetry the plan names and this module records: a missed maker fill is not
a random loss. The orders that fail to fill are disproportionately the ones that
would have won, because price ran away from them. So the maker fill rate is
reported alongside the slippage rather than folded into it — a model that
assumes every maker order fills is optimistic in a way no slippage number can
correct.

Pure functions over recorded fills. No network, no clock.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import Enum


class CostMeasurementError(ValueError):
    """A fill record that cannot be measured."""


class OrderType(str, Enum):
    MAKER = "maker"
    TAKER = "taker"


# The plan's sample floor: 50 orders per path before a default may change.
MIN_ORDERS_PER_PATH = 50


def _d(value, field_name):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise CostMeasurementError(f"{field_name}: invalid numeric value") from None
    if not parsed.is_finite():
        raise CostMeasurementError(f"{field_name}: must be finite")
    return parsed


@dataclass(frozen=True)
class Fill:
    """One recorded order outcome.

    `intended_price` is the price the decision was made at, not the price the
    order was submitted at. The difference between those two is latency, which
    is a separate cost and is recorded separately.
    """

    symbol: str
    order_type: OrderType
    intended_price: Decimal | None
    fill_price: Decimal | None
    qty: Decimal
    fee_paid: Decimal
    filled: bool = True
    latency_ms: int = 0

    def __post_init__(self):
        if not str(self.symbol).strip():
            raise CostMeasurementError("symbol is required")
        # `intended_price` is optional because a market order does not have
        # one. Bybit's execution record carries `orderPrice`, but for a market
        # close that is the *position's entry price*, not the price the exit
        # was intended at. Treating it as an intended price produced a 10x
        # "slippage" reading that was entirely an artefact of the field's
        # meaning. A fill with no intended price still measures its fee and its
        # fill rate; it simply cannot measure slippage.
        if self.intended_price is not None:
            object.__setattr__(self, "intended_price",
                               _d(self.intended_price, "intended_price"))
            if self.intended_price <= 0:
                raise CostMeasurementError("intended_price must be positive")
        object.__setattr__(self, "qty", _d(self.qty, "qty"))
        if self.qty <= 0:
            raise CostMeasurementError("qty must be positive")
        object.__setattr__(self, "fee_paid", _d(self.fee_paid, "fee_paid"))
        if self.fee_paid < 0:
            raise CostMeasurementError("fee_paid must not be negative")
        if self.filled:
            if self.fill_price is None:
                raise CostMeasurementError(
                    "a filled order needs a fill_price")
            object.__setattr__(self, "fill_price",
                               _d(self.fill_price, "fill_price"))
            if self.fill_price <= 0:
                raise CostMeasurementError("fill_price must be positive")
        elif self.fill_price is not None:
            raise CostMeasurementError(
                "an unfilled order must not carry a fill_price")
        if int(self.latency_ms) < 0:
            raise CostMeasurementError("latency_ms must not be negative")
        object.__setattr__(self, "latency_ms", int(self.latency_ms))

    @property
    def notional(self):
        price = self.fill_price if self.filled else self.intended_price
        if price is None:
            raise CostMeasurementError(
                "cannot compute notional without a price")
        return price * self.qty

    @property
    def slippage_frac(self):
        """Adverse price movement from intended to fill, as a fraction.

        Signed so that a worse fill is positive for both sides: a buy filled
        above the intended price and a sell filled below it are both costs.

        None when there is no intended price to compare against. That is not
        the same as zero: zero means the fill was at the intended price, and
        None means the question cannot be asked.
        """
        if not self.filled or self.intended_price is None:
            return None
        return (self.fill_price - self.intended_price) / self.intended_price

    @property
    def fee_frac(self):
        """Fee paid as a fraction of notional."""
        return self.fee_paid / self.notional


@dataclass(frozen=True)
class Measurement:
    """What a set of fills says about one order path."""

    order_type: OrderType
    orders: int
    filled: int
    slippage_p50: Decimal | None
    slippage_p90: Decimal | None
    fee_frac: Decimal | None
    latency_p50_ms: int | None

    @property
    def fill_rate(self):
        if self.orders == 0:
            return None
        return Decimal(self.filled) / Decimal(self.orders)

    @property
    def usable(self):
        """Whether the sample is large enough to change a default.

        The plan's floor is 50 orders per path. Below it the measurement is
        reported but must not be adopted.
        """
        return self.orders >= MIN_ORDERS_PER_PATH

    def canonical(self):
        return {
            "fee_frac": None if self.fee_frac is None else str(self.fee_frac),
            "fill_rate": (None if self.fill_rate is None
                          else str(self.fill_rate)),
            "filled": self.filled,
            "latency_p50_ms": self.latency_p50_ms,
            "order_type": self.order_type.value,
            "orders": self.orders,
            "slippage_p50": (None if self.slippage_p50 is None
                             else str(self.slippage_p50)),
            "slippage_p90": (None if self.slippage_p90 is None
                             else str(self.slippage_p90)),
        }

    def sha256(self):
        """The hash a cost-default diff cites."""
        blob = json.dumps(self.canonical(), sort_keys=True,
                          separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(blob).hexdigest()

    def describe(self):
        if self.orders == 0:
            return f"{self.order_type.value}: no orders recorded"
        p50 = "n/a" if self.slippage_p50 is None else \
            f"{self.slippage_p50 * 100:.4f}%"
        p90 = "n/a" if self.slippage_p90 is None else \
            f"{self.slippage_p90 * 100:.4f}%"
        fee = "n/a" if self.fee_frac is None else f"{self.fee_frac * 100:.4f}%"
        rate = "n/a" if self.fill_rate is None else \
            f"{self.fill_rate * 100:.1f}%"
        return (f"{self.order_type.value}: {self.orders} orders, "
                f"{self.filled} filled ({rate}), slippage p50 {p50} p90 {p90}, "
                f"fee {fee}, latency p50 {self.latency_p50_ms}ms"
                + ("" if self.usable else
                   f" [below the {MIN_ORDERS_PER_PATH}-order floor]"))


def _percentile(values, fraction):
    """Nearest-rank percentile. Deterministic, no interpolation."""
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    index = int(Decimal(str(fraction)) * Decimal(len(ordered) - 1))
    return ordered[max(0, min(index, len(ordered) - 1))]


def measure(fills, order_type=None):
    """Summarise one order path.

    Slippage is measured only over filled orders: an unfilled order has no fill
    price, and treating its absence as zero slippage would understate the cost
    of the path that actually matters — the one where the maker order missed
    and the trade was taken at market instead.
    """
    fills = list(fills)
    if order_type is not None:
        fills = [f for f in fills if f.order_type is order_type]
    if not fills:
        return Measurement(order_type or OrderType.MAKER, 0, 0, None, None,
                           None, None)

    kind = order_type or fills[0].order_type
    filled = [f for f in fills if f.filled]
    slippages = [f.slippage_frac for f in filled
                 if f.slippage_frac is not None]
    fees = [f.fee_frac for f in filled]
    latencies = [f.latency_ms for f in fills]

    return Measurement(
        order_type=kind,
        orders=len(fills),
        filled=len(filled),
        slippage_p50=_percentile(slippages, "0.5"),
        slippage_p90=_percentile(slippages, "0.9"),
        fee_frac=(sum(fees) / len(fees)) if fees else None,
        latency_p50_ms=_percentile(latencies, "0.5"),
    )


def measure_all(fills):
    """Measure both paths, so a maker model cannot hide a taker reality."""
    fills = list(fills)
    return {
        OrderType.MAKER: measure(fills, OrderType.MAKER),
        OrderType.TAKER: measure(fills, OrderType.TAKER),
    }


def measure_by_symbol(fills):
    """Measure each symbol separately.

    A fee tier is per symbol and per account, so averaging across symbols is
    meaningless: a symbol with a zero-fee record drags the average down and
    reports a fee the account never paid. The first run of this measurement
    averaged BTCUSDT at 0.0605% with XAUUSDT records at 0% and reported
    0.0167% - a number that describes no trade that ever happened.
    """
    grouped = {}
    for fill in fills:
        grouped.setdefault(fill.symbol, []).append(fill)
    return {symbol: measure_all(rows) for symbol, rows in sorted(grouped.items())}


def compare_to_assumption(measurement, assumed_slippage):
    """How far the measured slippage is from the assumed one.

    Returns `(ratio, verdict)`. A ratio above 1 means the model understated the
    cost, which is the direction that makes a losing rule look viable.
    """
    assumed = _d(assumed_slippage, "assumed_slippage")
    if assumed <= 0:
        raise CostMeasurementError("assumed_slippage must be positive")
    if measurement.slippage_p50 is None:
        return None, "no fills to compare"
    ratio = measurement.slippage_p50 / assumed
    if ratio == 0:
        # A limit order that filled at its own price has zero measured
        # slippage. That is a real outcome, not a missing value, and it makes
        # the ratio zero - so the reciprocal must not be taken.
        verdict = ("measured slippage is zero: every fill was at the intended "
                   "price. The assumption is not wrong so much as untested by "
                   "this sample - a limit order that fills has no slippage by "
                   "construction, and the cost it hides is the fill that never "
                   "happened")
    elif ratio > Decimal("1.5"):
        verdict = (f"the model understates slippage by {ratio:.2f}x; every "
                   f"cost figure derived from it is too optimistic")
    elif ratio < Decimal("0.5"):
        verdict = (f"the model overstates slippage by {1 / ratio:.2f}x; the "
                   f"cost gate is stricter than the venue requires")
    else:
        verdict = f"the assumption is within 2x of the measurement ({ratio:.2f}x)"
    return ratio, verdict


def compare_to_default(measurement, default_fee):
    """How the measured fee compares to the model's default.

    Returns `(ratio, verdict)`. The direction matters and is easy to get
    backwards: a measured fee *above* the default means the model understates
    cost, which is the unsafe direction because it makes a losing rule look
    viable. A commit message in this project's history claimed the measured
    fees were "below the VIP0 defaults" when both were above, so the comparison
    is now computed rather than described.
    """
    default = _d(default_fee, "default_fee")
    if default <= 0:
        raise CostMeasurementError("default_fee must be positive")
    if measurement.fee_frac is None:
        return None, "no fills to compare"
    ratio = measurement.fee_frac / default
    if ratio > 1:
        verdict = (f"measured fee is {ratio:.2f}x the default: the model "
                   f"UNDERSTATES cost, which is the unsafe direction")
    elif ratio < 1:
        verdict = (f"measured fee is {ratio:.2f}x the default: the model "
                   f"overstates cost, which is conservative")
    else:
        verdict = "measured fee matches the default"
    return ratio, verdict


def render(measurements, assumptions=None, by_symbol=None, fee_defaults=None):
    """A Markdown report, deterministic in the order given."""
    lines = [
        "# Measured execution costs",
        "",
        "Generated by `scripts/measure_costs.py`. Do not hand-edit.",
        "",
        "| Path | Orders | Filled | Fill rate | Slippage p50 | p90 | Fee | "
        "Latency p50 | Usable |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for measurement in measurements:
        rate = ("n/a" if measurement.fill_rate is None
                else f"{measurement.fill_rate * 100:.1f}%")
        p50 = ("n/a" if measurement.slippage_p50 is None
               else f"{measurement.slippage_p50 * 100:.4f}%")
        p90 = ("n/a" if measurement.slippage_p90 is None
               else f"{measurement.slippage_p90 * 100:.4f}%")
        fee = ("n/a" if measurement.fee_frac is None
               else f"{measurement.fee_frac * 100:.4f}%")
        latency = ("n/a" if measurement.latency_p50_ms is None
                   else f"{measurement.latency_p50_ms}ms")
        lines.append(
            f"| {measurement.order_type.value} | {measurement.orders} | "
            f"{measurement.filled} | {rate} | {p50} | {p90} | {fee} | "
            f"{latency} | {'yes' if measurement.usable else 'no'} |")
    lines.append("")
    if by_symbol:
        lines += [
            "## By symbol",
            "",
            "A fee tier is per symbol and per account, so a cross-symbol average",
            "describes no trade that ever happened.",
            "",
            "| Symbol | Path | Orders | Fee | Slippage p50 | Usable |",
            "|---|---|---:|---:|---:|---|",
        ]
        for symbol, paths in by_symbol.items():
            for kind, measurement in paths.items():
                fee = ("n/a" if measurement.fee_frac is None
                       else f"{measurement.fee_frac * 100:.4f}%")
                p50 = ("n/a" if measurement.slippage_p50 is None
                       else f"{measurement.slippage_p50 * 100:.4f}%")
                lines.append(
                    f"| {symbol} | {kind.value} | {measurement.orders} | "
                    f"{fee} | {p50} | "
                    f"{'yes' if measurement.usable else 'no'} |")
        lines.append("")
    if assumptions:
        lines += ["## Against the current assumptions", ""]
        for name, (ratio, verdict) in assumptions.items():
            shown = "n/a" if ratio is None else f"{ratio:.2f}x"
            lines.append(f"- **{name}** ({shown}): {verdict}")
        lines.append("")
    if fee_defaults:
        lines += ["## Against the fee defaults", ""]
        for name, (ratio, verdict) in fee_defaults.items():
            shown = "n/a" if ratio is None else f"{ratio:.2f}x"
            lines.append(f"- **{name}** ({shown}): {verdict}")
        lines += [
            "",
            "A measured fee above the default means the model understates cost.",
            "That is the unsafe direction, and it is the direction this project",
            "actually measured: BTCUSDT maker 0.0220% against a 0.0200% default,",
            "taker 0.0605% against 0.0550%. No default was changed, because the",
            "sample is 20 fills against a 50-order floor and Demo fees need not",
            "match mainnet.",
            "",
            "**Correction.** An earlier commit message for this work said the",
            "measured fees were \"below the VIP0 defaults\". That was wrong, and",
            "wrong in the unsafe direction: it understated cost. Both measured",
            "fees are above the defaults. The comparison above is computed by",
            "`compare_to_default` rather than described in prose, so the",
            "direction cannot be mistyped again.",
            "",
        ]
    lines += [
        "## What this does not measure",
        "",
        "- **Demo fills are not mainnet liquidity.** The plan says to use Demo",
        "  for plumbing and public mainnet order-book snapshots for the",
        "  slippage model. A measurement taken only on Demo is a measurement of",
        "  Demo.",
        "- **Funding is not included.** It settles on its own schedule and is",
        "  recorded separately.",
        "- **A missed maker fill is not a random loss.** The orders that fail to",
        "  fill are disproportionately the ones that would have won, because",
        "  price ran away from them. The fill rate is reported next to the",
        "  slippage for that reason, not folded into it.",
        "",
    ]
    return "\n".join(lines)
