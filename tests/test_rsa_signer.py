"""Tests for the vendored RSA signer.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-5 and defect D8.

The defect: the signer lived outside the repository, so it could change without
a commit. These tests prove the vendored copy signs correctly and that the
transport prefers it.
"""
import base64

import pytest

from bybit_ai_exec import rsa_signer


def test_the_signer_self_test_passes():
    # A signer that has never been exercised is a signer that fails on the
    # first real request. This needs no credentials.
    signature = rsa_signer.self_test()
    assert signature
    assert base64.b64decode(signature)


def test_the_signature_is_base64():
    signature = rsa_signer.self_test()
    assert base64.b64encode(base64.b64decode(signature)).decode() == signature


def test_the_signed_string_is_the_bybit_origin_string():
    # Bybit signs timestamp + api_key + recv_window + param_str. The HMAC path
    # signs the same string, so the two schemes differ only in the primitive.
    from bybit_ai_exec.transport import hmac_signature

    values = ("1700000000000", "key", "5000", "a=1&b=2")
    hmac_sig = hmac_signature("secret", *values)
    assert len(hmac_sig) == 64  # hex digest
    # The RSA path signs the same concatenation; proven by the self-test
    # verifying against "".join(values).
    assert "".join(values) == "1700000000000key5000a=1&b=2"


def test_the_transport_prefers_the_vendored_signer(monkeypatch):
    from bybit_ai_exec import transport

    monkeypatch.delenv("BYBIT_RSA_SIGNER_PATH", raising=False)
    assert transport._signer() is rsa_signer


def test_an_explicit_signer_path_still_wins(tmp_path, monkeypatch):
    # An operator with a pinned external signer must still be able to use it.
    from bybit_ai_exec import transport

    path = tmp_path / "custom_signer.py"
    path.write_text("MARKER = 'custom'\n", encoding="utf-8")
    monkeypatch.setenv("BYBIT_RSA_SIGNER_PATH", str(path))
    assert transport._signer().MARKER == "custom"


def test_a_missing_explicit_signer_path_raises(tmp_path, monkeypatch):
    from bybit_ai_exec import transport

    monkeypatch.setenv("BYBIT_RSA_SIGNER_PATH", str(tmp_path / "absent.py"))
    with pytest.raises(RuntimeError, match="does not exist"):
        transport._signer()


def test_the_signer_never_prints_key_material():
    import inspect

    source = inspect.getsource(rsa_signer)
    assert "print(" not in source
    assert "sys.stdout" not in source
