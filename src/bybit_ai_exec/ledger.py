"""The trial ledger: every grid cell ever run, so deflation uses the true count.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S2-1 and gate V2.

The defect this closes: the Deflated Sharpe Ratio needs the number of trials
that were actually searched. Each research script counted only its own cells, so
running three scripts and reporting the best cell from any of them understated
the trial count by the number of cells in the other two. A DSR computed from an
understated trial count is too generous, which is the direction that manufactures
a false positive.

So: one append-only ledger. Every cell any script evaluates is recorded with the
dataset id, the spec hash, the cost-model version, and the result. The DSR reads
its trial count from the ledger, not from the script's own loop.

The ledger is a JSON Lines file, append-only by convention and by the fact that
nothing here rewrites a line. It is deliberately not a database: a research
artifact that can be diffed and hashed is worth more than one that can be
updated in place.

Pure functions plus file I/O. No network, no clock beyond the recorded stamp.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path


class LedgerError(ValueError):
    """A ledger entry that cannot be trusted."""


def _d(value, field_name):
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise LedgerError(f"{field_name}: invalid numeric value") from None
    if not parsed.is_finite():
        raise LedgerError(f"{field_name}: must be finite")
    return parsed


@dataclass(frozen=True)
class Trial:
    """One evaluated parameter cell.

    `dataset_id` and `spec_sha256` are required because a result without them
    cannot be reproduced, and an unreproducible result cannot be deflated
    honestly — there is no way to tell whether two entries are the same trial.

    `sharpe_r` is the per-trade Sharpe (mean R / stdev R) and is what the
    Deflated Sharpe actually needs. `expectancy_r` alone is not a substitute:
    two candidates with the same mean R but different volatility have different
    Sharpes, so deflating on mean R would compare incomparable quantities. It is
    optional only so that older ledger lines still load; a trial without it
    cannot contribute to a deflation and `sharpes()` skips it.
    """

    dataset_id: str
    spec_sha256: str
    cost_model_version: str
    rule: str
    params: tuple
    setups: int
    expectancy_r: Decimal
    sharpe_r: Decimal | None = None
    note: str = ""

    def __post_init__(self):
        for name in ("dataset_id", "spec_sha256", "cost_model_version", "rule"):
            if not str(getattr(self, name)).strip():
                raise LedgerError(f"{name} is required")
        if int(self.setups) < 0:
            raise LedgerError("setups must not be negative")
        object.__setattr__(self, "setups", int(self.setups))
        object.__setattr__(self, "expectancy_r",
                           _d(self.expectancy_r, "expectancy_r"))
        if self.sharpe_r is not None:
            object.__setattr__(self, "sharpe_r", _d(self.sharpe_r, "sharpe_r"))
        object.__setattr__(self, "params", tuple(sorted(
            (str(k), str(v)) for k, v in dict(self.params).items())))

    def canonical(self):
        return {
            "cost_model_version": self.cost_model_version,
            "dataset_id": self.dataset_id,
            "expectancy_r": str(self.expectancy_r),
            "note": self.note,
            "params": [list(p) for p in self.params],
            "rule": self.rule,
            "setups": self.setups,
            "sharpe_r": None if self.sharpe_r is None else str(self.sharpe_r),
            "spec_sha256": self.spec_sha256,
        }

    def key(self):
        """Identity of the trial: the same rule, params, data and spec.

        Two entries with the same key are the same trial run twice, which must
        not inflate the trial count.
        """
        blob = json.dumps(
            {"dataset_id": self.dataset_id, "rule": self.rule,
             "params": [list(p) for p in self.params],
             "spec_sha256": self.spec_sha256},
            sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(blob).hexdigest()


class Ledger:
    """An append-only file of trials."""

    def __init__(self, path):
        self.path = Path(path)

    def append(self, trial):
        """Record one trial. Never rewrites an existing line."""
        if not isinstance(trial, Trial):
            raise LedgerError("append needs a Trial")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(trial.canonical(), sort_keys=True,
                                    separators=(",", ":")) + "\n")
        return trial

    def entries(self):
        """Every recorded trial, in file order."""
        if not self.path.is_file():
            return ()
        out = []
        for number, line in enumerate(
                self.path.read_text(encoding="utf-8").splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                raise LedgerError(f"line {number}: {exc}") from None
            out.append(Trial(
                dataset_id=raw["dataset_id"],
                spec_sha256=raw["spec_sha256"],
                cost_model_version=raw["cost_model_version"],
                rule=raw["rule"],
                params=tuple(tuple(p) for p in raw.get("params", ())),
                setups=raw.get("setups", 0),
                expectancy_r=raw["expectancy_r"],
                sharpe_r=raw.get("sharpe_r"),
                note=raw.get("note", ""),
            ))
        return tuple(out)

    def trial_count(self, *, dataset_id=None, rule=None):
        """Distinct trials, optionally filtered.

        Distinct by `Trial.key`, because re-running the same cell is not a new
        trial and counting it as one would make the deflation too harsh — the
        opposite error, but still an error.
        """
        seen = set()
        for trial in self.entries():
            if dataset_id is not None and trial.dataset_id != dataset_id:
                continue
            if rule is not None and trial.rule != rule:
                continue
            seen.add(trial.key())
        return len(seen)

    def expectancies(self, *, dataset_id=None, rule=None):
        """The expectancy of every distinct trial, for the dispersion estimate."""
        seen = {}
        for trial in self.entries():
            if dataset_id is not None and trial.dataset_id != dataset_id:
                continue
            if rule is not None and trial.rule != rule:
                continue
            seen.setdefault(trial.key(), trial.expectancy_r)
        return tuple(seen.values())

    def sharpes(self, *, dataset_id=None, rule=None):
        """The per-trade Sharpe of every distinct trial that recorded one.

        This is the input the Deflated Sharpe needs: the dispersion of the
        Sharpes of the trials that were searched. Trials written before
        `sharpe_r` existed are skipped rather than approximated from their
        expectancy, because a mean R is not a Sharpe.
        """
        seen = {}
        for trial in self.entries():
            if dataset_id is not None and trial.dataset_id != dataset_id:
                continue
            if rule is not None and trial.rule != rule:
                continue
            if trial.sharpe_r is None:
                continue
            seen.setdefault(trial.key(), trial.sharpe_r)
        return tuple(seen.values())

    def sha256(self):
        """Hash of the whole ledger, so a result can cite the exact trial set."""
        if not self.path.is_file():
            return None
        return hashlib.sha256(self.path.read_bytes()).hexdigest()


def dispersion(values):
    """Variance of the trial Sharpes, which the DSR needs.

    The DSR's `sr_variance` is the variance of the Sharpe ratios across trials,
    not of the returns. The ledger stores expectancy in R, which is a monotone
    transform of the per-trade Sharpe for a fixed sample, so its variance is the
    usable proxy. Returns None when there are fewer than two trials: a variance
    from one observation is not an estimate.
    """
    parsed = [_d(v, "value") for v in values]
    if len(parsed) < 2:
        return None
    mean = sum(parsed) / len(parsed)
    return sum((v - mean) ** 2 for v in parsed) / (len(parsed) - 1)
