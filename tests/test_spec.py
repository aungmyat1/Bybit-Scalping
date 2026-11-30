import json
from decimal import Decimal

import pytest

from bybit_ai_exec.spec import (
    SPEC_SCHEMA_VERSION,
    SpecError,
    canonical,
    check_viability_floor,
    digest,
    load,
    load_pinned,
    save,
    validate,
    verify_pin,
)


def payload(**overrides):
    base = {
        "schema_version": SPEC_SCHEMA_VERSION,
        "spec_id": "orf-btcusdt-m15-v1",
        "strategy": "opening_range_fade",
        "category": "linear",
        "symbol": "BTCUSDT",
        "timeframe": "M15",
        "params": {"range_bars": 1, "min_rr": "2"},
        "cost": {"min_stop_frac": "0.006", "max_cost_r": "0.15",
                 "entry_is_maker": True, "exit_is_maker": True},
        "windows": ["london_open"],
    }
    base.update(overrides)
    return base


def test_a_valid_spec_loads_and_hashes():
    spec = validate(payload())
    assert spec.spec_id == "orf-btcusdt-m15-v1"
    assert len(spec.sha256) == 64
    assert spec.min_stop_frac == Decimal("0.006")


def test_the_hash_is_stable_across_key_order():
    a = payload()
    b = {k: a[k] for k in reversed(list(a))}
    assert digest(a) == digest(b)


def test_any_value_change_changes_the_hash():
    base = digest(payload())
    assert digest(payload(symbol="ETHUSDT")) != base
    changed = payload()
    changed["cost"]["min_stop_frac"] = "0.007"
    assert digest(changed) != base


def test_a_decimal_and_its_string_render_identically():
    # A Decimal must not hash differently from the string it prints as, or the
    # same spec would have two identities.
    a = payload()
    a["cost"]["min_stop_frac"] = Decimal("0.006")
    b = payload()
    b["cost"]["min_stop_frac"] = "0.006"
    assert digest(a) == digest(b)


def test_a_missing_field_is_rejected():
    bad = payload()
    del bad["strategy"]
    with pytest.raises(SpecError, match="missing required fields"):
        validate(bad)


def test_a_wrong_schema_version_is_rejected():
    with pytest.raises(SpecError, match="schema_version"):
        validate(payload(schema_version=99))


def test_an_unsupported_category_is_rejected():
    with pytest.raises(SpecError, match="category"):
        validate(payload(category="futures"))


def test_empty_windows_are_rejected():
    with pytest.raises(SpecError, match="windows"):
        validate(payload(windows=[]))


def test_a_non_positive_cost_floor_is_rejected():
    bad = payload()
    bad["cost"]["min_stop_frac"] = "0"
    with pytest.raises(SpecError, match="must be positive"):
        validate(bad)


def test_a_non_boolean_maker_flag_is_rejected():
    bad = payload()
    bad["cost"]["entry_is_maker"] = "yes"
    with pytest.raises(SpecError, match="must be a boolean"):
        validate(bad)


def test_verify_pin_accepts_a_matching_hash():
    spec = validate(payload())
    assert verify_pin(spec, spec.sha256)


def test_verify_pin_rejects_a_mutated_spec():
    spec = validate(payload())
    mutated = validate(payload(symbol="ETHUSDT"))
    with pytest.raises(SpecError, match="hash mismatch"):
        verify_pin(mutated, spec.sha256)


def test_verify_pin_rejects_an_empty_pin():
    spec = validate(payload())
    with pytest.raises(SpecError, match="pinned sha256 is required"):
        verify_pin(spec, "")


def test_save_then_load_round_trips_the_hash(tmp_path):
    spec = validate(payload())
    path = tmp_path / "spec.json"
    save(spec, path)
    assert load(path).sha256 == spec.sha256


def test_load_rejects_invalid_json(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(SpecError, match="not valid JSON"):
        load(path)


def test_viability_floor_accepts_a_sufficient_stop():
    spec = validate(payload())
    # 0.080% round-trip / 0.15 cap = 0.533%, and the spec asks for 0.6%.
    assert check_viability_floor(spec, Decimal("0.0008"))


def test_viability_floor_rejects_an_insufficient_stop():
    spec = validate(payload())
    # A 0.310% round-trip needs 2.067%, far above the spec's 0.6%.
    with pytest.raises(SpecError, match="below the"):
        check_viability_floor(spec, Decimal("0.0031"))


def test_the_shipped_spec_is_valid_and_clears_the_maker_floor():
    from bybit_ai_exec.costs import round_trip_cost
    spec = load("specs/orf-btcusdt-m15-v1.json")
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    assert check_viability_floor(spec, rt)
    assert spec.symbol == "BTCUSDT"
    assert spec.strategy == "opening_range_fade"


def test_the_shipped_spec_matches_its_committed_pin():
    spec, pinned = load_pinned("specs/orf-btcusdt-m15-v1.json")
    assert pinned == spec.sha256


def test_load_pinned_rejects_a_mismatched_pin_file(tmp_path):
    path = tmp_path / "spec.json"
    save(validate(payload()), path)
    pin = tmp_path / "spec.sha256"
    pin.write_text("0" * 64, encoding="ascii")
    with pytest.raises(SpecError, match="hash mismatch"):
        load_pinned(path)
