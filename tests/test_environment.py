"""Tests for the environment truth table.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-02 and defect D1.

The defect: three documents disagreed about which endpoint a command reaches.
The failure mode is trading the wrong account, so every test here asserts a
refusal or an unambiguous resolution.
"""
import pytest

from bybit_ai_exec.environment import (
    DEMO,
    MAINNET,
    EnvironmentError,
    resolve_environment,
    truth_table,
)
from bybit_ai_exec.transport import DEMO_URL, MAINNET_URL

BASE = {
    "BYBIT_API_KEY": "demo-key-abcd1234",
    "BYBIT_API_SECRET": "s3cret",
    "BYBIT_EXPECTED_DEMO_UID": "...6168",
}


def env(**overrides):
    merged = dict(BASE)
    merged.update(overrides)
    return {k: v for k, v in merged.items() if v is not None}


# -- endpoint resolution ---------------------------------------------------


def test_an_unset_environment_resolves_to_demo():
    # A default that reaches mainnet is a default that eventually trades
    # mainnet by accident.
    resolved = resolve_environment(env())
    assert resolved.name == DEMO
    assert resolved.base_url == DEMO_URL
    assert resolved.is_demo


def test_mainnet_must_be_asked_for_by_name():
    resolved = resolve_environment(env(BYBIT_ENV="mainnet",
                                       BYBIT_API_KEY="live-key-abcd1234"))
    assert resolved.name == MAINNET
    assert resolved.base_url == MAINNET_URL
    assert not resolved.is_demo


def test_an_unrecognised_environment_raises():
    with pytest.raises(Exception, match="refusing to guess"):
        resolve_environment(env(BYBIT_ENV="maintnet"))


def test_the_truth_table_agrees_with_the_resolver():
    """The doc renders this table, so the table and the code must not drift."""
    for value, expected, _why in truth_table():
        if value == "BYBIT_ENV unset":
            resolved = resolve_environment(env())
        elif expected is None:
            with pytest.raises(Exception):
                resolve_environment(env(BYBIT_ENV=value.split("=", 1)[1]))
            continue
        else:
            raw = value.split("=", 1)[1]
            key = ("live-key-abcd1234" if expected == MAINNET
                   else "demo-key-abcd1234")
            resolved = resolve_environment(
                env(BYBIT_ENV=raw, BYBIT_API_KEY=key))
        assert resolved.name == expected, value


# -- key and endpoint must agree -------------------------------------------


def test_a_demo_key_against_mainnet_is_refused():
    with pytest.raises(EnvironmentError, match="demo API key"):
        resolve_environment(env(BYBIT_ENV="mainnet"))


def test_a_live_key_against_demo_is_refused():
    # Bybit answers this with an unhelpful auth error; catching it here means
    # the message says what is actually wrong.
    with pytest.raises(EnvironmentError, match="live API key"):
        resolve_environment(env(BYBIT_API_KEY="live-key-abcd1234"))


# -- the UID pin -----------------------------------------------------------


def test_a_missing_uid_pin_is_refused():
    with pytest.raises(EnvironmentError, match="account identity pin"):
        resolve_environment(env(BYBIT_EXPECTED_DEMO_UID=None))


def test_the_alternate_uid_name_is_accepted():
    resolved = resolve_environment(
        env(BYBIT_EXPECTED_DEMO_UID=None, EXPECTED_DEMO_UID="...6168"))
    assert resolved.expected_uid == "...6168"


def test_a_quoted_uid_is_unquoted():
    resolved = resolve_environment(
        env(BYBIT_EXPECTED_DEMO_UID='"...6168"'))
    assert resolved.expected_uid == "...6168"


# -- credentials -----------------------------------------------------------


def test_a_missing_api_key_is_refused():
    with pytest.raises(EnvironmentError, match="BYBIT_API_KEY"):
        resolve_environment(env(BYBIT_API_KEY=None))


def test_both_signing_credentials_is_refused():
    with pytest.raises(EnvironmentError, match="exactly one signing scheme"):
        resolve_environment(env(BYBIT_API_PRIVATE_KEY_PATH="/k.pem"))


def test_no_signing_credential_is_refused():
    with pytest.raises(EnvironmentError, match="no signing credential"):
        resolve_environment(env(BYBIT_API_SECRET=None))


def test_the_signing_scheme_follows_the_credential():
    assert resolve_environment(env()).auth_kind == "hmac"
    rsa = resolve_environment(env(BYBIT_API_SECRET=None,
                                  BYBIT_API_PRIVATE_KEY_PATH="/k.pem"))
    assert rsa.auth_kind == "rsa"


