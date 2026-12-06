"""The submission path: the only place an order can reach the exchange.

Source: the last unexercised link. `workflow.Workflow.execute` can submit, but
nothing built the three final risk checks it requires, so the path had never
run. This module builds them and wires the whole chain:

    ticket -> plan -> review -> CONFIRM -> final checks -> workflow.execute

The three final checks are the ones `execute` demands by name: kill switch,
daily loss, and open positions. They are re-evaluated at submission time, not
reused from the session, because the state that mattered when the ticket was
offered may not be the state that matters when the owner confirms. A kill
switch that was checked five minutes ago is not a kill switch.

Every check returns `True` or raises. `execute` treats anything that is not
literally `True` as a refusal, so a check that returns `None` on success would
silently block every order - and a check that returns `None` on failure would
silently allow one. Returning `True` explicitly is the only unambiguous answer.

`DRY_RUN` is enforced twice: once in `ticket.confirm` and once here, before the
workflow is constructed. Two independent gates, because this is the one place
where a single mistake spends money.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .account import AccountError, AccountLimits, check_open_positions
from .guard import GuardError, TradeOutcome, evaluate as guard_evaluate
from .ticket import TicketError, check_ticket_fresh, confirm as confirm_ticket
from .workflow import OrderPlan, Workflow, WorkflowError


class SubmitError(RuntimeError):
    """A submission that must not proceed."""


def _d(value, field_name):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise SubmitError(f"{field_name}: invalid numeric value") from None
    if not parsed.is_finite():
        raise SubmitError(f"{field_name}: must be finite")
    return parsed


def kill_switch_path(env=None):
    """Where the kill-switch file lives.

    A file rather than a flag because the owner must be able to halt trading
    from outside the process. A flag inside a running session cannot be set by
    someone watching the screen.
    """
    env = os.environ if env is None else env
    raw = str(env.get("BYBIT_KILL_SWITCH_PATH", "HALT")).strip() or "HALT"
    return Path(raw)


def make_kill_switch_check(path=None):
    """Refuse while the kill-switch file exists.

    The check is on existence, not content: an empty file is a halt. Requiring
    content would mean a truncated write silently re-enables trading.
    """
    target = Path(path) if path is not None else kill_switch_path()

    def _check(plan):
        if target.exists():
            raise SubmitError(
                f"kill switch is engaged ({target}); remove the file to trade")
        return True

    return _check


def make_daily_loss_check(trades, *, equity, risk_frac, limits):
    """Refuse once the day's realised loss has reached the declared cap."""
    if not isinstance(limits, AccountLimits):
        raise SubmitError("limits must be an AccountLimits")
    eq = _d(equity, "equity")
    risk = _d(risk_frac, "risk_frac")
    if eq <= 0 or risk <= 0:
        raise SubmitError("equity and risk_frac must be positive")
    cap_r = (limits.max_daily_loss_usdt / eq) / risk

    def _check(plan):
        state = guard_evaluate(trades, max_daily_loss_r=cap_r)
        if state.halted:
            reason = getattr(state.halt_reason, "value", state.halt_reason)
            raise SubmitError(
                f"daily loss cap reached ({reason}): {state.halt_detail}")
        return True

    return _check


def make_open_position_check(limits, *, open_count):
    """Refuse when the account already holds the maximum number of positions.

    `open_count` is a callable so the count is read at submission time. A count
    captured when the ticket was offered is exactly the stale value this check
    exists to catch.
    """
    if not isinstance(limits, AccountLimits):
        raise SubmitError("limits must be an AccountLimits")
    count_of = open_count if callable(open_count) else (lambda: open_count)

    def _check(plan):
        try:
            current = int(count_of())
        except Exception as exc:
            raise SubmitError(f"cannot read the open-position count: {exc}") from None
        verdict = check_open_positions(limits, open_count=current)
        if not verdict.allowed:
            raise SubmitError(verdict.reason)
        return True

    return _check


def make_validator(client, *, equity):
    """Validate the instrument rules before submission.

    Delegates to `validate.validate_order`, which checks tick size, quantity
    step and minimum notional against the exchange's own instrument info. A
    plan that violates a filter is rejected by the exchange anyway; catching it
    here turns a rejected order into a clear message.
    """
    from .validate import ValidationError, validate_order

    def _validate(plan):
        try:
            validate_order(
                client, plan.category, plan.symbol, plan.side, plan.qty,
                plan.price, equity, post_only=True, stop=plan.stop,
                target=plan.target, tpsl_mode="Full")
        except ValidationError as exc:
            raise SubmitError(f"instrument validation failed: {exc}") from None
        return True

    return _validate


class DuplicateSubmissionError(SubmitError):
    """The plan's orderLinkId is already recorded: it was submitted before."""


class MissingJournalError(SubmitError):
    """The order path has no journal, so it cannot deduplicate and cannot record."""


def require_journal(journal, plan):
    """Refuse a journal-less order path before anything else can run.

    This is the precondition, not a gate: without a journal the order path can
    neither deduplicate before the POST nor record after it. It is checked at
    the top of `submit()` so the DRY_RUN return, the staged checks and every
    client call are all unreachable when the journal is absent, and again in
    `check_not_already_submitted` so a direct call to the duplicate guard fails
    closed too.

    The workflow's own journal-less refusal is not a substitute: it fires only
    after the exchange has accepted, which is too late.
    """
    if journal is None:
        raise MissingJournalError(
            "submit requires a journal; without one the duplicate-submission "
            f"guard cannot look up orderLinkId {plan.order_link_id} and an "
            "unrecorded order becomes an orphan")
    return True


