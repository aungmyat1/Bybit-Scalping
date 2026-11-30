"""Cost model: fee floor and net-EV gate for scalping setups.

Ported from aungmyat1/simple-smc-ag-trading-bot smc_bot/fee_gate.py.
Adapted to Decimal and fail-closed style; adds the objective's 3x rule.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

# Bybit V5 linear perpetual, VIP0. Re-verify against the live account tier
# before any cost claim; these are defaults, not authority.
MAKER_FEE = Decimal("0.0002")
TAKER_FEE = Decimal("0.00055")

MAX_FEE_R = Decimal("0.15")
MIN_NET_EV_R = Decimal("0")
MIN_GROSS_MULTIPLE = Decimal("3")


class CostError(ValueError):
    pass


def _d(value, field):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise CostError(f"{field}: invalid numeric value") from None
    if not parsed.is_finite():
        raise CostError(f"{field}: must be finite")
    return parsed


def round_trip_fee(entry_is_maker=True, exit_is_maker=True,
                   maker_fee=MAKER_FEE, taker_fee=TAKER_FEE):
    """Round-trip fee as a fraction of notional."""
    entry = _d(maker_fee, "maker_fee") if entry_is_maker else _d(taker_fee, "taker_fee")
    exit_ = _d(maker_fee, "maker_fee") if exit_is_maker else _d(taker_fee, "taker_fee")
    if entry < 0 or exit_ < 0:
        raise CostError("fees must be non-negative")
    return entry + exit_


def fee_in_r(entry, stop, round_trip):
    """Fee expressed as a fraction of R (the stop distance).

    A tight stop makes the fee a larger share of risk. This is the unit that
    matters for a stop-sized scalp, not the fee as a share of notional.
    """
    entry_d = _d(entry, "entry")
    stop_d = _d(stop, "stop")
    rt = _d(round_trip, "round_trip")
    if entry_d <= 0 or stop_d <= 0:
        raise CostError("entry and stop must be positive")
    if rt < 0:
        raise CostError("round_trip must be non-negative")
    stop_dist = abs(entry_d - stop_d)
    if stop_dist == 0:
        raise CostError("entry and stop must differ")
    return entry_d * rt / stop_dist


def net_ev_r(win_prob, reward_r, fee_r, funding_r=Decimal("0")):
    """Expected value in R, net of fees and funding."""
    p = _d(win_prob, "win_prob")
    reward = _d(reward_r, "reward_r")
    fee = _d(fee_r, "fee_r")
    funding = _d(funding_r, "funding_r")
    if not (0 <= p <= 1):
        raise CostError("win_prob must be within [0, 1]")
    if reward <= 0:
        raise CostError("reward_r must be positive")
    return p * reward - (1 - p) - fee - funding


def min_gross_move(round_trip, multiple=MIN_GROSS_MULTIPLE):
    """Minimum gross price move, as a fraction of notional, to clear costs.

    Objective rule: a setup whose expected gross move is below 3x round-trip
    cost is noise, not a scalp.
    """
    rt = _d(round_trip, "round_trip")
    mult = _d(multiple, "multiple")
    if rt < 0:
        raise CostError("round_trip must be non-negative")
    if mult <= 0:
        raise CostError("multiple must be positive")
    return rt * mult


@dataclass(frozen=True)
class FeeVerdict:
    fee_r: Decimal
    net_ev_r: Decimal
    passed: bool
    reason: str


def evaluate(entry, stop, reward_r, win_prob, *,
             entry_is_maker=True, exit_is_maker=True,
             maker_fee=MAKER_FEE, taker_fee=TAKER_FEE,
             max_fee_r=MAX_FEE_R, min_net_ev_r=MIN_NET_EV_R,
             funding_r=Decimal("0")):
    """Fee-floor and net-EV gate. Returns a verdict; never raises on a reject."""
    rt = round_trip_fee(entry_is_maker, exit_is_maker, maker_fee, taker_fee)
    fr = fee_in_r(entry, stop, rt)
    ev = net_ev_r(win_prob, reward_r, fr, funding_r)
    limit = _d(max_fee_r, "max_fee_r")
    floor = _d(min_net_ev_r, "min_net_ev_r")
    if fr > limit:
        return FeeVerdict(
            fr, ev, False,
            f"FEE_FLOOR: fee={fr:.4f}R > max {limit:.4f}R (stop too tight)",
        )
    if ev < floor:
        return FeeVerdict(fr, ev, False, f"NET_EV: {ev:.4f}R < min {floor:.4f}R")
    return FeeVerdict(fr, ev, True, "ok")
