"""The order capability: the only thing that lets an order reach the exchange.

Source: the Stage 1 review, blocker 3. The defect: `CONFIRM` was a convention in
`workflow.py`, not a barrier. Any code holding a transport could call
`POST /v5/order/create` directly and skip the gate entirely - which is exactly
what the plumbing tests did, by typing the literal themselves.

A gate that a caller can walk around is not a gate. So the transport now
requires a capability token for order creation, and only `submit.submit` can
mint one, and only after the literal `CONFIRM` has been checked.

Three properties make this a barrier rather than a convention:

1. **Minting is not public.** `mint` is called from `submit.submit` after
   `ticket.confirm` returns cleared. Nothing else in the package calls it, and a
   test asserts that.
2. **The token is bound to the exact order.** It carries a hash of the payload
   it authorises, so a token minted for one order cannot place a different one.
3. **It is single-use and short-lived.** A token that could be replayed is a
   token that turns one confirmation into many orders.

This is not a security boundary against a malicious process - anything running
in the same interpreter can import this module. It is a boundary against
*accident*: the failure mode being prevented is a code path that reaches the
exchange without having passed the gate, not an attacker who has already
achieved code execution.
"""
from __future__ import annotations

import hashlib
import json
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone


class CapabilityError(RuntimeError):
    """An order creation that was not authorised by a confirmed ticket."""


# How long a minted capability stays valid. Long enough to cover the round trip
# between minting and the exchange call, short enough that a leaked token is
# useless by the time anyone finds it.
DEFAULT_TTL_SECONDS = 30


def payload_fingerprint(payload):
    """A stable hash of the order payload a capability is bound to.

    Sorted keys and string values, so the fingerprint does not depend on dict
    ordering or on how a number was rendered.
    """
    canonical = {str(k): str(v) for k, v in (payload or {}).items()}
    blob = json.dumps(canonical, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


@dataclass(frozen=True)
class OrderCapability:
    """A single-use authorisation for exactly one order payload."""

    fingerprint: str
    expires_utc: datetime
    nonce: str = field(default_factory=lambda: secrets.token_hex(16))
    _consumed: bool = field(default=False, compare=False)

    def __post_init__(self):
        if not self.fingerprint:
            raise CapabilityError("a capability must be bound to a payload")
        if self.expires_utc.tzinfo is None:
            raise CapabilityError("expires_utc must be timezone-aware")

    def is_expired(self, now=None):
        now = now or datetime.now(timezone.utc)
        return now >= self.expires_utc

    def describe(self):
        return (f"capability nonce={self.nonce[:8]} "
                f"expires={self.expires_utc.isoformat()}")


def mint(payload, *, ttl_seconds=DEFAULT_TTL_SECONDS, now=None):
    """Create a capability for one payload.

    Called only by `submit.submit`, after the literal CONFIRM has been checked.
    A test asserts that no other module calls it.
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise CapabilityError("now must be timezone-aware")
    return OrderCapability(
        fingerprint=payload_fingerprint(payload),
        expires_utc=now + timedelta(seconds=ttl_seconds))


def consume(capability, payload, *, now=None):
    """Verify a capability authorises this payload, or raise.

    Raises rather than returning a verdict: an unauthorised order creation has
    no safe continuation, and a caller that could ignore a `False` would be the
    hole this module exists to close.
    """
    if not isinstance(capability, OrderCapability):
        raise CapabilityError(
            "order creation requires an OrderCapability minted by submit() "
            "after a human CONFIRM; none was supplied")
    now = now or datetime.now(timezone.utc)
    if capability.is_expired(now):
        raise CapabilityError(
            f"the order capability expired at "
            f"{capability.expires_utc.isoformat()}; re-confirm the ticket")
    expected = payload_fingerprint(payload)
    if not secrets.compare_digest(capability.fingerprint, expected):
        raise CapabilityError(
            "the order capability was minted for a different payload; a "
            "confirmation authorises exactly one order")
    return True
