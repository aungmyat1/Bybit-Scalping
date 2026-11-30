"""Correlated exposure: correlated pairs are one bet, not several.

Source: "BTC Manual Scalping System", section 1 — "Treat correlated pairs as
shared exposure, not independent bets, so two or three simultaneous entries do
not stack into one oversized directional risk."

This matters for the runner specifically. The runner scans a watch list, and a
watch list of BTCUSDT, ETHUSDT and SOLUSDT looks like three independent
opportunities. It is not: in a risk-off move all three fall together, so three
"1% risk" positions are one 3% bet on the same thing.

The model here is deliberately simple and explicit rather than statistical. A
correlation group is declared, not estimated, because an estimated correlation
from a short window is itself unstable and would make the cap flicker.

Pure functions only. No clock, no network, no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

# Default group assignment. Declared, not inferred: BTC and the large-cap alts
# move together in a liquidation cascade, which is exactly when the cap matters.
DEFAULT_GROUPS = {
    "BTCUSDT": "crypto_major",
    "ETHUSDT": "crypto_major",
    "SOLUSDT": "crypto_major",
    "XRPUSDT": "crypto_major",
    "BNBUSDT": "crypto_major",
}

# Total risk allowed in one correlation group, as a fraction of equity.
DEFAULT_GROUP_RISK_CAP = Decimal("0.02")
# Total risk allowed across all groups.
DEFAULT_TOTAL_RISK_CAP = Decimal("0.03")


class ExposureError(ValueError):
    pass


def _d(value, field_name):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ExposureError(f"{field_name}: invalid numeric value") from None
    if not parsed.is_finite():
        raise ExposureError(f"{field_name}: must be finite")
    return parsed


@dataclass(frozen=True)
class Exposure:
    """One open or proposed position, as the cap needs to see it."""

    symbol: str
    risk_frac: Decimal
    side: str = "Buy"

    def __post_init__(self):
        if not self.symbol:
            raise ExposureError("symbol is required")
        if self.side not in ("Buy", "Sell"):
            raise ExposureError("side must be Buy or Sell")
        risk = _d(self.risk_frac, "risk_frac")
        if risk < 0:
            raise ExposureError("risk_frac must be non-negative")
        object.__setattr__(self, "risk_frac", risk)


def group_of(symbol, groups=None):
    """The correlation group for a symbol. Unknown symbols get their own group.

    An unknown symbol is not assumed to be uncorrelated with everything; it is
    assumed to be *unclassified*, which is why `check` treats an unknown symbol
    as its own group but still counts it against the total cap.
    """
    groups = groups if groups is not None else DEFAULT_GROUPS
    return groups.get(symbol, f"unclassified:{symbol}")


@dataclass(frozen=True)
class ExposureVerdict:
    """Whether a proposed position fits inside the caps."""

    allowed: bool
    group: str
    group_risk: Decimal
    total_risk: Decimal
    reason: str


def check(proposed, existing=(), *, groups=None,
          group_cap=DEFAULT_GROUP_RISK_CAP,
          total_cap=DEFAULT_TOTAL_RISK_CAP):
    """Check a proposed position against the group and total caps.

    Both caps are checked. The group cap is the one that catches the real
    failure: three correlated longs each inside the total cap but stacking into
    one oversized directional bet.
    """
    if not isinstance(proposed, Exposure):
        raise ExposureError("proposed must be an Exposure")
    existing = tuple(existing)
    for item in existing:
        if not isinstance(item, Exposure):
            raise ExposureError("existing must contain Exposure instances")
    gcap = _d(group_cap, "group_cap")
    tcap = _d(total_cap, "total_cap")
    if gcap <= 0 or tcap <= 0:
        raise ExposureError("caps must be positive")

    group = group_of(proposed.symbol, groups)
    group_risk = proposed.risk_frac + sum(
        (e.risk_frac for e in existing
         if group_of(e.symbol, groups) == group), Decimal("0"))
    total_risk = proposed.risk_frac + sum(
        (e.risk_frac for e in existing), Decimal("0"))

    if group_risk > gcap:
        return ExposureVerdict(
            False, group, group_risk, total_risk,
            f"GROUP_CAP: {group} would carry {group_risk * 100:.2f}% of "
            f"equity, cap is {gcap * 100:.2f}%. Correlated pairs are one bet.")
    if total_risk > tcap:
        return ExposureVerdict(
            False, group, group_risk, total_risk,
            f"TOTAL_CAP: {total_risk * 100:.2f}% of equity at risk, cap is "
            f"{tcap * 100:.2f}%")
    return ExposureVerdict(
        True, group, group_risk, total_risk,
        f"{group} at {group_risk * 100:.2f}%, total "
        f"{total_risk * 100:.2f}%")


def net_direction(existing, groups=None):
    """Net directional exposure per group, as (long_risk, short_risk).

    Two opposite positions in the same group are not additive risk — they
    partly cancel — but they are not free either, because both pay the
    round-trip cost. Reporting them separately is more honest than netting them
    to a single number.
    """
    groups = groups if groups is not None else DEFAULT_GROUPS
    out = {}
    for item in existing:
        group = group_of(item.symbol, groups)
        long_risk, short_risk = out.get(group, (Decimal("0"), Decimal("0")))
        if item.side == "Buy":
            long_risk += item.risk_frac
        else:
            short_risk += item.risk_frac
        out[group] = (long_risk, short_risk)
    return out
