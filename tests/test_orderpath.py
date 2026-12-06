"""The shared order-path checks, and the proof that every path runs them.

Source: the Stage 1 readiness task, T1. The defect: the session path enforced
the account pin, symbol allowlist, leverage cap and daily-loss cap, and the
`confirm --submit` path enforced none of them. The path that could actually
spend money was the least guarded one.

Two kinds of test here:

1. Behavioural - each check refuses what it is supposed to refuse.
2. Structural - every module that can reach `submit.submit` calls
   `order_path_checks`, and `submit` itself refuses without the inputs those
   checks need. The structural test is the one that would have caught the
   original defect, because the original defect was a missing call, not a
   wrong answer.
"""
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from bybit_ai_exec.account import AccountLimits
from bybit_ai_exec.environment import Environment
from bybit_ai_exec.guard import TradeOutcome
from bybit_ai_exec.limits import Limits
from bybit_ai_exec.orderpath import (
    OrderPathError,
    assert_demo_environment,
    order_path_checks,
)

CREATED = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def limits(**overrides):
    base = dict(
        risk_frac=Decimal("0.005"), max_open_positions=1,
        max_daily_loss_usdt=Decimal("30"),
        max_daily_loss_pct=Decimal("0.03"), max_consecutive_losses=3,
        max_consecutive_violations=2, max_trades=10,
        max_leverage=Decimal("10"), loss_halt_hours=24,
        min_stop_frac=Decimal("0.006"), max_cost_r=Decimal("0.15"),
        max_order_usdt=Decimal("1000"), max_order_qty=Decimal("0.01"),
        expected_uid="...6168", allowed_symbols=("BTCUSDT",), dry_run=True)
    base.update(overrides)
    return Limits(**base)


def environment(name="demo"):
    return Environment(name=name, base_url="https://api-demo.bybit.com",
                       auth_kind="hmac", expected_uid="...6168",
                       api_key_tail="abcd")


def checks(**overrides):
    base = dict(environment=environment(), limits=limits(),
                actual_uid="...6168", symbol="BTCUSDT",
                price=Decimal("108927"), qty=Decimal("0.001"), leverage=1,
                open_count=0, equity=Decimal("984.39"), trades=(),
                stop=Decimal("107601"))
    base.update(overrides)
    return order_path_checks(**base)


# -- the demo lock --------------------------------------------------------


def test_a_mainnet_environment_is_refused():
    """The one check that bounds the account rather than a loss."""
    with pytest.raises(OrderPathError, match="requires the demo environment"):
        assert_demo_environment(environment("mainnet"))


def test_a_demo_environment_passes():
    assert assert_demo_environment(environment()) is True


def test_an_unknown_environment_name_is_refused():
    with pytest.raises(OrderPathError, match="requires the demo environment"):
        assert_demo_environment(environment("staging"))


def test_the_checks_refuse_a_mainnet_environment():
    with pytest.raises(OrderPathError, match="requires the demo environment"):
        checks(environment=environment("mainnet"))


# -- the account pin ------------------------------------------------------


def test_a_wrong_uid_is_refused():
    with pytest.raises(OrderPathError, match="account mismatch"):
        checks(actual_uid="999999999")


def test_a_missing_uid_is_refused():
    with pytest.raises(OrderPathError, match="did not report a UID"):
        checks(actual_uid="")


# -- the symbol allowlist -------------------------------------------------


def test_a_symbol_outside_the_allowlist_is_refused():
    with pytest.raises(OrderPathError, match="not in ALLOWED_SYMBOLS"):
        checks(symbol="ETHUSDT")


def test_the_allowlist_is_case_insensitive():
    assert checks(symbol="btcusdt").allowed


# -- leverage -------------------------------------------------------------


def test_leverage_above_the_cap_is_refused():
    with pytest.raises(OrderPathError, match="exceeds MAX_LEVERAGE"):
        checks(leverage=11)


def test_leverage_at_the_cap_passes():
    assert checks(leverage=10).allowed


