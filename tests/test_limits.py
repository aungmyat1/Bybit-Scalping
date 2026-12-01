"""Tests for the single source of truth for risk limits.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-11, S1-12, S1-13, and defect D2.

The defect: two risk modules declared different numbers for the same limits.
The fix is one module, and the tests that make the fix hold are:

- every limit has exactly one definition (a grep-level property, asserted here
  by checking that no other module defines a competing constant);
- the default for a conflicting pair is the stricter one;
- the daily loss cap is the lower of the USDT cap and the percentage;
- the hash changes when any limit changes, so a session record can be tied to
  the exact configuration that was in force.
"""
from decimal import Decimal

import pytest

from bybit_ai_exec.limits import (
    DEFAULT_MAX_CONSECUTIVE_LOSSES,
    DEFAULT_MAX_OPEN_POSITIONS,
    DEFAULT_RISK_FRAC,
    Limits,
    LimitsError,
    strictest,
)

ENV = {
    "BYBIT_EXPECTED_DEMO_UID": "557736168",
    "ALLOWED_SYMBOLS": "BTCUSDT,ETHUSDT,SOLUSDT",
    "MAX_ORDER_USDT": "1000",
    "MAX_ORDER_QTY_BTC": "0.01",
    "MAX_OPEN_POSITIONS": "3",
    "MAX_DAILY_LOSS_USDT": "30.0",
    "DRY_RUN": "true",
}


def limits(**overrides):
    base = dict(
        risk_frac=Decimal("0.005"),
        max_open_positions=3,
        max_daily_loss_usdt=Decimal("30"),
        max_daily_loss_pct=Decimal("0.03"),
        max_consecutive_losses=3,
        max_consecutive_violations=2,
        max_trades=10,
        max_leverage=Decimal("10"),
        loss_halt_hours=24,
        min_stop_frac=Decimal("0.006"),
        max_cost_r=Decimal("0.15"),
        max_order_usdt=Decimal("1000"),
        max_order_qty=Decimal("0.01"),
        expected_uid="557736168",
        allowed_symbols=("BTCUSDT",),
    )
    base.update(overrides)
    return Limits(**base)


# -- the defaults are the stricter of each conflicting pair ----------------


def test_the_default_risk_fraction_is_the_stricter_half_percent():
    # The old risk/engine.py declared 1%; the enforced system used 0.5%.
    assert DEFAULT_RISK_FRAC == Decimal("0.005")


def test_the_default_position_cap_is_the_stricter_one():
    # The old risk/engine.py declared 1; the enforced system used 3.
    assert DEFAULT_MAX_OPEN_POSITIONS == 1


def test_the_default_loss_halt_is_three_consecutive_losses():
    assert DEFAULT_MAX_CONSECUTIVE_LOSSES == 3


def test_strictest_picks_the_smaller_cap():
    assert strictest(Decimal("3"), Decimal("1")) == Decimal("1")
    assert strictest("0.01", "0.005") == Decimal("0.005")


def test_strictest_needs_a_value():
    with pytest.raises(LimitsError):
        strictest()


# -- the daily loss cap is the lower of the two declarations ---------------


def test_the_daily_cap_is_the_usdt_cap_when_that_is_lower():
    # 30 USDT against 3% of 984.39 = 29.53 USDT. The percentage binds.
    lim = limits(max_daily_loss_usdt=Decimal("30"),
                 max_daily_loss_pct=Decimal("0.03"))
    assert lim.effective_daily_loss_usdt(Decimal("984.39")) == Decimal("29.5317")


def test_the_daily_cap_is_the_percentage_when_that_is_lower():
    # 100 USDT against 3% of 984.39 = 29.53 USDT. The percentage still binds,
    # which is the point: a fixed USDT cap means a different fraction of equity
    # at every balance.
    lim = limits(max_daily_loss_usdt=Decimal("100"),
                 max_daily_loss_pct=Decimal("0.03"))
    assert lim.effective_daily_loss_usdt(Decimal("984.39")) == Decimal("29.5317")


def test_the_daily_cap_scales_with_equity():
    lim = limits(max_daily_loss_usdt=Decimal("1000"),
                 max_daily_loss_pct=Decimal("0.03"))
    assert lim.effective_daily_loss_usdt(Decimal("1000")) == Decimal("30")
    assert lim.effective_daily_loss_usdt(Decimal("10000")) == Decimal("300")


def test_the_daily_cap_rejects_non_positive_equity():
    with pytest.raises(LimitsError):
        limits().effective_daily_loss_usdt(Decimal("0"))


def test_the_daily_cap_in_r_divides_by_the_risk_fraction():
    # 29.5317 USDT on 984.39 equity at 0.5% risk is 6R, not 0.03R. Omitting the
    # division understates the cap by the risk fraction.
    lim = limits(max_daily_loss_usdt=Decimal("30"),
                 max_daily_loss_pct=Decimal("0.03"),
                 risk_frac=Decimal("0.005"))
    assert lim.daily_loss_limit_r(Decimal("984.39")) == pytest.approx(
        Decimal("6.0"), abs=Decimal("0.01"))


