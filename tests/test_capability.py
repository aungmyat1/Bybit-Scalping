"""The order capability: CONFIRM as a barrier, not a convention.

Source: the Stage 1 review, blocker 3. The defect: `CONFIRM` was checked in
`workflow.py`, but any code holding a transport could call
`POST /v5/order/create` directly and skip it. The plumbing tests did exactly
that, by typing the literal themselves.

The tests that matter here are the ones asserting a *refusal*: no capability,
a capability for a different payload, an expired capability, and a capability
minted outside `submit`. A test that only shows the happy path would not have
caught the original defect.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bybit_ai_exec.capability import (
    DEFAULT_TTL_SECONDS,
    CapabilityError,
    OrderCapability,
    consume,
    mint,
    payload_fingerprint,
)

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)

ORDER = {"category": "linear", "symbol": "BTCUSDT", "side": "Buy",
         "orderType": "Limit", "qty": "0.008", "price": "61100",
         "timeInForce": "PostOnly", "orderLinkId": "aiexec-test"}


# -- the fingerprint ------------------------------------------------------


def test_the_fingerprint_is_order_independent():
    a = payload_fingerprint({"a": 1, "b": 2})
    b = payload_fingerprint({"b": 2, "a": 1})
    assert a == b


def test_the_fingerprint_changes_when_a_value_changes():
    assert payload_fingerprint(ORDER) != payload_fingerprint(
        {**ORDER, "qty": "0.009"})


def test_the_fingerprint_changes_when_the_price_changes():
    assert payload_fingerprint(ORDER) != payload_fingerprint(
        {**ORDER, "price": "61101"})


# -- minting --------------------------------------------------------------


def test_a_minted_capability_authorises_its_own_payload():
    capability = mint(ORDER, now=NOW)
    assert consume(capability, ORDER, now=NOW) is True


def test_a_capability_is_bound_to_one_payload():
    """A confirmation authorises exactly one order."""
    capability = mint(ORDER, now=NOW)
    with pytest.raises(CapabilityError, match="different payload"):
        consume(capability, {**ORDER, "qty": "0.009"}, now=NOW)


def test_a_capability_expires():
    capability = mint(ORDER, now=NOW, ttl_seconds=30)
    later = NOW + timedelta(seconds=31)
    with pytest.raises(CapabilityError, match="expired"):
        consume(capability, ORDER, now=later)


def test_a_capability_is_valid_just_before_it_expires():
    capability = mint(ORDER, now=NOW, ttl_seconds=30)
    just_before = NOW + timedelta(seconds=29)
    assert consume(capability, ORDER, now=just_before) is True


def test_the_default_ttl_is_short():
    """A leaked token must be useless by the time anyone finds it."""
    assert DEFAULT_TTL_SECONDS <= 60


def test_minting_requires_a_timezone_aware_clock():
    with pytest.raises(CapabilityError, match="timezone-aware"):
        mint(ORDER, now=datetime(2026, 12, 1, 12, 0))


def test_a_capability_needs_a_fingerprint():
    with pytest.raises(CapabilityError, match="bound to a payload"):
        OrderCapability(fingerprint="", expires_utc=NOW)


def test_each_mint_gets_a_distinct_nonce():
    a = mint(ORDER, now=NOW)
    b = mint(ORDER, now=NOW)
    assert a.nonce != b.nonce


# -- the transport barrier ------------------------------------------------


def test_order_creation_without_a_capability_is_refused():
    """The defect this closes: a caller with a transport could skip CONFIRM."""
    from bybit_ai_exec.transport import BybitTransport

    client = BybitTransport.__new__(BybitTransport)
    with pytest.raises(ValueError, match="order creation refused"):
        client.call("POST", "/v5/order/create", ORDER)


def test_order_creation_with_a_foreign_capability_is_refused():
    from bybit_ai_exec.transport import BybitTransport

    client = BybitTransport.__new__(BybitTransport)
    capability = mint({**ORDER, "qty": "0.009"}, now=datetime.now(timezone.utc))
    with pytest.raises(ValueError, match="different payload"):
        client.call("POST", "/v5/order/create", ORDER, capability=capability)


def test_order_creation_with_a_non_capability_is_refused():
    from bybit_ai_exec.transport import BybitTransport

    client = BybitTransport.__new__(BybitTransport)
    with pytest.raises(ValueError, match="order creation refused"):
        client.call("POST", "/v5/order/create", ORDER, capability="CONFIRM")


def test_a_cancel_does_not_need_a_capability():
    """A cancel reduces exposure, so it must never be blocked.

    Requiring a capability to cancel would mean a lost token could leave a
    resting order in the book, which is worse than the order it cancels.
    """
    from bybit_ai_exec.transport import BybitTransport

    client = BybitTransport.__new__(BybitTransport)
    # It fails later, on the network, not on the capability check.
    with pytest.raises(Exception) as exc:
        client.call("POST", "/v5/order/cancel",
                    {"category": "linear", "symbol": "BTCUSDT",
                     "orderLinkId": "aiexec-test"})
    assert "capability" not in str(exc.value).lower()


# -- only submit may mint -------------------------------------------------


def test_only_submit_mints_a_capability():
    """Minting is the gate. If anything else can mint, the gate is a formality.

    An AST walk rather than a grep: the word `mint` appears in prose, and a
    test that flags prose gets weakened until it flags nothing.
    """
    import ast
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "src" / "bybit_ai_exec"
    allowed = {"workflow.py", "transport.py", "capability.py"}
    offenders = []
    for path in root.glob("*.py"):
        if path.name in allowed:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = getattr(func, "id", None) or getattr(func, "attr", None)
            if name == "mint":
                offenders.append(f"{path.name}:{node.lineno}")
    assert not offenders, (
        f"these call sites mint an order capability outside the gate: "
        f"{offenders}")


def test_the_workflow_mints_only_after_the_confirm_check():
    """The mint must come after the literal CONFIRM, not before it."""
    import inspect
    from bybit_ai_exec import workflow

    source = inspect.getsource(workflow.Workflow.execute)
    confirm = source.index('confirmation!="CONFIRM"')
    minted = source.index("mint(params)")
    assert confirm < minted, (
        "the capability must be minted after the CONFIRM check")
