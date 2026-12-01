"""Tests for pre-registration.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S2-0.

The property that matters: a registration cannot be edited after the run without
being detected, and it cannot be created without kill criteria. A test whose
pass criteria are chosen after seeing the result is not a test.
"""
import json

import pytest

from bybit_ai_exec.preregistration import (
    MAX_CELLS,
    PreRegistration,
    PreRegistrationError,
    load,
    verify,
)


def registration(**overrides):
    base = dict(
        candidate_id="scalping-m15-v1",
        hypothesis="a swept hourly box edge predicts a fade on M15",
        why_the_edge_should_exist=(
            "stops cluster beyond round levels, so a sweep takes liquidity "
            "and reverses"),
        rules="pierce the previous hour's high, close back inside, enter on "
              "the reclaim, stop beyond the wick, target 2R",
        grid=((("box_bars", "1"), ("target", "2")),
              (("box_bars", "2"), ("target", "2"))),
        kill_criteria=("net expectancy at or below 0 after 1.5x costs",
                       "fewer than 50% of setups clear the maker floor"),
        dataset_id="btcusdt-m15-2025-2026",
        spec_sha256="a" * 64,
        cost_model_version="costs-v1",
    )
    base.update(overrides)
    return PreRegistration(**base)


# -- construction ----------------------------------------------------------


def test_a_valid_registration_is_accepted():
    assert registration().candidate_id == "scalping-m15-v1"


@pytest.mark.parametrize("field", ["candidate_id", "hypothesis",
                                   "why_the_edge_should_exist", "rules",
                                   "dataset_id", "spec_sha256",
                                   "cost_model_version"])
def test_every_field_is_required(field):
    with pytest.raises(PreRegistrationError, match=field):
        registration(**{field: ""})


def test_an_empty_grid_is_refused():
    with pytest.raises(PreRegistrationError, match="grid"):
        registration(grid=())


def test_a_grid_above_the_cap_is_refused():
    # A larger grid makes the in-sample winner a noise winner.
    cells = tuple((("box_bars", str(i)),) for i in range(MAX_CELLS + 1))
    with pytest.raises(PreRegistrationError, match="cap is 12"):
        registration(grid=cells)


def test_a_grid_at_the_cap_is_accepted():
    cells = tuple((("box_bars", str(i)),) for i in range(MAX_CELLS))
    assert len(registration(grid=cells).grid) == MAX_CELLS


def test_a_registration_without_kill_criteria_is_refused():
    # A registration that cannot fail is not a registration.
    with pytest.raises(PreRegistrationError, match="kill_criteria"):
        registration(kill_criteria=())


def test_blank_kill_criteria_are_dropped():
    with pytest.raises(PreRegistrationError, match="kill_criteria"):
        registration(kill_criteria=("  ", ""))


# -- the hash is the commitment --------------------------------------------


def test_the_hash_is_stable():
    assert registration().sha256() == registration().sha256()


def test_the_hash_changes_when_the_hypothesis_changes():
    assert registration().sha256() != registration(
        hypothesis="something else").sha256()


def test_the_hash_changes_when_a_kill_criterion_changes():
    assert registration().sha256() != registration(
        kill_criteria=("a different criterion",)).sha256()


def test_the_hash_changes_when_the_grid_changes():
    assert registration().sha256() != registration(
        grid=((("box_bars", "3"),),)).sha256()


def test_the_hash_is_sixty_four_hex_characters():
    digest = registration().sha256()
    assert len(digest) == 64
    assert all(c in "0123456789abcdef" for c in digest)


# -- round trip and tamper detection ---------------------------------------


def test_a_registration_round_trips_through_a_file(tmp_path):
    path = tmp_path / "reg.json"
    committed = registration().write(path)
    loaded = load(path)
    assert loaded.sha256() == committed
    assert loaded.candidate_id == "scalping-m15-v1"


def test_editing_a_committed_registration_is_detected(tmp_path):
    # The failure this catches: pass criteria chosen after the result was seen.
    path = tmp_path / "reg.json"
    registration().write(path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["kill_criteria"] = ["a criterion that passes"]
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(PreRegistrationError, match="edited after it was committed"):
        load(path)


def test_a_registration_without_a_hash_is_refused(tmp_path):
    path = tmp_path / "reg.json"
    registration().write(path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw.pop("sha256")
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(PreRegistrationError, match="never committed"):
        load(path)


def test_a_missing_registration_raises(tmp_path):
    with pytest.raises(PreRegistrationError, match="not found"):
        load(tmp_path / "absent.json")


def test_verify_accepts_the_committed_hash(tmp_path):
    path = tmp_path / "reg.json"
    committed = registration().write(path)
    assert verify(path, committed).sha256() == committed


def test_verify_rejects_a_different_hash(tmp_path):
    path = tmp_path / "reg.json"
    registration().write(path)
    with pytest.raises(PreRegistrationError, match="not the committed"):
        verify(path, "b" * 64)
