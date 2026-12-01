"""Pre-registration: commit the hypothesis and the kill criteria before the run.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S2-0 and S2-2.

The defect this closes is not a bug, it is a research practice. A test whose
pass criteria are chosen after seeing the result is not a test. The plan asks for
a pre-registration template: hypothesis, exact rules, a fixed parameter grid of
at most 12 cells, kill criteria, and a spec hash committed before any run.

This module makes that mechanical. A `PreRegistration` is frozen, carries a
SHA-256 over its own canonical form, and refuses to be created with more than 12
cells. `verify` re-hashes the file and raises if it changed, so a registration
that was edited after the run is detectable.

The point is not bureaucracy. The project has already produced one result that
looked like an edge and was not (best of 36 cells, bootstrap p=0.97). A
pre-registration is the cheapest available defence against repeating that.

Pure functions plus file I/O. No network, no clock.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path


class PreRegistrationError(ValueError):
    """A registration that cannot be trusted, or that was edited."""


# The plan's cap. A larger grid makes the in-sample winner a noise winner.
MAX_CELLS = 12


def _d(value, field_name):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise PreRegistrationError(
            f"{field_name}: invalid numeric value") from None
    if not parsed.is_finite():
        raise PreRegistrationError(f"{field_name}: must be finite")
    return parsed


@dataclass(frozen=True)
class PreRegistration:
    """A hypothesis, its rules, its grid, and its kill criteria.

    Every field is required. A registration missing its kill criteria is a
    registration that cannot fail, which is the same as not having one.
    """

    candidate_id: str
    hypothesis: str
    why_the_edge_should_exist: str
    rules: str
    grid: tuple
    kill_criteria: tuple
    dataset_id: str
    spec_sha256: str
    cost_model_version: str

    def __post_init__(self):
        for name in ("candidate_id", "hypothesis", "why_the_edge_should_exist",
                     "rules", "dataset_id", "spec_sha256",
                     "cost_model_version"):
            if not str(getattr(self, name)).strip():
                raise PreRegistrationError(f"{name} is required")
        grid = tuple(tuple(sorted((str(k), str(v)) for k, v in dict(cell).items()))
                     for cell in self.grid)
        if not grid:
            raise PreRegistrationError("grid must not be empty")
        if len(grid) > MAX_CELLS:
            raise PreRegistrationError(
                f"grid has {len(grid)} cells; the cap is {MAX_CELLS}. A larger "
                f"grid makes the in-sample winner a noise winner")
        object.__setattr__(self, "grid", grid)
        criteria = tuple(str(c).strip() for c in self.kill_criteria
                         if str(c).strip())
        if not criteria:
            raise PreRegistrationError(
                "kill_criteria must not be empty: a registration that cannot "
                "fail is not a registration")
        object.__setattr__(self, "kill_criteria", criteria)

    def canonical(self):
        return {
            "candidate_id": self.candidate_id,
            "cost_model_version": self.cost_model_version,
            "dataset_id": self.dataset_id,
            "grid": [dict(cell) for cell in self.grid],
            "hypothesis": self.hypothesis,
            "kill_criteria": list(self.kill_criteria),
            "rules": self.rules,
            "spec_sha256": self.spec_sha256,
            "why_the_edge_should_exist": self.why_the_edge_should_exist,
        }

    def sha256(self):
        blob = json.dumps(self.canonical(), sort_keys=True,
                          separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(blob).hexdigest()

    def write(self, path):
        """Write the registration and its hash. The hash is the commitment."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = dict(self.canonical())
        payload["sha256"] = self.sha256()
        target.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n",
                          encoding="utf-8")
        return self.sha256()


def load(path):
    """Read a registration back, and verify its hash.

    A registration whose hash does not match its content was edited after it was
    committed, which means the pass criteria may have been chosen after the
    result was seen. That is the failure this check exists to catch.
    """
    target = Path(path)
    if not target.is_file():
        raise PreRegistrationError(f"registration not found: {path}")
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PreRegistrationError(f"{path}: {exc}") from None
    recorded = raw.pop("sha256", None)
    if not recorded:
        raise PreRegistrationError(
            f"{path} has no sha256; it was never committed")
    registration = PreRegistration(
        candidate_id=raw["candidate_id"],
        hypothesis=raw["hypothesis"],
        why_the_edge_should_exist=raw["why_the_edge_should_exist"],
        rules=raw["rules"],
        grid=tuple(tuple(cell.items()) for cell in raw["grid"]),
        kill_criteria=tuple(raw["kill_criteria"]),
        dataset_id=raw["dataset_id"],
        spec_sha256=raw["spec_sha256"],
        cost_model_version=raw["cost_model_version"],
    )
    actual = registration.sha256()
    if actual != recorded:
        raise PreRegistrationError(
            f"{path} was edited after it was committed: recorded {recorded}, "
            f"content hashes to {actual}")
    return registration


def verify(path, expected_sha256):
    """Confirm a registration still hashes to the value that was committed."""
    registration = load(path)
    if registration.sha256() != expected_sha256:
        raise PreRegistrationError(
            f"{path} hashes to {registration.sha256()}, not the committed "
            f"{expected_sha256}")
    return registration