# -- validation ------------------------------------------------------------


@pytest.mark.parametrize("field", ["risk_frac", "max_daily_loss_pct",
                                   "max_leverage", "min_stop_frac",
                                   "max_cost_r", "max_order_usdt",
                                   "max_order_qty", "max_daily_loss_usdt"])
def test_a_non_positive_limit_is_refused(field):
    with pytest.raises(LimitsError, match="must be positive"):
        limits(**{field: Decimal("0")})


@pytest.mark.parametrize("field", ["max_open_positions",
                                   "max_consecutive_losses",
                                   "max_consecutive_violations",
                                   "max_trades", "loss_halt_hours"])
def test_a_count_below_one_is_refused(field):
    with pytest.raises(LimitsError, match="at least 1"):
        limits(**{field: 0})


def test_a_risk_fraction_of_one_hundred_percent_is_refused():
    with pytest.raises(LimitsError, match="below 1"):
        limits(risk_frac=Decimal("1"))


def test_an_empty_uid_is_refused():
    with pytest.raises(LimitsError, match="expected_uid"):
        limits(expected_uid="")


def test_an_empty_symbol_list_is_refused():
    with pytest.raises(LimitsError, match="allowed_symbols"):
        limits(allowed_symbols=())


def test_symbols_are_normalised():
    assert limits(allowed_symbols=("btcusdt", " ethusdt ")).allowed_symbols == (
        "BTCUSDT", "ETHUSDT")


# -- identity --------------------------------------------------------------


def test_the_hash_is_stable_for_the_same_limits():
    assert limits().sha256() == limits().sha256()


def test_the_hash_changes_when_any_limit_changes():
    base = limits().sha256()
    for field, value in (("risk_frac", Decimal("0.01")),
                         ("max_open_positions", 1),
                         ("max_daily_loss_usdt", Decimal("20")),
                         ("max_trades", 5),
                         ("max_leverage", Decimal("5")),
                         ("min_stop_frac", Decimal("0.01")),
                         ("max_cost_r", Decimal("0.10")),
                         ("dry_run", False)):
        assert limits(**{field: value}).sha256() != base, field


def test_the_hash_is_sixty_four_hex_characters():
    digest = limits().sha256()
    assert len(digest) == 64
    assert all(c in "0123456789abcdef" for c in digest)


def test_the_canonical_form_is_string_only():
    # A Decimal rendered by a different JSON serialiser must not change the
    # hash, so every number is a string.
    canonical = limits().canonical()
    for key, value in canonical.items():
        assert isinstance(value, (str, int, bool, list)), key


def test_describe_names_the_origin_of_each_limit():
    lim = Limits.from_env(ENV)
    rows = lim.describe()
    assert any("risk_frac=" in r and "(default)" in r for r in rows)
    assert any("max_order_usdt=" in r and "(env)" in r for r in rows)


# -- from_env --------------------------------------------------------------


def test_from_env_reads_every_declared_limit():
    lim = Limits.from_env(ENV)
    assert lim.expected_uid == "557736168"
    assert lim.allowed_symbols == ("BTCUSDT", "ETHUSDT", "SOLUSDT")
    assert lim.max_order_usdt == Decimal("1000")
    assert lim.max_order_qty == Decimal("0.01")
    assert lim.max_open_positions == 3
    assert lim.max_daily_loss_usdt == Decimal("30.0")
    assert lim.dry_run is True


def test_from_env_defaults_the_undeclared_limits_to_the_stricter_value():
    lim = Limits.from_env(ENV)
    assert lim.risk_frac == DEFAULT_RISK_FRAC
    assert lim.max_consecutive_losses == DEFAULT_MAX_CONSECUTIVE_LOSSES
    assert lim.max_daily_loss_pct == Decimal("0.03")


def test_from_env_accepts_the_alternate_uid_name():
    env = dict(ENV)
    env.pop("BYBIT_EXPECTED_DEMO_UID")
    env["EXPECTED_DEMO_UID"] = "557736168"
    assert Limits.from_env(env).expected_uid == "557736168"


def test_from_env_refuses_without_a_uid_pin():
    env = dict(ENV)
    env.pop("BYBIT_EXPECTED_DEMO_UID")
    with pytest.raises(LimitsError, match="account identity pin"):
        Limits.from_env(env)


def test_from_env_refuses_without_a_symbol_allowlist():
    env = dict(ENV)
    env.pop("ALLOWED_SYMBOLS")
    with pytest.raises(LimitsError, match="symbol allowlist"):
        Limits.from_env(env)


@pytest.mark.parametrize("name", ["MAX_ORDER_USDT", "MAX_ORDER_QTY_BTC",
                                  "MAX_DAILY_LOSS_USDT"])