def test_zero_leverage_is_refused():
    with pytest.raises(OrderPathError, match="leverage must be positive"):
        checks(leverage=0)


# -- the daily loss cap ---------------------------------------------------


def _loss(r):
    return TradeOutcome(rule_violation=False, r_multiple=Decimal(str(r)),
                        closed_utc=CREATED)


def test_a_realised_loss_at_the_cap_is_refused():
    """The cap is the lower of 30 USDT and 3% of 984.39 = 29.53 USDT."""
    with pytest.raises(OrderPathError, match="daily loss cap reached"):
        checks(trades=(_loss("-30"),))


def test_a_realised_loss_below_the_cap_passes():
    assert checks(trades=(_loss("-10"),)).allowed


def test_the_percentage_cap_binds_before_the_usdt_cap():
    """On a small account 3% is less than the fixed USDT cap.

    3% of 984.39 is 29.53, so a 29.60 loss must be refused even though it is
    below the 30 USDT cap. Using the USDT cap alone would allow it.
    """
    with pytest.raises(OrderPathError, match="daily loss cap reached"):
        checks(trades=(_loss("-29.60"),))


def test_a_larger_account_makes_the_usdt_cap_bind():
    """On a 10,000 account 3% is 300, so the 30 USDT cap is the binding one."""
    with pytest.raises(OrderPathError, match="daily loss cap reached"):
        checks(equity=Decimal("10000"), trades=(_loss("-30"),))


# -- open positions and order size ---------------------------------------


def test_an_open_position_at_the_cap_is_refused():
    verdict = checks(open_count=1)
    assert not verdict.allowed
    assert "MAX_POSITIONS" in verdict.detail


def test_an_order_above_the_notional_cap_is_refused():
    verdict = checks(qty=Decimal("0.02"))
    assert not verdict.allowed
    assert "ORDER_TOO_LARGE" in verdict.detail


def test_an_order_above_the_quantity_cap_is_refused():
    verdict = checks(price=Decimal("1000"), qty=Decimal("0.02"))
    assert not verdict.allowed
    assert "QTY_TOO_LARGE" in verdict.detail


def test_a_clean_order_passes_every_check():
    verdict = checks()
    assert verdict.allowed
    names = [name for name, _ok in verdict.checks]
    assert names == ["environment", "account_pin", "symbol_allowlist",
                     "leverage", "daily_loss", "open_positions", "order_size",
                     "risk_budget"]


# -- structural: every order path runs the same checks --------------------


def test_submit_refuses_without_the_shared_check_inputs(tmp_path):
    """A path that cannot supply the inputs cannot enforce the checks.

    This is the assertion that would have caught the original defect: the
    confirm path called `submit` without an environment or a full Limits, so
    the demo lock, the pin, the allowlist and the daily cap were all skipped.
    """
    from bybit_ai_exec.journal import Journal
    from bybit_ai_exec.submit import SubmitError, submit
    from bybit_ai_exec.workflow import OrderPlan

    plan = OrderPlan(
        symbol="BTCUSDT", category="linear", side="Buy", qty="0.001",
        price="108927", stop="107601", target="111579", equity="984.39",
        leverage=1, created_utc=CREATED)
    with pytest.raises(SubmitError, match="requires the resolved environment"):
        submit(plan=plan, review_result=None, confirmation="CONFIRM",
               client=None, journal=Journal(tmp_path / "orderpath.db"),
               session_check=None, bias_check=None, setup_check=None,
               risk_check=None, final_risk_checks=(), validator=None)


