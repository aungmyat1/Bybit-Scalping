"""The plumbing card: a manual ticket that exists to exercise the order path.

Source: the Stage 1 readiness task, T3. Stage 1 is strategy-agnostic, so it
needs a way to place a real order through the real gates without pretending a
strategy produced it. That is this card.

What makes it different from a strategy card, and what does not:

- **It bypasses exactly one gate: the cost-viability check.** A strategy card
  is refused when the stop is too tight for the round-trip cost to stay under
  `max_cost_r`. The plumbing card exists to test the plumbing, not to be
  profitable, so a deliberately tight stop is a legitimate thing to test. The
  bypass is recorded in the journal row, so a reader can tell a plumbing trade
  from a strategy trade without trusting a naming convention.
- **It bypasses nothing else.** The demo lock, the account pin, the symbol
  allowlist, the size caps, the position cap, the daily-loss cap, the leverage
  cap, the kill switch and the literal CONFIRM all still apply. A plumbing card
  that could skip those would be a hole in the wall it is meant to test.
- **It is excluded from edge statistics.** `is_plumbing` is recorded, and the
  report filters on it. A plumbing trade has no hypothesis behind it, so
  including it in an expectancy calculation would be measuring the operator's
  choice of test price.

The card is Demo-only. `orderpath.assert_demo_environment` enforces that, and
this module refuses to build a card at all when the resolved environment is not
demo, so the refusal happens before the owner is asked to confirm anything.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from .account import AccountError, AccountLimits, check_order_size
from .limits import Limits
from .ticket import Ticket, TicketError, size_ticket
from .workflow import OrderPlan


class PlumbingError(ValueError):
    """A plumbing card that must not be built."""


# The reason code recorded on every plumbing decision and journal row. A
# distinct code rather than a flag on a strategy code, because the report
# groups by reason code and a plumbing trade must never land in a strategy
# bucket.
PLUMBING_REASON = "PLUMBING"

# The bypass is gone. It was unreachable at any price the account can trade:
# the 0.01 BTC quantity cap needs a stop of at least 0.806% of price at 61,100
# (0.5% of 984.39 USDT over 0.01 BTC), while the cost gate only refuses stops
# below 0.533%. So every stop tight enough to fail the cost gate is also too
# tight to size, and the size cap refuses it first. A bypass that can never be
# reached is dead code that reads as a hole in the wall.
#
# Kept as an empty tuple so the journal row still records which gates were
# skipped, and so a future bypass has an obvious place to be declared.
BYPASSED_GATE = ""


def _d(value, field_name):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise PlumbingError(f"{field_name}: invalid numeric value") from None
    if not parsed.is_finite():
        raise PlumbingError(f"{field_name}: must be finite")
    return parsed


@dataclass(frozen=True)
class PlumbingCard:
    """A manual ticket with no strategy behind it."""

    symbol: str
    side: str
    entry: Decimal
    stop: Decimal
    target: Decimal
    equity: Decimal
    risk_frac: Decimal
    qty: Decimal
    notional: Decimal
    stop_frac: Decimal
    cost_r: Decimal
    bypassed: tuple
    created_utc: datetime

    def describe(self):
        return [
            f"card=plumbing symbol={self.symbol} side={self.side}",
            f"entry={self.entry} stop={self.stop} target={self.target}",
            f"qty={self.qty} notional={self.notional:.2f} USDT",
            f"stop={self.stop_frac * 100:.3f}% of price, cost={self.cost_r:.3f}R",
            f"bypassed={','.join(self.bypassed) or 'none'}",
        ]


def build_plumbing_card(*, environment, limits, symbol, side, entry, stop,
                        target, equity, risk_frac, qty_step=None,
                        created_utc=None):
    """Size and validate a plumbing card, or raise.

    The quantity is derived from the stop distance by `ticket.size_ticket`,
    which is the same function a strategy card uses. A plumbing card that sized
    itself differently would not be testing the real path.
    """
    if not isinstance(limits, Limits):
        raise PlumbingError("limits must be a limits.Limits")

    # Demo-only, checked before anything is built. A card that cannot be placed
    # should not be shown to the owner at all.
    name = str(getattr(environment, "name", environment)).strip().lower()
    if name != "demo":
        raise PlumbingError(
            f"the plumbing card is demo-only; the resolved environment is "
            f"{name!r}")

    normalised_side = str(side).strip().capitalize()
    if normalised_side not in ("Buy", "Sell"):
        raise PlumbingError("side must be Buy or Sell")

    normalised_symbol = str(symbol).strip().upper()
    account_limits = AccountLimits.from_limits(limits)
    if normalised_symbol not in account_limits.allowed_symbols:
        raise PlumbingError(
            f"{normalised_symbol} is not in ALLOWED_SYMBOLS "
            f"({', '.join(account_limits.allowed_symbols)})")

    e = _d(entry, "entry")
    s = _d(stop, "stop")
    t = _d(target, "target")
    eq = _d(equity, "equity")
    risk = _d(risk_frac, "risk_frac")
    if e <= 0 or s <= 0 or t <= 0:
        raise PlumbingError("entry, stop and target must be positive")
    if eq <= 0 or risk <= 0:
        raise PlumbingError("equity and risk_frac must be positive")

    # The stop must be on the correct side of the entry, and the target on the
    # correct side of the entry. A card with the stop above a Buy entry is not
    # a tight stop, it is a typo, and the exchange would reject it anyway.
    if normalised_side == "Buy":
        if not (s < e < t):
            raise PlumbingError(
                f"a Buy needs stop < entry < target; got {s} / {e} / {t}")
    else:
        if not (t < e < s):
            raise PlumbingError(
                f"a Sell needs target < entry < stop; got {t} / {e} / {s}")

    ticket = Ticket(symbol=normalised_symbol, category="linear",
                    side=normalised_side, entry=e, stop=s, target=t,
                    spec_sha256="plumbing")
    try:
        qty = size_ticket(ticket, equity=eq, risk_frac=risk,
                          limits=account_limits, qty_step=qty_step)
    except TicketError as exc:
        raise PlumbingError(str(exc)) from None

    verdict = check_order_size(account_limits, price=e, qty=qty)
    if not verdict.allowed:
        raise PlumbingError(verdict.reason)

    stop_frac = abs(e - s) / e
    # The cost in R, computed the same way the strategy path computes it. It is
    # reported, not bypassed: the cost gate applies to a plumbing card exactly
    # as it applies to a strategy card.
    from .costs import round_trip_cost
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    cost_r = rt / stop_frac
    if cost_r > limits.max_cost_r:
        raise PlumbingError(
            f"COST_TOO_HIGH: {cost_r:.3f}R at a {stop_frac * 100:.3f}% stop "
            f"exceeds the {limits.max_cost_r}R cap; the plumbing card does not "
            f"bypass the cost gate")

    return PlumbingCard(
        symbol=normalised_symbol, side=normalised_side, entry=e, stop=s,
        target=t, equity=eq, risk_frac=risk, qty=qty, notional=e * qty,
        stop_frac=stop_frac, cost_r=cost_r,
        bypassed=(),
        created_utc=created_utc or datetime.now(timezone.utc))


def to_plan(card, *, leverage=1, created_utc=None):
    """Turn a plumbing card into the `OrderPlan` the owner reviews.

    Uses `ticket.build_plan`, the same function a strategy card uses, so the
    fingerprint and the `orderLinkId` derivation are identical. The only
    difference is the spec hash, which is the literal `plumbing`.
    """
    if not isinstance(card, PlumbingCard):
        raise PlumbingError("card must be a PlumbingCard")
    ticket = Ticket(symbol=card.symbol, category="linear", side=card.side,
                    entry=card.entry, stop=card.stop, target=card.target,
                    spec_sha256="plumbing")
    # The card was already sized and checked against the real caps in
    # `build_plumbing_card`, so the plan is built from the card's own quantity
    # rather than re-derived. Re-deriving would need a Limits object here and
    # would silently re-run a check that has already passed.
    return OrderPlan(
        symbol=card.symbol, category="linear", side=card.side,
        qty=str(card.qty), price=str(card.entry), stop=str(card.stop),
        target=str(card.target), equity=str(card.equity),
        leverage=int(leverage),
        created_utc=created_utc or card.created_utc,
        # The reason code travels with the plan so the journal row carries it.
        # Without this the row says "order accepted" and the trade cannot be
        # told apart from a strategy trade by reading the journal.
        reason=PLUMBING_REASON,
        notes=(f"card=plumbing bypassed={','.join(card.bypassed) or 'none'} "
               f"cost={card.cost_r:.3f}R stop={card.stop_frac * 100:.3f}%"))


def journal_row(card, *, order_link_id, session_id="plumbing"):
    """The journal row for a plumbing trade, with the bypass recorded.

    `reason` carries the plumbing code and `notes` names the bypassed gate, so
    a reader of the journal alone can tell this trade apart from a strategy
    trade and can see which check was skipped.
    """
    return {
        "symbol": card.symbol,
        "category": "linear",
        "side": card.side,
        "qty": str(card.qty),
        "entry": str(card.entry),
        "stop": str(card.stop),
        "target": str(card.target),
        "risk_usd": float(card.equity * card.risk_frac),
        "reason": PLUMBING_REASON,
        "notes": (f"card=plumbing bypassed={','.join(card.bypassed) or 'none'} "
                  f"cost={card.cost_r:.3f}R stop={card.stop_frac * 100:.3f}% "
                  f"session={session_id}"),
        "order_link_id": order_link_id,
    }