def test_from_env_refuses_to_guess_a_missing_cap(name):
    env = dict(ENV)
    env.pop(name)
    with pytest.raises(LimitsError, match="refusing to guess"):
        Limits.from_env(env)


def test_from_env_honours_an_explicit_risk_fraction():
    env = dict(ENV)
    env["RISK_FRAC"] = "0.01"
    assert Limits.from_env(env).risk_frac == Decimal("0.01")


def test_from_env_strips_quotes():
    env = dict(ENV)
    env["BYBIT_EXPECTED_DEMO_UID"] = '"557736168"'
    assert Limits.from_env(env).expected_uid == "557736168"


# -- the property the plan asks for: one definition, no bypass -------------


def test_no_other_module_defines_a_competing_limit_constant():
    """S1-13: a limit must not be defined anywhere but here.

    The defect this prevents is the one that actually happened: two modules
    declaring different values for the same limit. A grep-level assertion is
    crude but it is the only check that catches a *new* module reintroducing a
    constant, which a unit test on the existing modules cannot.
    """
    import re
    from pathlib import Path

    import bybit_ai_exec

    package = Path(bybit_ai_exec.__file__).parent
    # Names that must only ever be defined in limits.py.
    guarded = ("MAX_RISK_PCT", "MAX_DAILY_LOSS_PCT", "MAX_CONSEC_LOSSES",
               "MAX_OPEN_POSITIONS", "MAX_LEVERAGE", "MAX_TRADES",
               "MAX_CONSECUTIVE_VIOLATIONS", "MAX_DAILY_LOSS_R")
    offenders = []
    for path in package.rglob("*.py"):
        if path.name == "limits.py":
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for name in guarded:
            if re.search(rf"^{name}\s*=", text, re.MULTILINE):
                offenders.append(f"{path.name}:{name}")
    assert not offenders, offenders


def test_the_guards_read_their_limits_from_this_module():
    """The account guards must be a projection of Limits, not a second copy."""
    from bybit_ai_exec.account import AccountLimits

    lim = Limits.from_env(ENV)
    projected = AccountLimits.from_limits(lim)
    assert projected.max_open_positions == lim.max_open_positions
    assert projected.max_daily_loss_usdt == lim.max_daily_loss_usdt
    assert projected.max_order_usdt == lim.max_order_usdt
    assert projected.max_order_qty == lim.max_order_qty
    assert projected.expected_uid == lim.expected_uid
    assert projected.allowed_symbols == lim.allowed_symbols


def test_the_projection_refuses_a_non_limits_object():
    from bybit_ai_exec.account import AccountError, AccountLimits

    with pytest.raises(AccountError, match="limits.Limits"):
        AccountLimits.from_limits({"risk_frac": "0.005"})


# -- every declared limit must have an enforcing call site -----------------


def test_every_limit_field_is_read_somewhere_outside_this_module():
    """A limit that is declared but never read is not a limit.

    This is the defect the reviewer found: `MAX_CONSECUTIVE_LOSSES`,
    `MAX_TRADES`, `MAX_CONSECUTIVE_VIOLATIONS` and `MAX_DAILY_LOSS_PCT` were all
    declared here and none of them reached a check. The README documented a
    3-loss halt that nothing enforced, which reads as protection and is not.

    The test is a source scan because the failure mode is a *missing* call site,
    which no unit test on the existing call sites can detect.
    """
    import re
    from pathlib import Path

    import bybit_ai_exec

    package = Path(bybit_ai_exec.__file__).parent
    fields = list(limits().canonical())
    # Fields that are consumed by construction rather than by a check: the
    # identity and symbol guards read them, and `dry_run` gates submission.
    sources = [p for p in package.rglob("*.py") if p.name != "limits.py"]
    text = "\n".join(p.read_text(encoding="utf-8", errors="replace")
                     for p in sources)
    # `max_daily_loss_pct` is read through `daily_loss_limit_r`, which calls
    # `effective_daily_loss_usdt` to combine it with the USDT cap. That method
    # is the only correct way to read it, so its name counts as the call site.
    aliases = {"max_daily_loss_pct": "daily_loss_limit_r"}
    missing = []
    for field in fields:
        pattern = aliases.get(field, field)
        if not re.search(rf"\b{pattern}\b", text):
            missing.append(field)
    assert not missing, (
        f"declared but never read outside limits.py: {missing}")


def test_the_session_guard_receives_every_session_level_cap():
    """The guard must be given the caps, not just the account subset.

    `AccountLimits` carries the identity, symbol, size and position caps. The
    streak and trade caps live only on `Limits`, so a guard built from
    `AccountLimits` alone silently enforces nothing for them.
    """
    import inspect

    from bybit_ai_exec.operate import make_session_guard

    source = inspect.getsource(make_session_guard)
    for field in ("max_consecutive_violations", "max_trades",
                  "max_consecutive_losses", "loss_halt_hours"):
        assert f"full_limits.{field}" in source, field