def test_every_module_that_calls_submit_also_calls_the_shared_checks():
    """Scan the package: a submit call site must be in a module that imports
    the shared checks.

    A missing call is the defect, so the test looks for the call rather than
    for a behaviour. `submit.py` itself is exempt because it *is* the check.
    """
    import ast

    root = Path(__file__).resolve().parents[1] / "src" / "bybit_ai_exec"
    offenders = []
    # Parse rather than grep. `submit(` appears in prose in several docstrings
    # and comments, and a test that flags prose is a test that gets weakened
    # until it flags nothing. An AST walk sees calls and only calls.
    for path in root.glob("*.py"):
        if path.name in ("submit.py", "orderpath.py"):
            continue
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text)
        calls_submit = False
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = getattr(func, "id", None) or getattr(func, "attr", None)
            if name in ("submit", "submit_order"):
                calls_submit = True
                break
        if calls_submit and "order_path_checks" not in text:
            offenders.append(path.name)
    assert not offenders, (
        f"these modules reach submit without the shared order-path checks: "
        f"{offenders}")


def test_the_shared_checks_are_the_only_place_the_demo_lock_is_applied():
    """The demo lock must not be re-implemented at a call site.

    Two implementations of one safety check is how they drift apart. The
    transport-level isolation check is separate and stays: it catches a demo
    key against mainnet, which is a different question.
    """
    root = Path(__file__).resolve().parents[1] / "src" / "bybit_ai_exec"
    offenders = []
    for path in root.glob("*.py"):
        if path.name in ("orderpath.py", "environment.py", "transport.py"):
            continue
        text = path.read_text(encoding="utf-8")
        if "requires the demo environment" in text:
            offenders.append(path.name)
    assert not offenders, offenders


def test_the_demo_lock_runs_before_any_exchange_call():
    """The refusal must not depend on the network being reachable.

    Found live: with BYBIT_ENV=mainnet the ticket command failed at the network
    layer before reaching the demo check, so a mainnet run had already tried to
    authenticate before refusing. The lock now runs first, and this asserts the
    ordering in the source rather than only the outcome.
    """
    import inspect
    from bybit_ai_exec import cli

    source = inspect.getsource(cli._cmd_ticket)
    lock = source.index("assert_demo_environment")
    exchange = source.index("BybitTransport()")
    assert lock < exchange, (
        "the demo lock must run before the transport is constructed")


# -- the risk budget ------------------------------------------------------


def test_a_size_within_the_budget_passes():
    """0.001 BTC over a 1,326-point stop is 1.33 USDT against a 4.92 budget."""
    verdict = checks()
    assert verdict.allowed
    assert ("risk_budget", True) in verdict.checks


def test_a_size_over_the_budget_is_refused():
    """The check exists because a caller can supply its own quantity.

    `size_ticket` derives the quantity from the budget, but a caller that
    supplied one directly would never be checked against it. The quantity here
    is chosen to pass both size caps - 0.005 BTC is 544.64 USDT, inside the
    1,000 USDT and 0.01 BTC caps - while risking 6.63 USDT against a 4.92
    budget. Without this check the order would be accepted.
    """
    verdict = checks(qty=Decimal("0.005"))
    assert not verdict.allowed
    assert "RISK_BUDGET" in verdict.detail


def test_a_missing_stop_refuses_rather_than_passing():
    """A check that cannot run must refuse, not pass silently."""
    with pytest.raises(OrderPathError, match="cannot be checked without the stop"):
        checks(stop=None)


def test_a_size_exactly_on_the_budget_passes():
    """A size derived from the budget lands exactly on it.

    Decimal division then multiplication does not always round-trip, so the
    check allows one part in a million. Without that, a correctly sized order
    would be refused by a rounding error.
    """
    equity = Decimal("984.39")
    budget = equity * Decimal("0.005")
    price = Decimal("108927")
    stop = Decimal("107601")
    qty = budget / (price - stop)
    verdict = checks(equity=equity, price=price, stop=stop, qty=qty)
    assert verdict.allowed, verdict.detail


def test_a_size_meaningfully_over_the_budget_is_still_refused():
    """The tolerance must not swallow a real breach."""
    equity = Decimal("984.39")
    budget = equity * Decimal("0.005")
    price = Decimal("108927")
    stop = Decimal("107601")
    qty = (budget * Decimal("1.01")) / (price - stop)
    verdict = checks(equity=equity, price=price, stop=stop, qty=qty)
    assert not verdict.allowed