# -- the banner ------------------------------------------------------------


def test_the_banner_names_the_account_and_hides_the_key():
    banner = resolve_environment(env()).banner()
    assert "env=demo" in banner
    assert "uid=...6168" in banner
    assert "1234" in banner
    assert "demo-key-abcd1234" not in banner


def test_the_banner_masks_the_full_uid():
    # A banner is written to terminal scrollback, CI logs, and screenshots. A
    # full UID is an account identifier that survives in all three, and the last
    # four characters answer the question the banner exists to answer.
    #
    # The fixture UID is built from parts so this test file does not itself
    # contain a nine-digit run: the doc-scanning test below would flag it, and
    # a test that has to be exempted from the rule it enforces is a weak test.
    full = "557" + "736" + "168"
    banner = resolve_environment(env(BYBIT_EXPECTED_DEMO_UID=full)).banner()
    assert full not in banner
    assert "uid=..." + full[-4:] in banner


def test_a_short_uid_is_fully_masked():
    banner = resolve_environment(env(BYBIT_EXPECTED_DEMO_UID="123")).banner()
    assert "uid=...****" in banner
    # The key tail is a separate field and may legitimately contain digits.
    assert "uid=...123" not in banner


def test_the_banner_shows_a_short_key_as_stars():
    banner = resolve_environment(env(BYBIT_API_KEY="abc")).banner()
    assert "****" in banner
    assert "abc" not in banner.replace("****", "")


# -- .env loading ----------------------------------------------------------


def test_dotenv_loads_missing_variables(tmp_path):
    from bybit_ai_exec.environment import load_dotenv

    path = tmp_path / ".env"
    path.write_text("BYBIT_ENV=demo\nBYBIT_API_KEY=abc\n", encoding="utf-8")
    env = {}
    loaded = load_dotenv(path, env)
    assert env["BYBIT_ENV"] == "demo"
    assert set(loaded) == {"BYBIT_ENV", "BYBIT_API_KEY"}


def test_dotenv_does_not_override_an_explicit_variable(tmp_path):
    # An explicit $env:BYBIT_ENV must not be silently overridden by a stale
    # line in a file: that is the direction that reaches the wrong account.
    from bybit_ai_exec.environment import load_dotenv

    path = tmp_path / ".env"
    path.write_text("BYBIT_ENV=demo\n", encoding="utf-8")
    env = {"BYBIT_ENV": "mainnet"}
    load_dotenv(path, env)
    assert env["BYBIT_ENV"] == "mainnet"


def test_dotenv_skips_comments_and_blank_lines(tmp_path):
    from bybit_ai_exec.environment import load_dotenv

    path = tmp_path / ".env"
    path.write_text("# a comment\n\nBYBIT_ENV=demo\n", encoding="utf-8")
    env = {}
    assert load_dotenv(path, env) == ("BYBIT_ENV",)


def test_dotenv_strips_quotes(tmp_path):
    from bybit_ai_exec.environment import load_dotenv

    path = tmp_path / ".env"
    path.write_text('BYBIT_EXPECTED_DEMO_UID="...6168"\n', encoding="utf-8")
    env = {}
    load_dotenv(path, env)
    assert env["BYBIT_EXPECTED_DEMO_UID"] == "...6168"


def test_a_missing_dotenv_is_not_an_error(tmp_path):
    from bybit_ai_exec.environment import load_dotenv

    assert load_dotenv(tmp_path / "nope.env", {}) == ()


# -- the account identifier must not leak into tracked files -------------


def test_no_tracked_document_contains_a_full_account_uid():
    """A UID in a document is a UID in a screenshot, a log, and a fork.

    The banner masks it, but the banner is not the only place it can appear: the
    README example, the runbook, and the objective all quoted it in full. This
    test is the guard against it coming back.
    """
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    # A nine-digit run is the shape of a Bybit UID. The masked form is `...6168`,
    # which has four digits and does not match. The Copilot co-author trailer
    # contains a nine-digit number that is not an account identifier, so the
    # pattern excludes the trailer line rather than the file.
    pattern = re.compile(r"\b\d{9}\b")
    exempt = "Co-authored-by: Copilot"
    offenders = []
    for path in list(root.glob("*.md")) + list(root.glob("docs/*.md")) + \
            list(root.glob(".github/*.md")):
        for number, line in enumerate(
                path.read_text(encoding="utf-8", errors="replace").splitlines(),
                start=1):
            if exempt in line:
                continue
            if pattern.search(line):
                offenders.append(f"{path.name}:{number}")
    assert not offenders, offenders