def check_not_already_submitted(plan, journal):
    """Refuse a plan whose orderLinkId the journal already holds.

    Runs before any exchange call. With no journal there is nothing to look
    up, so the duplicate guard would fail open; that is a refusal, not a
    skip.
    """
    require_journal(journal, plan)
    if journal.get_by_order_link_id(plan.order_link_id) is not None:
        raise DuplicateSubmissionError(
            f"duplicate submission refused: orderLinkId {plan.order_link_id} "
            "is already in the journal")
    return True


@dataclass(frozen=True)
class SubmissionResult:
    """What happened, in terms the operator can act on."""

    submitted: bool
    dry_run: bool
    order_link_id: str
    detail: str


def submit(*, plan, review_result, confirmation, client, journal,
           session_check, bias_check, setup_check, risk_check,
           final_risk_checks, validator, dry_run=True, max_leverage=None,
           environment=None, limits=None, actual_uid=None, open_count=None,
           equity=None, trades=(), ticket_max_age_seconds=None, now=None):
    """Run the whole chain and submit only if every gate passes.

    The order of operations is the safety property:

    1. The journal precondition: a journal-less order path refuses first, so
       neither the DRY_RUN return nor any client call is reachable.
    2. `ticket.confirm` re-checks the literal string and the plan fingerprint.
    3. `DRY_RUN` short-circuits before the workflow is even constructed.
    4. `workflow.prepare` runs the four staged checks.
    5. `workflow.execute` re-runs the three final checks and submits.

    A failure at any step raises; nothing is caught and downgraded.

    `max_leverage` is the configured cap from `limits.Limits`. When it is None
    the module default applies, which is what the unit tests exercise; the
    operational path always passes it.

    `ticket_max_age_seconds` (D17, no default) and `now` (an injectable
    timezone-aware clock reading; None means the system UTC clock) drive the
    expiry gate. A real submission without a configured maximum age refuses.
    """
    if not isinstance(plan, OrderPlan):
        raise SubmitError("plan must be an OrderPlan")

    # Precondition (T-T1c): no journal means no deduplication and no record.
    # It runs before Gate 0 and before the DRY_RUN return, so no argument
    # combination reaches a client call without a journal. Checking it here as
    # well as in the duplicate guard is deliberate: the two refusal paths are
    # independent, so removing one does not open the other.
    require_journal(journal, plan)

    # Gate 0: the shared order-path checks. Every path that can reach the
    # exchange runs these, and they run before the CONFIRM gate so a refusal
    # never depends on the owner having typed the right word first.
    #
    # They are required, not optional. An optional safety check is a check that
    # gets omitted, which is exactly how the confirm path came to enforce none
    # of the account pin, symbol allowlist, leverage cap or daily-loss cap.
    if environment is None or limits is None:
        raise SubmitError(
            "submit requires the resolved environment and the full Limits; "
            "an order path without them cannot enforce the demo lock, the "
            "account pin, the symbol allowlist or the daily-loss cap")
    from .orderpath import OrderPathError, order_path_checks

    try:
        path_verdict = order_path_checks(
            environment=environment, limits=limits, actual_uid=actual_uid,
            symbol=plan.symbol, price=Decimal(plan.price),
            qty=Decimal(plan.qty), leverage=plan.leverage,
            open_count=open_count() if callable(open_count) else open_count,
            equity=equity, trades=trades, stop=Decimal(plan.stop))
    except OrderPathError as exc:
        raise SubmitError(f"order-path check refused: {exc}") from None
    if not path_verdict.allowed:
        raise SubmitError(f"order-path check refused: {path_verdict.detail}")

    # Gate 1: the literal string and the reviewed fingerprint.
    plan, cleared = confirm_ticket(plan, review_result, confirmation,
                                   dry_run=dry_run)
    if not cleared:
        return SubmissionResult(
            submitted=False, dry_run=True, order_link_id=plan.order_link_id,
            detail="DRY_RUN: confirmed but not submitted")

    # Gate 2: a second, independent DRY_RUN check before the workflow exists.
    if dry_run:
        return SubmissionResult(
            submitted=False, dry_run=True, order_link_id=plan.order_link_id,
            detail="DRY_RUN: confirmed but not submitted")

    # Gate 3 (T-T1a, G4): duplicate submission. A plan whose orderLinkId is
    # already in the journal was submitted before; refuse it before any
    # exchange call (margin read, position-mode read or POST). The journal's
    # UNIQUE index stays as the second line of defence, but it only fires
    # after the exchange has accepted, which is too late. The crash window
    # (G6: accepted, not yet journalled) is not covered by this lookup; the
    # exchange's own orderLinkId uniqueness and reconcile cover that.
    check_not_already_submitted(plan, journal)

    # Gate 4 (T-T1b, G1, D17): ticket expiry. A plan older than the configured
    # maximum age, or past the next H4 open after it was created, is refused
    # before any exchange call. No maximum age configured means refuse.
    try:
        check_ticket_fresh(
            plan, now=now or datetime.now(timezone.utc),
            max_age_seconds=ticket_max_age_seconds)
    except TicketError as exc:
        raise SubmitError(str(exc)) from None

    workflow = Workflow(
        client=client, journal=journal, session_check=session_check,
        bias_check=bias_check, setup_check=setup_check, risk_check=risk_check,
        validator=validator, final_risk_checks=final_risk_checks)

    try:
        # The configured leverage cap, not the module default. A limit declared
        # in limits.py and never passed to the check that enforces it is a limit
        # that does not exist.
        workflow.prepare(plan, max_leverage=max_leverage)
        workflow.execute(plan, confirmation)
    except WorkflowError as exc:
        raise SubmitError(f"submission refused: {exc}") from None

    return SubmissionResult(
        submitted=True, dry_run=False, order_link_id=plan.order_link_id,
        detail="order accepted by the exchange")
