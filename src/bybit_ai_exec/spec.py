"""Frozen strategy specification: the artifact R2 is measured against.

Source: audit finding F6 — "R2 has no frozen, versioned specification". A
mutable playbook is not evidence that 20 tickets were compared against a fixed
rule set, because the rule set could have changed between tickets.

The design is deliberately narrow:

- A spec is a JSON document with a fixed schema.
- Its identity is the SHA-256 of its canonical form, so any edit changes the
  hash. Two specs with the same hash are the same spec.
- A spec is **pinned** by recording its hash. A ticket carries the hash of the
  spec that produced it, so a conformance run can prove every ticket was judged
  against one version.
- Loading a spec whose hash does not match its pin **raises**. It never warns
  and continues, because a mutated spec silently invalidates every ticket
  already recorded against it.

Pure functions only. No clock, no network, no I/O beyond reading the file the
caller names.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

# Bumped only when the schema itself changes shape, not when a value changes.
SPEC_SCHEMA_VERSION = 1

REQUIRED_FIELDS = (
    "schema_version", "spec_id", "strategy", "category", "symbol",
    "timeframe", "params", "cost", "windows",
)


class SpecError(ValueError):
    pass


def _d(value, field):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise SpecError(f"{field}: invalid numeric value") from None
    if not parsed.is_finite():
        raise SpecError(f"{field}: must be finite")
    return parsed


def canonical(payload):
    """Canonical JSON bytes: sorted keys, no whitespace, no float drift.

    Decimals are rendered as strings so a value like 0.533 keeps its exact
    representation. Rendering as a float would make the hash depend on binary
    floating-point rounding.
    """
    def normalise(value):
        if isinstance(value, Decimal):
            return str(value)
        if isinstance(value, dict):
            return {k: normalise(v) for k, v in sorted(value.items())}
        if isinstance(value, (list, tuple)):
            return [normalise(v) for v in value]
        return value

    return json.dumps(normalise(payload), sort_keys=True,
                      separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def digest(payload):
    """SHA-256 of the canonical form, as lowercase hex."""
    return hashlib.sha256(canonical(payload)).hexdigest()


@dataclass(frozen=True)
class StrategySpec:
    """A validated, immutable strategy specification."""

    payload: dict
    sha256: str

    @property
    def spec_id(self):
        return self.payload["spec_id"]

    @property
    def strategy(self):
        return self.payload["strategy"]

    @property
    def symbol(self):
        return self.payload["symbol"]

    @property
    def category(self):
        return self.payload["category"]

    @property
    def timeframe(self):
        return self.payload["timeframe"]

    @property
    def params(self):
        return dict(self.payload["params"])

    @property
    def min_stop_frac(self):
        """The stop width this spec requires, as a fraction of price.

        Taken from the spec rather than recomputed, so a spec cannot silently
        drift from the cost model it was written against.
        """
        return _d(self.payload["cost"]["min_stop_frac"], "cost.min_stop_frac")

    @property
    def max_cost_r(self):
        return _d(self.payload["cost"]["max_cost_r"], "cost.max_cost_r")

    @property
    def entry_is_maker(self):
        return bool(self.payload["cost"]["entry_is_maker"])

    @property
    def exit_is_maker(self):
        return bool(self.payload["cost"]["exit_is_maker"])

    @property
    def windows(self):
        return list(self.payload["windows"])

    def pin(self):
        """The value to record alongside a ticket."""
        return {"spec_id": self.spec_id, "sha256": self.sha256}


def validate(payload):
    """Check the schema and return a StrategySpec. Raises on any defect."""
    if not isinstance(payload, dict):
        raise SpecError("spec must be a JSON object")
    missing = [f for f in REQUIRED_FIELDS if f not in payload]
    if missing:
        raise SpecError(f"missing required fields: {', '.join(missing)}")
    if payload["schema_version"] != SPEC_SCHEMA_VERSION:
        raise SpecError(f"schema_version must be {SPEC_SCHEMA_VERSION}, "
                        f"got {payload['schema_version']!r}")
    for field in ("spec_id", "strategy", "symbol", "category", "timeframe"):
        if not isinstance(payload[field], str) or not payload[field]:
            raise SpecError(f"{field} must be a non-empty string")
    if payload["category"] not in ("linear", "inverse", "spot"):
        raise SpecError(f"unsupported category: {payload['category']}")
    if not isinstance(payload["params"], dict):
        raise SpecError("params must be an object")
    if not isinstance(payload["windows"], list) or not payload["windows"]:
        raise SpecError("windows must be a non-empty list")

    cost = payload["cost"]
    if not isinstance(cost, dict):
        raise SpecError("cost must be an object")
    for field in ("min_stop_frac", "max_cost_r"):
        if field not in cost:
            raise SpecError(f"cost.{field} is required")
        value = _d(cost[field], f"cost.{field}")
        if value <= 0:
            raise SpecError(f"cost.{field} must be positive")
    for field in ("entry_is_maker", "exit_is_maker"):
        if field not in cost:
            raise SpecError(f"cost.{field} is required")
        if not isinstance(cost[field], bool):
            raise SpecError(f"cost.{field} must be a boolean")

    return StrategySpec(payload=payload, sha256=digest(payload))


def load(path):
    """Read and validate a spec file."""
    text = Path(path).read_text(encoding="utf-8")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SpecError(f"spec is not valid JSON: {exc}") from None
    return validate(payload)


def load_pinned(path, pin_path=None):
    """Load a spec and verify it against its separate, committed pin file.

    The default pin is adjacent to the JSON artifact with a ``.sha256`` suffix.
    A missing, malformed, or mismatched pin raises; callers cannot silently pin
    whatever spec happens to be on disk at startup.
    """
    spec = load(path)
    pin_file = Path(pin_path) if pin_path is not None else Path(path).with_suffix(
        ".sha256")
    pinned = pin_file.read_text(encoding="ascii").strip()
    if len(pinned) != 64 or any(c not in "0123456789abcdef" for c in pinned):
        raise SpecError(f"invalid SHA-256 pin in {pin_file}")
    verify_pin(spec, pinned)
    return spec, pinned


def save(spec, path):
    """Write a spec in canonical form, so the file hash equals the spec hash."""
    Path(path).write_bytes(canonical(spec.payload))


def verify_pin(spec, pinned_sha256):
    """Raise unless the spec's hash matches the pin.

    Fail-closed by design: a mismatch means the rules changed after tickets
    were recorded against them, which invalidates the conformance run rather
    than merely warning about it.
    """
    if not pinned_sha256:
        raise SpecError("a pinned sha256 is required to run a spec")
    if spec.sha256 != pinned_sha256:
        raise SpecError(
            f"spec hash mismatch: pinned {pinned_sha256[:12]}, "
            f"loaded {spec.sha256[:12]}. The rules changed after tickets were "
            f"recorded against them.")
    return True


def check_viability_floor(spec, round_trip_cost):
    """Confirm the spec's required stop matches the cost model.

    A spec that claims a stop floor the cost model does not support would let
    the runner accept setups that `finalise()` then blocks, which looks like a
    broken runner rather than a mis-specified rule set.
    """
    rt = _d(round_trip_cost, "round_trip_cost")
    if rt < 0:
        raise SpecError("round_trip_cost must be non-negative")
    required = rt / spec.max_cost_r
    if spec.min_stop_frac < required:
        raise SpecError(
            f"spec min_stop_frac {spec.min_stop_frac * 100:.3f}% is below the "
            f"{required * 100:.3f}% the cost model requires for a "
            f"{spec.max_cost_r}R cap")
    return True
