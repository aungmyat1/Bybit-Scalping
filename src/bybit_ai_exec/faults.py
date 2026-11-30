"""Fault categories: what counts against R1, and what does not.

Source: audit finding F10 — "R1 does not define what constitutes a fault". The
objective says a fault resets the ten-session streak, but without a closed
vocabulary any outcome could be argued either way after the fact.

The distinction this module draws is the one that matters:

- A **fault** is the system failing to do its job. It resets the streak.
- A **non-execution outcome** is the system doing its job and concluding "no
  trade". It does not reset the streak, because a session that correctly
  refuses every setup is a *successful* session.

Conflating the two would make R1 unachievable in a quiet market (every
`NO_SETUP` would look like a fault) or meaningless in a broken one (a transport
failure would look like a quiet market).

Pure functions only. No clock, no network, no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class FaultCategory(str, Enum):
    """A system failure. Any of these resets the R1 streak."""

    TRANSPORT_ERROR = "transport_error"
    JOURNAL_IO_ERROR = "journal_io_error"
    SPEC_MISMATCH = "spec_mismatch"
    UNHANDLED_EXCEPTION = "unhandled_exception"
    RISK_CHECK_ERROR = "risk_check_error"
    DATA_UNAVAILABLE = "data_unavailable"
    CLOCK_UNVERIFIED = "clock_unverified"


class OutcomeCategory(str, Enum):
    """A correct non-execution. None of these resets the R1 streak."""

    NO_SETUP = "no_setup"
    COST_BLOCKED = "cost_blocked"
    OUTSIDE_SESSION = "outside_session"
    TICKET_EXPIRED = "ticket_expired"
    TICKET_REJECTED = "ticket_rejected"
    OWNER_DECLINED = "owner_declined"
    SPREAD_BLOCKED = "spread_blocked"


# A fault is a fault regardless of how it is spelled; this set is the single
# source of truth for "does this reset the streak".
FAULTS = frozenset(FaultCategory)
OUTCOMES = frozenset(OutcomeCategory)


class FaultError(ValueError):
    pass


@dataclass(frozen=True)
class SessionEvent:
    """One thing that happened during a session, classified."""

    category: FaultCategory | OutcomeCategory
    detail: str = ""

    def __post_init__(self):
        if not isinstance(self.category, (FaultCategory, OutcomeCategory)):
            raise FaultError(
                "category must be a FaultCategory or OutcomeCategory, got "
                f"{type(self.category).__name__}")

    @property
    def is_fault(self):
        return isinstance(self.category, FaultCategory)

    @property
    def is_outcome(self):
        return isinstance(self.category, OutcomeCategory)


def classify(value):
    """Map a string to a category, or raise.

    Accepts either vocabulary so a caller can pass a stored string back in.
    An unknown string raises rather than defaulting to "outcome", because
    defaulting would silently hide a new failure mode as a success.
    """
    if isinstance(value, (FaultCategory, OutcomeCategory)):
        return value
    if not isinstance(value, str):
        raise FaultError(f"cannot classify {type(value).__name__}")
    for member in FaultCategory:
        if member.value == value:
            return member
    for member in OutcomeCategory:
        if member.value == value:
            return member
    raise FaultError(f"unknown category: {value!r}")


def count_faults(events):
    """Number of fault events. Outcomes are ignored, not counted as zero-fault."""
    return sum(1 for e in events if e.is_fault)


def summarise(events):
    """Per-category counts, split into faults and outcomes."""
    faults, outcomes = {}, {}
    for event in events:
        target = faults if event.is_fault else outcomes
        key = event.category.value
        target[key] = target.get(key, 0) + 1
    return {"faults": faults, "outcomes": outcomes,
            "fault_count": sum(faults.values()),
            "outcome_count": sum(outcomes.values())}


def qualifies_for_streak(events, decisions_recorded):
    """Whether a session counts toward R1.

    Three conditions, all required:
    - no fault events
    - at least one decision recorded, so the session actually scanned
    - at least one event, so the session did something

    The decision requirement is the one the audit found missing: ten empty
    sessions could otherwise satisfy R1 without anything being watched.
    """
    if decisions_recorded <= 0:
        return False, "no decisions recorded, so the session did not scan"
    faults = count_faults(events)
    if faults:
        return False, f"{faults} fault(s) recorded"
    if not events:
        return False, "no events recorded"
    return True, "fault-free with recorded coverage"
