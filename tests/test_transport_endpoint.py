"""Tests for endpoint isolation.

The failure this prevents is the worst one available to this project: a
verification run that silently reaches mainnet. The default must be demo, and
an unrecognised value must raise rather than fall back.
"""
import pytest

from bybit_ai_exec.transport import (
    DEMO_URL,
    MAINNET_URL,
    EndpointError,
    assert_demo_isolation,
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
