"""T-F1: DRY_RUN accepts a closed set of values and refuses everything else."""
import pytest

from bybit_ai_exec.limits import Limits, LimitsError, parse_dry_run

BASE = {
    "BYBIT_EXPECTED_DEMO_UID": "12345678",
    "ALLOWED_SYMBOLS": "BTCUSDT",
    "MAX_DAILY_LOSS_USDT": "10",
    "MAX_ORDER_USDT": "100",
    "MAX_ORDER_QTY_BTC": "0.01",
}

TRUE_VALUES = ["1", "true", "yes", "TRUE", "Yes", " true ", "\tYES\n"]
FALSE_VALUES = ["0", "false", "no", "FALSE", "No", " 0 ", " false\t"]
INVALID = ["off", "ofl", "on", "y", "n", "t", "f", "2", "-1", "ture",
           "flase", "none", "null", "dry", "False!", "0.0", "yes please"]


def load(value):
    env = dict(BASE)
    if value is not None:
        env["DRY_RUN"] = value
    return Limits.from_env(env)


@pytest.mark.parametrize("value", TRUE_VALUES)
def test_true_values_mean_dry_run(value):
    assert load(value).dry_run is True


@pytest.mark.parametrize("value", FALSE_VALUES)
def test_false_values_mean_submit(value):
    assert load(value).dry_run is False


@pytest.mark.parametrize("value", [None, "", "   "])
def test_unset_or_empty_keeps_the_dry_run_default(value):
    assert load(value).dry_run is True


@pytest.mark.parametrize("value", INVALID)
def test_any_other_value_refuses_at_load_with_a_named_reason(value):
    with pytest.raises(LimitsError, match="DRY_RUN"):
        load(value)


def test_accepted_set_is_exactly_the_closed_set():
    accepted = {"1", "true", "yes", "0", "false", "no"}
    for raw in accepted:
        parse_dry_run(raw)
    for raw in INVALID:
        assert raw.strip().lower() not in accepted
        with pytest.raises(LimitsError):
            parse_dry_run(raw)
