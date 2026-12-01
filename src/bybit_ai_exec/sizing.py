"""Position sizing and margin arithmetic.

Source: "BTC Margin Calculation" (VT Markets / MT5 worked examples), recorded
in docs/archive/PLAYBOOK.md §13.

The one idea this module exists to enforce: **leverage does not change risk.**
Leverage changes how much equity is locked as margin, and therefore how far
price can move before a stop-out. It does not change the loss on a stopped-out
trade, which is set by position size and stop distance alone.

That distinction matters here because the project's cost problem is a
*stop-distance* problem, not a margin problem. A wider stop lowers the cost in
R but raises the loss per unit of size, so the two must be solved together.

Pure functions only. No clock, no network, no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

# Bybit USDT perpetual BTCUSDT: one contract is one BTC, so contract size is 1.
# Kept as a parameter because a CFD broker may quote 1 lot = 1 BTC while an
# inverse contract quotes 1 lot = 100 USD.
DEFAULT_CONTRACT_SIZE = Decimal("1")

# Fail-closed defaults. A position that locks more than this share of equity as
# margin has no room to absorb an adverse move before a stop-out.
MAX_MARGIN_UTILISATION = Decimal("0.30")
# Risk per trade as a share of equity. 1% is the strict end of the usual range.
DEFAULT_RISK_PCT = Decimal("0.01")

class SizingError(ValueError):
    pass


def assert_leverage(leverage, max_leverage=None):
    """Refuse leverage outside (0, max_leverage].

    The only risk check that survived from the original `risk/engine.py`. It
    lives here because leverage is margin arithmetic, and because keeping a
    second risk module whose other constants disagreed with the live system was
    how a limit gets changed in the wrong file.

    `max_leverage` defaults to the declared limit. A caller that has a `Limits`
    object must pass `limits.max_leverage`, otherwise the configured value is
    declared and never read - which is the defect this project already had once.
    """
    from .limits import DEFAULT_MAX_LEVERAGE

    lev = _d(leverage, "leverage")
    cap = _d(DEFAULT_MAX_LEVERAGE if max_leverage is None else max_leverage,
             "max_leverage")
    if lev <= 0:
        raise SizingError("leverage must be positive")
    if lev > cap:
        raise SizingError(f"leverage {lev} exceeds the {cap}x isolated limit")
    return lev


def _d(value, field):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise SizingError(f"{field}: invalid numeric value") from None
    if not parsed.is_finite():
        raise SizingError(f"{field}: must be finite")
    return parsed


def notional(qty, price, contract_size=DEFAULT_CONTRACT_SIZE):
    """Position value: quantity x contract size x price."""
    q = _d(qty, "qty")
    p = _d(price, "price")
    c = _d(contract_size, "contract_size")
    if q <= 0 or p <= 0 or c <= 0:
        raise SizingError("qty, price and contract_size must be positive")
    return q * c * p


def required_margin(qty, price, leverage, contract_size=DEFAULT_CONTRACT_SIZE):
    """Equity locked to open the position: notional / leverage."""
    lev = _d(leverage, "leverage")
    if lev <= 0:
        raise SizingError("leverage must be positive")
    return notional(qty, price, contract_size) / lev


def margin_utilisation(qty, price, leverage, equity,
                       contract_size=DEFAULT_CONTRACT_SIZE):
    """Share of equity locked as margin. Above 1.0 the order cannot be placed."""
    eq = _d(equity, "equity")
    if eq <= 0:
        raise SizingError("equity must be positive")
    return required_margin(qty, price, leverage, contract_size) / eq


def risk_based_qty(equity, risk_pct, entry, stop,
                   contract_size=DEFAULT_CONTRACT_SIZE):
    """Quantity whose loss at the stop equals `risk_pct` of equity.

    This is the only sizing formula that keeps risk independent of leverage.
    Returns None when the stop distance is zero, because no finite size makes a
    zero-distance stop safe.
    """
    eq = _d(equity, "equity")
    pct = _d(risk_pct, "risk_pct")
    e = _d(entry, "entry")
    s = _d(stop, "stop")
    c = _d(contract_size, "contract_size")
    if eq <= 0:
        raise SizingError("equity must be positive")
    if not (0 < pct < 1):
        raise SizingError("risk_pct must be within (0, 1)")
    if e <= 0 or s <= 0 or c <= 0:
        raise SizingError("entry, stop and contract_size must be positive")
    distance = abs(e - s)
    if distance == 0:
        return None
    return (eq * pct) / (distance * c)


def round_to_step(qty, step):
    """Floor a quantity to the exchange's step. Never rounds up.

    Rounding up would exceed the risk budget, so the floor is the fail-closed
    choice. Returns Decimal("0") when the floored size is below one step, which
    the caller must treat as "cannot trade this setup".
    """
    q = _d(qty, "qty")
    st = _d(step, "step")
    if st <= 0:
        raise SizingError("step must be positive")
    if q <= 0:
        return Decimal("0")
    return (q / st).to_integral_value(rounding="ROUND_FLOOR") * st


def stop_out_distance(equity, qty, contract_size=DEFAULT_CONTRACT_SIZE,
                      maintenance_margin=Decimal("0")):
    """Adverse price move that exhausts free equity.

    Free equity is `equity - required_margin - maintenance_margin`. A position
    of `qty` loses `qty * contract_size` per unit of adverse price move, so the
    distance is free equity divided by that exposure.

    This is the number that decides whether a stop can actually be reached
    before the broker closes the position. A stop placed beyond this distance
    is not a stop; it is a liquidation.
    """
    eq = _d(equity, "equity")
    q = _d(qty, "qty")
    c = _d(contract_size, "contract_size")
    mm = _d(maintenance_margin, "maintenance_margin")
    if eq <= 0:
        raise SizingError("equity must be positive")
    if q <= 0 or c <= 0:
        raise SizingError("qty and contract_size must be positive")
    if mm < 0:
        raise SizingError("maintenance_margin must be non-negative")
    free = eq - mm
    if free <= 0:
        return Decimal("0")
    return free / (q * c)


@dataclass(frozen=True)
class SizingVerdict:
    """Whether a sized position is placeable and survivable."""

    allowed: bool
    qty: Decimal
    notional: Decimal
    margin: Decimal
    utilisation: Decimal
    risk_amount: Decimal
    stop_out_distance: Decimal
    reason: str


def size_position(equity, entry, stop, leverage, *, risk_pct=DEFAULT_RISK_PCT,
                  step=None, contract_size=DEFAULT_CONTRACT_SIZE,
                  min_qty=None, min_notional=None,
                  max_utilisation=MAX_MARGIN_UTILISATION, qty=None):
    """Size a trade from risk, then check it is placeable and survivable.

    Order of checks matters: size from risk first, because that is the only
    quantity that respects the risk budget. Then floor to the exchange step,
    then reject if the floored size is unplaceable or locks too much margin.

    `qty` overrides the risk-derived size, for validating a size the owner
    proposed by hand. Note that a risk-derived size can never breach the
    stop-out check: with `qty = equity * risk_pct / d`, the stop-out distance
    is `d / risk_pct`, which exceeds `d` for any `risk_pct < 1`. The check
    exists for the override path.
    """
    eq = _d(equity, "equity")
    e = _d(entry, "entry")
    s = _d(stop, "stop")
    lev = _d(leverage, "leverage")
    pct = _d(risk_pct, "risk_pct")

    if qty is None:
        raw = risk_based_qty(eq, pct, e, s, contract_size)
        if raw is None:
            raise SizingError("entry and stop must differ")
        qty = round_to_step(raw, step) if step is not None else raw
    else:
        qty = _d(qty, "qty")
        if qty < 0:
            raise SizingError("qty must not be negative")

    distance = abs(e - s)
    risk_amount = qty * distance * _d(contract_size, "contract_size")
    value = notional(qty, e, contract_size) if qty > 0 else Decimal("0")
    margin = required_margin(qty, e, lev, contract_size) if qty > 0 else Decimal("0")
    util = (margin / eq) if eq > 0 else Decimal("0")
    stop_out = stop_out_distance(eq, qty, contract_size) if qty > 0 else Decimal("0")

    if qty <= 0:
        return SizingVerdict(False, qty, value, margin, util, risk_amount,
                             stop_out, "SIZE_BELOW_STEP: risk budget is smaller "
                                       "than one exchange step")
    if min_qty is not None and qty < _d(min_qty, "min_qty"):
        return SizingVerdict(False, qty, value, margin, util, risk_amount,
                             stop_out, f"SIZE_BELOW_MIN: {qty} < minOrderQty "
                                       f"{min_qty}")
    if min_notional is not None and value < _d(min_notional, "min_notional"):
        return SizingVerdict(False, qty, value, margin, util, risk_amount,
                             stop_out, f"NOTIONAL_BELOW_MIN: {value} < "
                                       f"minNotionalValue {min_notional}")
    if util > _d(max_utilisation, "max_utilisation"):
        return SizingVerdict(False, qty, value, margin, util, risk_amount,
                             stop_out, f"MARGIN_TOO_HIGH: {util * 100:.1f}% of "
                                       f"equity locked, cap is "
                                       f"{max_utilisation * 100:.0f}%")
    if stop_out < distance:
        return SizingVerdict(False, qty, value, margin, util, risk_amount,
                             stop_out, f"STOP_BEYOND_STOP_OUT: stop is "
                                       f"{distance:.2f} away but free equity "
                                       f"only covers {stop_out:.2f}")
    return SizingVerdict(True, qty, value, margin, util, risk_amount, stop_out,
                         f"qty {qty}, risk {risk_amount:.2f}, margin "
                         f"{util * 100:.1f}% of equity")
