"""State reconciliation and the manual flatten path.

Source: the "ready to trade" sign-off criteria — "open orders, positions, and
local journal state can be reconciled against exchange state, with a fast
manual flatten/cancel fallback".

The failure this prevents is the one that costs money quietly: the local
journal believes a position is open, the exchange says it is closed (or the
reverse), and every subsequent risk decision is computed from a fiction. A
reconciliation that only *reports* drift is not enough, so this module
classifies drift into the three cases that need different responses:

- **orphan** — the exchange has a position the journal does not. The journal
  lost a fill. This is the dangerous one: the position is unmanaged.
- **phantom** — the journal has a position the exchange does not. The journal
  missed a close. Risk is overstated, which is safe but wrong.
- **mismatch** — both have it, but the size or side disagrees. One of them is
  wrong and neither can be trusted.

The flatten path is deliberately *not* automatic. It produces a plan the owner
executes, because an automatic flatten that misfires is worse than a stale
position. The plan is ordered: cancel resting orders first, then close the
position, because a resting stop can re-open exposure after the close.

Pure functions. The exchange state is passed in; this module never calls it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation


class ReconcileError(ValueError):
    pass


def _d(value, field_name):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ReconcileError(f"{field_name}: invalid numeric value") from None
    if not parsed.is_finite():
        raise ReconcileError(f"{field_name}: must be finite")
    return parsed


@dataclass(frozen=True)
class Position:
    """One position, as either the journal or the exchange sees it."""

    symbol: str
    side: str
    qty: Decimal
    # The order this position came from, when it is known. A journal trade
    # whose order is still resting on the exchange is not a phantom, and the
    # only way to tell is to carry the id.
    order_link_id: str | None = None

    def __post_init__(self):
        if not self.symbol:
            raise ReconcileError("symbol is required")
        if self.side not in ("Buy", "Sell"):
            raise ReconcileError("side must be Buy or Sell")
        qty = _d(self.qty, "qty")
        if qty < 0:
            raise ReconcileError("qty must be non-negative")
        object.__setattr__(self, "qty", qty)

    @property
    def is_flat(self):
        return self.qty == 0


@dataclass(frozen=True)
class Drift:
    """One disagreement between the journal and the exchange."""

    kind: str          # orphan | phantom | mismatch
    symbol: str
    journal: Position | None
    exchange: Position | None
    detail: str

    @property
    def is_dangerous(self):
        """An orphan is unmanaged exposure; the other two are bookkeeping."""
        return self.kind == "orphan"


@dataclass
class ReconcileResult:
    drift: list = field(default_factory=list)
    matched: list = field(default_factory=list)

    @property
    def clean(self):
        return not self.drift

    @property
    def dangerous(self):
        return [d for d in self.drift if d.is_dangerous]


def _index(positions):
    out = {}
    for position in positions:
        if not isinstance(position, Position):
            raise ReconcileError("positions must be Position instances")
        if position.is_flat:
            continue
        if position.symbol in out:
            raise ReconcileError(
                f"duplicate position for {position.symbol}; "
                "one position per symbol is required")
        out[position.symbol] = position
    return out


def reconcile(journal_positions, exchange_positions):
    """Compare the journal against the exchange and classify every difference.

    A flat position on either side is treated as absent, because a zero-qty row
    is a closed position and comparing it to nothing would report drift on
    every closed trade.
    """
    journal = _index(journal_positions)
    exchange = _index(exchange_positions)
    result = ReconcileResult()

    for symbol in sorted(set(journal) | set(exchange)):
        local = journal.get(symbol)
        remote = exchange.get(symbol)
        if local is None:
            result.drift.append(Drift(
                "orphan", symbol, None, remote,
                f"exchange holds {remote.side} {remote.qty} that the journal "
                f"does not know about; the position is unmanaged"))
        elif remote is None:
            result.drift.append(Drift(
                "phantom", symbol, local, None,
                f"journal holds {local.side} {local.qty} that the exchange "
                f"does not; risk is overstated"))
        elif local.side != remote.side or local.qty != remote.qty:
            result.drift.append(Drift(
                "mismatch", symbol, local, remote,
                f"journal {local.side} {local.qty} vs exchange "
                f"{remote.side} {remote.qty}"))
        else:
            result.matched.append(symbol)
    return result


@dataclass(frozen=True)
class FlattenStep:
    """One action in a flatten plan. The owner executes it; nothing here does."""

    order: int
    action: str        # cancel | close
    symbol: str
    detail: str


def flatten_plan(drift, *, cancel_first=True):
    """Turn drift into an ordered list of steps the owner can execute.

    Cancelling before closing is not cosmetic: a resting stop or take-profit
    left behind can re-open exposure after the position is closed, which is how
    a flatten turns into a new position in the opposite direction.
    """
    drift = list(drift)
    for item in drift:
        if not isinstance(item, Drift):
            raise ReconcileError("drift must contain Drift instances")

    cancels, closes = [], []
    for item in drift:
        if item.kind == "phantom":
            # Nothing to cancel or close on the exchange; the journal is wrong.
            continue
        cancels.append(FlattenStep(
            0, "cancel", item.symbol,
            f"cancel every resting order on {item.symbol}"))
        if item.exchange is not None and not item.exchange.is_flat:
            closes.append(FlattenStep(
                0, "close", item.symbol,
                f"reduce-only market close of {item.exchange.side} "
                f"{item.exchange.qty} on {item.symbol}"))

    steps = (cancels + closes) if cancel_first else (closes + cancels)
    return [FlattenStep(index + 1, s.action, s.symbol, s.detail)
            for index, s in enumerate(steps)]


def summarise(result):
    """A one-line verdict for the operator, plus the counts behind it."""
    if not isinstance(result, ReconcileResult):
        raise ReconcileError("result must be a ReconcileResult")
    if result.clean:
        return f"clean: {len(result.matched)} position(s) match"
    kinds = {}
    for item in result.drift:
        kinds[item.kind] = kinds.get(item.kind, 0) + 1
    parts = ", ".join(f"{count} {kind}" for kind, count in sorted(kinds.items()))
    danger = " DANGEROUS" if result.dangerous else ""
    return f"drift: {parts}{danger}"
