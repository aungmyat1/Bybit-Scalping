"""Which account a command touches, resolved once and printed.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-02 and defect D1.

The defect: three documents disagreed about the environment. The README said
mainnet-only with "no testnet/demo configuration"; READINESS said the resolver
defaults to demo and mainnet needs `BYBIT_ENV=mainnet`; OBJECTIVE pinned a UID
through `BYBIT_EXPECTED_DEMO_UID`. Which account a command touches must never be
ambiguous, because the failure mode is trading someone else's money.

This module is the one place that answers the question. It returns a frozen
`Environment` carrying the endpoint, the environment name, the signing scheme,
and the UID pin, plus a one-line banner. Every command prints the banner before
it does anything, so the operator sees the target account on every run.

The rules, all fail-closed:

- `BYBIT_ENV` unset means **demo**. A default that reaches mainnet is a default
  that eventually trades mainnet by accident.
- An unrecognised value raises. A typo must not decide which account is traded.
- A demo key against mainnet raises, and so does a live key against demo. The
  two key spaces are not interchangeable, so a mismatch means the configuration
  is wrong somewhere.
- The UID pin is required. Without it there is nothing to verify the account
  against.

Pure functions plus one env reader. No network, no clock.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .transport import (
    DEMO_URL,
    MAINNET_URL,
    EndpointError,
    assert_demo_isolation,
    resolve_auth,
    resolve_base_url,
)

DEMO = "demo"
MAINNET = "mainnet"


class EnvironmentError(ValueError):
    """An ambiguous or contradictory environment configuration."""


@dataclass(frozen=True)
class Environment:
    """The resolved target: one endpoint, one account, one signing scheme."""

    name: str
    base_url: str
    auth_kind: str
    expected_uid: str
    api_key_tail: str

    @property
    def is_demo(self):
        return self.name == DEMO

    def banner(self):
        """One line naming the target account, safe to print and to log.

        Both identifiers are masked to their last four characters. The plan
        asked for the last four of the UID, and the reason is the same for both
        fields: a banner is written to terminal scrollback, to CI logs, and to
        screenshots. A full UID is an account identifier that survives in all
        three, and it is not needed to answer the question the banner exists to
        answer - *is this the account I think it is?* The last four characters
        answer that; the full value does not answer it any better.
        """
        return (f"env={self.name} endpoint={self.base_url} "
                f"auth={self.auth_kind} uid=...{self.uid_tail} "
                f"key=...{self.api_key_tail}")

    @property
    def uid_tail(self):
        """The last four characters of the UID, or stars if it is shorter."""
        return self.expected_uid[-4:] if len(self.expected_uid) >= 4 else "****"


def load_dotenv(path=None, env=None):
    """Load a `.env` file into the environment without overriding anything.

    The README told the operator to load `.env` "by your shell", which meant
    every command needed eight exported variables and a forgotten one produced
    a confusing auth error rather than a clear one. Loading it here makes the
    resolution single and reproducible.

    Precedence is deliberate: a variable already present in the environment
    wins. An explicit `$env:BYBIT_ENV = "mainnet"` must not be silently
    overridden by a stale line in a file, because that is the direction that
    reaches the wrong account.

    Returns the names that were loaded, so a caller can report them without
    printing values.
    """
    env = os.environ if env is None else env
    target = Path(path) if path is not None else Path(".env")
    if not target.is_file():
        return ()
    loaded = []
    for raw in target.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        name = name.strip()
        if not name or name in env:
            continue
        env[name] = value.strip().strip('"').strip("'")
        loaded.append(name)
    return tuple(loaded)


def resolve_environment(env=None):
    """Resolve the target environment, or raise.

    Every check runs here rather than at the call site, so a command cannot
    reach the exchange without having passed all of them.
    """
    env = os.environ if env is None else env

    base_url = resolve_base_url(env)
    name = DEMO if base_url == DEMO_URL else MAINNET

    api_key = str(env.get("BYBIT_API_KEY") or "").strip().strip('"').strip("'")
    if not api_key:
        raise EnvironmentError("BYBIT_API_KEY is not set")

    try:
        auth_kind, _credential = resolve_auth(env)
    except RuntimeError as exc:
        raise EnvironmentError(str(exc)) from None

    try:
        assert_demo_isolation(base_url, api_key)
    except EndpointError as exc:
        raise EnvironmentError(str(exc)) from None

    # The reverse direction: a live key against the demo endpoint is just as
    # wrong, and Bybit answers it with an unhelpful auth error rather than a
    # clear one. Catch it here where the message can say what is wrong.
    if base_url == DEMO_URL and api_key.lower().startswith("live"):
        raise EnvironmentError(
            "a live API key is configured against the demo endpoint")

    expected_uid = str(
        env.get("BYBIT_EXPECTED_DEMO_UID")
        or env.get("EXPECTED_DEMO_UID")
        or "").strip().strip('"').strip("'")
    if not expected_uid:
        raise EnvironmentError(
            "BYBIT_EXPECTED_DEMO_UID is not set; refusing to run without an "
            "account identity pin")

    return Environment(
        name=name,
        base_url=base_url,
        auth_kind=auth_kind,
        expected_uid=expected_uid,
        api_key_tail=api_key[-4:] if len(api_key) >= 4 else "****",
    )


def truth_table():
    """The environment resolution rules, as data.

    Exists so the documentation and the code cannot drift: the doc renders this
    table, and a test asserts the resolver agrees with every row.
    """
    return (
        ("BYBIT_ENV unset", DEMO, "the default must never reach mainnet"),
        ("BYBIT_ENV=demo", DEMO, "explicit demo"),
        ("BYBIT_ENV=testnet", DEMO, "Bybit's demo endpoint is the testnet"),
        ("BYBIT_ENV=mainnet", MAINNET, "must be asked for by name"),
        ("BYBIT_ENV=live", MAINNET, "alias"),
        ("BYBIT_ENV=prod", MAINNET, "alias"),
        ("BYBIT_ENV=<anything else>", None, "raises; a typo must not decide"),
    )
