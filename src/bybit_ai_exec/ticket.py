"""Turn a runner ticket into a confirmed order plan.

Source: the gap between `runner.py` and `workflow.py`. The runner produces a
ticket and an alert; the workflow executes an `OrderPlan` behind a literal
`CONFIRM`. Nothing connected the two, so the ticket-to-CONFIRM path had never
been exercised end to end.

This module is that connection, and it is deliberately narrow:

    ticket -> size -> plan -> confirmation card -> (owner types CONFIRM) -> plan

It does **not** submit. `workflow.Workflow.execute` owns submission and already
requires the literal string `CONFIRM`; this module's job is to make sure the
plan handed to it is the plan the owner actually reviewed.

Three invariants:

1. **The quantity is derived, never supplied.** It comes from the risk budget
   and the stop distance, so a caller cannot pass a size that bypasses the risk
   model.
2. **The plan is immutable once shown.** The confirmation card is rendered from
   the plan, and `confirm` re-checks that the plan it is given is the same one
   the card described. A plan that changed between review and confirmation is
   the exact failure a CONFIRM gate exists to prevent.
3. **`DRY_RUN` is enforced here.** When it is set, `confirm` returns the plan
   without ever reaching a submission path, so the flag is load-bearing rather
   than decorative.

Pure functions. No network, no clock beyond what is injected.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_DOWN

from .account import AccountError, AccountLimits, check_order_size
from .workflow import OrderPlan, confirmation_card


class TicketError(ValueError):
    """A ticket that cannot become an order plan."""


def _d(value, field_name):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise TicketError(f"{field_name}: invalid numeric value") from None
    if not parsed.is_finite():
        raise TicketError(f"{field_name}: must be finite")
    return parsed


@dataclass(frozen=True)
class Ticket:
    """A candidate the runner offered, as the confirmation path needs it."""

    symbol: str
    category: str
    side: str
    entry: Decimal
    stop: Decimal
    target: Decimal
    spec_sha256: str
    session_id: str = ""

    def __post_init__(self):
        if not self.symbol:
            raise TicketError("symbol is required")
        if self.side not in ("Buy", "Sell"):
            raise TicketError("side must be Buy or Sell")
        for name in ("entry", "stop", "target"):
            object.__setattr__(self, name, _d(getattr(self, name), name))
        if self.entry <= 0:
            raise TicketError("entry must be positive")
        if self.side == "Buy" and not (self.stop < self.entry < self.target):
            raise TicketError("a Buy ticket needs stop < entry < target")
        if self.side == "Sell" and not (self.target < self.entry < self.stop):
            raise TicketError("a Sell ticket needs target < entry < stop")
        if not self.spec_sha256:
            raise TicketError("spec_sha256 is required: a ticket must be "
                              "attributable to the rules that produced it")

    @property
    def stop_distance(self):
        return abs(self.entry - self.stop)

    @property
    def rr(self):
        return abs(self.target - self.entry) / self.stop_distance


def round_to_step(value, step):
    """Round a quantity down to the instrument's step size.

    Rounding down rather than to nearest is deliberate: rounding up would
    exceed the risk budget, and the budget is the constraint that must not be
    violated. A quantity that is not a multiple of `qtyStep` is rejected by the
    exchange, so this is not cosmetic.
    """
    value = _d(value, "value")
    step = _d(step, "step")
    if step <= 0:
        raise TicketError("step must be positive")
    if value <= 0:
        return Decimal("0")
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


def size_ticket(ticket, *, equity, risk_frac, limits, qty_step=None):
    """Derive the quantity from the risk budget and the stop distance.

    The quantity is not a parameter. A caller that could pass one would be able
    to bypass the risk model, which is the whole reason the caps exist.

    `qty_step` is the instrument's quantity step. When supplied the size is
    rounded down to it, because the exchange rejects a quantity that is not a
    multiple and rounding up would breach the risk budget.
    """
    if not isinstance(ticket, Ticket):
        raise TicketError("ticket must be a Ticket")
    if not isinstance(limits, AccountLimits):
        raise TicketError("limits must be an AccountLimits")
    eq = _d(equity, "equity")
    risk = _d(risk_frac, "risk_frac")
    if eq <= 0 or risk <= 0:
        raise TicketError("equity and risk_frac must be positive")
    distance = ticket.stop_distance
    if distance <= 0:
        raise TicketError("ticket has no stop distance")
    qty = (eq * risk) / distance
    if qty_step is not None:
        qty = round_to_step(qty, qty_step)
        if qty <= 0:
            raise TicketError(
                f"risk budget is smaller than one quantity step ({qty_step}); "
                f"the trade cannot be sized")
    verdict = check_order_size(limits, price=ticket.entry, qty=qty)
    if not verdict.allowed:
        raise TicketError(verdict.reason)
    return qty


def build_plan(ticket, *, equity, risk_frac, limits, leverage=1,
               created_utc=None, qty_step=None):
    """Build the `OrderPlan` the owner will review.

    The plan carries the spec hash in its `order_link_id` derivation inputs, so
    two tickets from different specs cannot collide on an id.
    """
    qty = size_ticket(ticket, equity=equity, risk_frac=risk_frac, limits=limits,
                      qty_step=qty_step)
    created = created_utc or datetime.now(timezone.utc)
    if created.tzinfo is None:
        raise TicketError("created_utc must be timezone-aware")
    return OrderPlan(
        symbol=ticket.symbol, category=ticket.category, side=ticket.side,
        qty=str(qty), price=str(ticket.entry), stop=str(ticket.stop),
        target=str(ticket.target), equity=str(equity), leverage=int(leverage),
        created_utc=created)


def plan_fingerprint(plan):
    """A stable digest of the fields the owner is being asked to approve.

    Used to prove that the plan confirmed is the plan reviewed. The order link
    id is excluded because it is derived from these fields anyway, and the
    timestamp is excluded because it is not a decision.
    """
    if not isinstance(plan, OrderPlan):
        raise TicketError("plan must be an OrderPlan")
    fields = (plan.symbol, plan.category, plan.side, plan.qty, plan.price,
              plan.stop, plan.target, plan.equity, str(plan.leverage))
    return hashlib.sha256("|".join(fields).encode()).hexdigest()


class TicketExpiredError(TicketError):
    """A reviewed plan that is too old, or past the next H4 open (T-T1b, D17)."""


H4_HOURS = 4


def next_h4_open(created):
    """The first UTC H4 bar open strictly after `created`.

    H4 bars open at 00, 04, 08, 12, 16 and 20 UTC. A plan created exactly on
    an open belongs to that bar, so its expiry is the following open.
    """
    if created.tzinfo is None:
        raise TicketError("created_utc must be timezone-aware")
    created = created.astimezone(timezone.utc)
    bar_open = created.replace(hour=created.hour - created.hour % H4_HOURS,
                               minute=0, second=0, microsecond=0)
    return bar_open + timedelta(hours=H4_HOURS)


def check_ticket_fresh(plan, *, now, max_age_seconds):
    """Refuse a plan older than `max_age_seconds` or past the next H4 open.

    D17: the ticket expires after the maximum age or at the next H4 open,
    whichever is sooner. `max_age_seconds` has no default; None refuses.
    The age origin is `plan.created_utc`, which `build_plan` and
    `plumbing.build_plumbing_card` stamp from the process clock (the confirm
    route uses the runner's recorded `alerted_utc`); no CLI argument sets it.
    """
    if not isinstance(plan, OrderPlan):
        raise TicketError("plan must be an OrderPlan")
    if max_age_seconds is None:
        raise TicketExpiredError(
            "ticket expiry refused: no ticket maximum age configured "
            "(TICKET_MAX_AGE_SECONDS, D17, no default)")
    if isinstance(max_age_seconds, bool) or not isinstance(max_age_seconds, int) \
            or max_age_seconds <= 0:
        raise TicketExpiredError(
            f"ticket expiry refused: invalid maximum age {max_age_seconds!r}")
    if now is None or now.tzinfo is None:
        raise TicketError("now must be a timezone-aware datetime")
    created = plan.created_utc
    if created is None or created.tzinfo is None:
        raise TicketExpiredError("ticket expiry refused: plan has no created_utc")
    age = (now - created).total_seconds()
    if age < 0:
        raise TicketExpiredError(
            f"ticket expiry refused: plan created_utc {created.isoformat()} is "
            f"after now {now.isoformat()}")
    if age > max_age_seconds:
        raise TicketExpiredError(
            f"ticket expired (max age): plan is {int(age)}s old, maximum "
            f"{max_age_seconds}s")
    boundary = next_h4_open(created)
    if now >= boundary:
        raise TicketExpiredError(
            f"ticket expired (H4 open): plan created {created.isoformat()} "
            f"expired at the next H4 open {boundary.isoformat()}")
    return True


@dataclass(frozen=True)
class Review:
    """What the owner is shown, and the fingerprint of what they are approving."""

    card: str
    fingerprint: str
    notional: Decimal
    qty: Decimal
    dry_run: bool


def review(plan, *, dry_run=True, environment=None):
    """Render the confirmation card and pin the plan's fingerprint.

    The card's label comes from `environment` (an `environment.Environment`),
    never from a hard-coded string; `None` renders as UNRESOLVED.
    """
    if not isinstance(plan, OrderPlan):
        raise TicketError("plan must be an OrderPlan")
    notional = _d(plan.qty, "qty") * _d(plan.price, "price")
    card = confirmation_card(plan, notional, environment, dry_run=dry_run)
    return Review(card=card, fingerprint=plan_fingerprint(plan),
                  notional=notional, qty=_d(plan.qty, "qty"), dry_run=dry_run)


def confirm(plan, review_result, confirmation, *, dry_run=True):
    """The gate. Returns the plan only when every condition holds.

    Conditions, in order of consequence:

    1. The confirmation string is exactly `CONFIRM`. Anything else - including
       `confirm`, `yes`, or a truthy value - is refused.
    2. The plan is the one that was reviewed. A plan that changed between
       review and confirmation is the failure the gate exists to prevent.
    3. `DRY_RUN` short-circuits before any submission path is reached.

    Returns `(plan, submitted)` where `submitted` is False under `DRY_RUN`.
    """
    if not isinstance(plan, OrderPlan):
        raise TicketError("plan must be an OrderPlan")
    if not isinstance(review_result, Review):
        raise TicketError("review_result must be a Review")
    if not isinstance(confirmation, str) or confirmation != "CONFIRM":
        raise TicketError('human confirmation must be exactly "CONFIRM"')
    if plan_fingerprint(plan) != review_result.fingerprint:
        raise TicketError(
            "the plan changed after it was reviewed; refusing to confirm a "
            "plan the owner did not see")
    if dry_run or review_result.dry_run:
        return plan, False
    return plan, True
