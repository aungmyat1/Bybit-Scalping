"""Tests for endpoint isolation and signing-scheme selection.

The failure this prevents is the worst one available to this project: a
verification run that silently reaches mainnet. The default must be demo, and
an unrecognised value must raise rather than fall back.

The second failure is subtler and was found by running the checklist against
the real demo account: the transport only spoke RSA, while the demo key is
HMAC. Every private call returned 10004 "Error sign". The scheme now follows
the credential that is present.
"""
import pytest

from bybit_ai_exec.transport import (
    DEMO_URL,
    MAINNET_URL,
    EndpointError,
    assert_demo_isolation,
    hmac_signature,
    resolve_auth,
    resolve_base_url,
)


def test_the_default_endpoint_is_demo():
    assert resolve_base_url({}) == DEMO_URL


def test_demo_is_selected_explicitly():
    assert resolve_base_url({"BYBIT_ENV": "demo"}) == DEMO_URL


def test_mainnet_must_be_asked_for():
    assert resolve_base_url({"BYBIT_ENV": "mainnet"}) == MAINNET_URL


def test_the_value_is_case_insensitive():
    assert resolve_base_url({"BYBIT_ENV": "MAINNET"}) == MAINNET_URL


def test_an_unrecognised_value_raises_rather_than_falling_back():
    # A typo must not decide which account is traded.
    with pytest.raises(EndpointError, match="refusing to guess"):
        resolve_base_url({"BYBIT_ENV": "maintnet"})


def test_a_demo_key_against_mainnet_is_refused():
    with pytest.raises(EndpointError, match="demo API key"):
        assert_demo_isolation(MAINNET_URL, "demo-abc123")


def test_a_demo_key_against_demo_is_allowed():
    assert assert_demo_isolation(DEMO_URL, "demo-abc123")


def test_a_live_key_against_mainnet_is_allowed():
    assert assert_demo_isolation(MAINNET_URL, "live-abc123")


# -- signing scheme -------------------------------------------------------


def test_an_hmac_secret_selects_hmac():
    assert resolve_auth({"BYBIT_API_SECRET": "s3cret"}) == ("hmac", "s3cret")


def test_a_private_key_path_selects_rsa():
    assert resolve_auth({"BYBIT_API_PRIVATE_KEY_PATH": "/k.pem"}) == (
        "rsa", "/k.pem")


def test_both_credentials_raise_rather_than_picking_one():
    # An ambiguous configuration must not silently choose a scheme.
    with pytest.raises(RuntimeError, match="exactly one signing scheme"):
        resolve_auth({"BYBIT_API_SECRET": "s", "BYBIT_API_PRIVATE_KEY_PATH": "/k"})


def test_no_credential_raises():
    with pytest.raises(RuntimeError, match="no signing credential"):
        resolve_auth({})


def test_hmac_signature_matches_the_documented_construction():
    # Bybit signs timestamp + api_key + recv_window + param_str with HMAC-SHA256
    # and hex-encodes the digest.
    import hashlib
    import hmac as hmac_mod
    expected = hmac_mod.new(
        b"secret", b"1700000000000key5000a=1&b=2",
        hashlib.sha256).hexdigest()
    assert hmac_signature("secret", "1700000000000", "key", "5000",
                          "a=1&b=2") == expected


def test_hmac_signature_requires_a_secret():
    with pytest.raises(RuntimeError, match="HMAC secret"):
        hmac_signature("", "1", "k", "5000", "")


# -- clock offset ---------------------------------------------------------


def test_the_signed_timestamp_includes_the_measured_offset():
    # Measuring the offset without applying it is useless: the signature is
    # built from the local clock, so a drifting machine fails every private
    # call with retCode 10002 even though check_clock reported a healthy offset.
    from bybit_ai_exec.transport import BybitTransport
    transport = BybitTransport(
        api_key="k", auth=("hmac", "s"), base_url=DEMO_URL,
        clock=lambda: 1_700_000_000.0)
    transport.clock_offset_ms = 0
    assert transport._timestamp() == "1700000000000"
    transport.clock_offset_ms = 250
    assert transport._timestamp() == "1700000000250"


def test_the_offset_defaults_to_zero():
    from bybit_ai_exec.transport import BybitTransport
    transport = BybitTransport(api_key="k", auth=("hmac", "s"),
                               base_url=DEMO_URL)
    assert transport.clock_offset_ms == 0
