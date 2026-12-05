"""FD-1a configuration loader.

The config is versioned JSON beside the module. Two values are deliberately
null — `sample_floor` and `n_definition` — because OD-b is open. The loader
keeps them null rather than substituting a default: substituting anything would
decide an owner question inside a loader, which is exactly the failure the card
warns about.

A missing or malformed config raises. It never falls back to a built-in.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

# v1 is the FD-1a config (OD-b/OD-c open: floor and n unset, metrics off) and
# is kept unchanged for reproducibility. v2 carries the D39 owner values and is
# the default from D39 on.
V1_CONFIG = Path(__file__).with_name("stage_config_v1.json")
V2_CONFIG = Path(__file__).with_name("stage_config_v2.json")
DEFAULT_CONFIG = V2_CONFIG


class ConfigError(ValueError):
    """The stage configuration is missing or malformed."""


@dataclass(frozen=True)
class StageConfig:
    config_id: str
    sample_floor: int | None
    n_definition: str | None
    dimensions: tuple
    atr_period: int
    funding_hours: tuple
    funding_proximity_minutes: int
    range_to_cost_min: Decimal
    cost_model_version: str
    descriptive_metrics: dict

    @property
    def floor_is_set(self):
        return self.sample_floor is not None

    @property
    def n_is_set(self):
        return self.n_definition is not None

    def as_json(self):
        """Canonical JSON for the config, so it can key a cache entry."""
        return json.dumps({
            "config_id": self.config_id,
            "sample_floor": self.sample_floor,
            "n_definition": self.n_definition,
            "dimensions": list(self.dimensions),
            "atr_period": self.atr_period,
            "funding_hours": list(self.funding_hours),
            "funding_proximity_minutes": self.funding_proximity_minutes,
            "range_to_cost_min": str(self.range_to_cost_min),
            "cost_model_version": self.cost_model_version,
            "descriptive_metrics": {
                k: v for k, v in self.descriptive_metrics.items()
                if k != "note"},
        }, sort_keys=True, separators=(",", ":"))


def _require(payload, key):
    if key not in payload:
        raise ConfigError(f"{key} is required in the stage config")
    return payload[key]


def load_config(path=None):
    """Read and validate the config. Never returns a partially-applied one."""
    path = Path(path) if path else DEFAULT_CONFIG
    if not path.is_file():
        raise ConfigError(f"stage config not found: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ConfigError(f"stage config is not valid JSON: {exc}") from None
    if not isinstance(payload, dict):
        raise ConfigError("stage config must be a JSON object")

    floor = payload.get("sample_floor")
    if floor is not None and (not isinstance(floor, int)
                              or isinstance(floor, bool) or floor < 0):
        raise ConfigError("sample_floor must be a non-negative int or null")

    n_definition = payload.get("n_definition")
    if n_definition not in (None, "trades", "setups", "bars"):
        raise ConfigError(
            "n_definition must be null, 'trades', 'setups' or 'bars'")

    dimensions = tuple(_require(payload, "dimensions"))
    if not dimensions:
        raise ConfigError("dimensions must not be empty")

    atr_period = _require(payload, "atr_period")
    if not isinstance(atr_period, int) or isinstance(atr_period, bool) \
            or atr_period <= 0:
        raise ConfigError("atr_period must be a positive int")

    funding_hours = tuple(int(h) for h in _require(payload, "funding_hours"))
    if any(not 0 <= h <= 23 for h in funding_hours):
        raise ConfigError("funding_hours must be within 0..23")

    proximity = int(_require(payload, "funding_proximity_minutes"))
    if proximity < 0:
        raise ConfigError("funding_proximity_minutes must not be negative")

    metrics = payload.get("descriptive_metrics") or {}
    if not isinstance(metrics, dict):
        raise ConfigError("descriptive_metrics must be an object")

    return StageConfig(
        config_id=str(_require(payload, "config_id")),
        sample_floor=floor,
        n_definition=n_definition,
        dimensions=dimensions,
        atr_period=atr_period,
        funding_hours=funding_hours,
        funding_proximity_minutes=proximity,
        range_to_cost_min=Decimal(str(_require(payload, "range_to_cost_min"))),
        cost_model_version=str(_require(payload, "cost_model_version")),
        descriptive_metrics=dict(metrics),
    )


def descriptive_metrics_enabled(config):
    """True only when OD-c has been answered with a yes for a given metric.

    While OD-c is open every flag is false, so no PF, WFE or Monte Carlo
    drawdown is produced and there is nothing for `gates.py` to read.
    """
    wanted = ("profit_factor", "wfe", "monte_carlo_drawdown")
    return {name: bool(config.descriptive_metrics.get(name, False))
            for name in wanted}
