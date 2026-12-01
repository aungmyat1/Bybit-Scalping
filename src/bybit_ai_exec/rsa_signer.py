"""Bybit V5 RSA-SHA256 signer, vendored into the repository.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-5 and defect D8.

The defect: the signer was loaded from
`~/.copilot/skills/bybit-trading/rsa_signer.py`, outside the repository. A
dependency outside the repo is a dependency that can change without a commit,
disappear on another machine, or differ between the machine that ran the tests
and the machine that placed the order.

This is a copy of that file, unchanged in behaviour. `transport.py` prefers it
and falls back to the external path only when `BYBIT_RSA_SIGNER_PATH` names one
explicitly, so an operator who has a pinned external signer can still use it.

The signing construction, which is the part that must not drift: Bybit signs
`timestamp + api_key + recv_window + param_str` with RSA PKCS#1 v1.5 and
SHA-256, then base64-encodes the signature. The same string is what HMAC-SHA256
signs in `transport.hmac_signature`, so the two schemes differ only in the
primitive.

Key material is read from a path, never from the environment as a literal, and
never printed.
"""
from __future__ import annotations

import base64
import os
from pathlib import Path


def _crypto():
    try:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding, rsa
    except ImportError:
        raise RuntimeError("cryptography_missing") from None
    return hashes, serialization, padding, rsa


def sign_bytes(private_key, timestamp, api_key, recv_window, param_str):
    """Sign the Bybit origin string with an already-loaded private key."""
    hashes, _, padding, _ = _crypto()
    message = (str(timestamp) + str(api_key) + str(recv_window)
               + str(param_str)).encode("utf-8")
    signed = private_key.sign(message, padding.PKCS1v15(), hashes.SHA256())
    return base64.b64encode(signed).decode("ascii")


def sign_request(timestamp, api_key, recv_window, param_str, private_key_path):
    """Load the key from a path and sign. The path is expanded, never logged."""
    _, serialization, _, rsa = _crypto()
    key_path = Path(os.path.expandvars(os.path.expanduser(str(private_key_path))))
    private_key = serialization.load_pem_private_key(key_path.read_bytes(),
                                                     password=None)
    if not isinstance(private_key, rsa.RSAPrivateKey):
        raise RuntimeError("rsa_private_key_required")
    return sign_bytes(private_key, timestamp, api_key, recv_window, param_str)


def self_test():
    """Sign and verify with a throwaway key, so the primitive is proven.

    A signer that has never been exercised is a signer that fails on the first
    real request. This runs in the test suite and needs no credentials.
    """
    _, _, padding, rsa = _crypto()
    from cryptography.hazmat.primitives import hashes

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    values = ("1700000000000", "synthetic-api-key", "5000",
              "category=linear&symbol=BTCUSDT")
    signature = sign_bytes(private_key, *values)
    private_key.public_key().verify(
        base64.b64decode(signature), ("".join(values)).encode("utf-8"),
        padding.PKCS1v15(), hashes.SHA256())
    return signature
