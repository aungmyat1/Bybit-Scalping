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

    `data_sha256` is the content hash of the bars the trial ran on (T-E1). It is
    optional for the same reason: rows written before it existed still load. A
    trial without it is identified by `dataset_id` alone, which is a file stem
    and therefore cannot tell a refreshed CSV from the original. New rows should
    always carry it.
    """

    dataset_id: str
    spec_sha256: str
    cost_model_version: str
    rule: str
    params: tuple
    setups: int
    expectancy_r: Decimal
    sharpe_r: Decimal | None = None
    data_sha256: str | None = None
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
        if self.data_sha256 is not None:
            # Canonical form only. Accepting uppercase and lowercasing it would
            # make two spellings of the same digest produce the same key, which
            # is fine, but it would also silently accept a value the writer did
            # not mean. Refusing is the fail-closed direction.
            digest = str(self.data_sha256).strip()
            if len(digest) != 64 or any(c not in "0123456789abcdef"
                                        for c in digest):
                raise LedgerError(
                    "data_sha256 must be a 64-character lowercase hex digest")
            object.__setattr__(self, "data_sha256", digest)
        object.__setattr__(self, "params", tuple(sorted(
            (str(k), str(v)) for k, v in dict(self.params).items())))

    def canonical(self):
        return {
            "cost_model_version": self.cost_model_version,
            "data_sha256": self.data_sha256,
            "dataset_id": self.dataset_id,
            "expectancy_r": str(self.expectancy_r),
            "note": self.note,
            "params": [list(p) for p in self.params],
            "rule": self.rule,
            "setups": self.setups,
            "sharpe_r": None if self.sharpe_r is None else str(self.sharpe_r),
            "spec_sha256": self.spec_sha256,
        }

    def legacy_key(self):
        """The identity used before T-E1: rule, params, spec and file stem.

        Kept verbatim so the 49 distinct trials already in the ledger keep the
        identity they were recorded under. Recomputing them with a new formula
        would renumber the whole history, which is the defect the Checker found
        in the first attempt at T-E1.
        """
        blob = json.dumps(
            {"dataset_id": self.dataset_id, "rule": self.rule,
             "params": [list(p) for p in self.params],
             "spec_sha256": self.spec_sha256},
            sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(blob).hexdigest()

    def content_key(self):
        """The T-E1 identity: rule, params, spec, cost model and data content.

        This is what a *new* row is identified by. It differs from
        `legacy_key()` in two ways, both deliberate:

        - `cost_model_version`. A rerun under `costs-v2` is a different trial
          from the same rule under `costs-v1`; without it the second run was
          folded into the first and its Sharpe discarded.
        - `data_sha256`, the content hash of the bars. `dataset_id` is a file
          stem, so a refreshed CSV with the same name was the same "dataset"
          even when every bar had changed.

        `dataset_id` is deliberately **not** part of this key. The Checker's
        third finding was that a renamed copy of identical data stayed a
        distinct trial; a content identity must not depend on the file name.
        """
        blob = json.dumps(
            {"cost_model_version": self.cost_model_version,
             "data_sha256": self.data_sha256,
             "params": [list(p) for p in self.params],
             "rule": self.rule,
             "spec_sha256": self.spec_sha256},
            sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(blob).hexdigest()

    def key(self):
        """The identity this row is counted under.

        A row written before T-E1 has no `data_sha256`, so it is counted under
        `legacy_key()`. A row written after it is counted under
        `content_key()`. That split is what keeps a replay from inflating the
        count: see `Ledger.trial_count()` for how the two are reconciled.
        """
        if self.data_sha256 is None:
            return self.legacy_key()
        return self.content_key()


class Ledger:
    """An append-only file of trials."""

    def __init__(self, path):
        self.path = Path(path)
        self._alias_cache = None
        self._target_cache = None
        self._provenance_cache = None

    def append(self, trial):
        """Record one trial. Never rewrites an existing line."""
        if not isinstance(trial, Trial):
            raise LedgerError("append needs a Trial")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(trial.canonical(), sort_keys=True,
                                    separators=(",", ":")) + "\n")
        self._alias_cache = None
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
                data_sha256=raw.get("data_sha256"),
                note=raw.get("note", ""),
            ))
        return tuple(out)

    def trial_count(self, *, dataset_id=None, rule=None):
        """Distinct trials, optionally filtered.

        Distinct by identity (see `identity_of`), because re-running the same
        cell is not a new trial and counting it as one would make the deflation
        too harsh — the opposite error, but still an error.

        **Replay reconciliation (Checker findings 2 and 5).** A row written
        before T-E1 is counted under `legacy_key()`; the same trial replayed
        after T-E1 is counted under `content_key()`. Counting both would raise
        the trend population from 29 to 56, which is inflation, not a new
        search.

        They are reconciled **only** by an explicit provenance record that
        names, for a legacy key, the data hash and cost model that row was
        produced under. The file stem is never consulted: a file name is not
        evidence of what the bytes were. A legacy key with no record is
        unproven, stays at its own identity, and is listed by
        `unproven_legacy_keys()` so the increase is stated rather than hidden.

        Round 3's check 5 failed because resolution needed the content row to
        already exist in `entries()`, so the *first* replay appended a redundant
        row. `identity_of` now resolves a pending trial through the records
        alone, which is what makes the caller-side skip work on the first run.
        """
        seen = set()
        for trial in self.entries():
            if dataset_id is not None and trial.dataset_id != dataset_id:
                continue
            if rule is not None and trial.rule != rule:
                continue
            seen.add(self.identity_of(trial))
        return len(seen)

    def _replay_aliases(self):
        """Map a content-keyed row to the legacy identity it provably replays.

        **No inference from the file stem.** An earlier version of this method
        matched a content row to a legacy row when they agreed on rule, params,
        spec and dataset stem. The Checker rejected that, correctly: the stem is
        a file name, and a file name is not evidence of what the bytes were. Two
        different datasets can share a stem, and a refreshed CSV keeps its name.

        The only accepted evidence is an explicit provenance record in
        `docs/evidence/trial_provenance.jsonl`, which states for a given
        `legacy_key` the `data_sha256` and `cost_model_version` that row was
        produced under, and names the file or commit that proves it. A content
        row aliases a legacy row only when **both** of those fields match the
        record. Different data or different costs is a different trial.

        A legacy key with no record is *unproven*: it is counted under its own
        identity and never aliased. `unproven_legacy_keys()` lists them, so the
        report can state the exact increase rather than hide it.

        Returns a dict from `content_key()` to `legacy_key()`.
        """
        return self._alias_map(self.provenance())

    def provenance_targets(self):
        """`{(data_sha256, cost_model_version): legacy_key}` from the records.

        **The pre-append resolver (Checker round 3, check 5).** A caller that is
        about to append a *pending* content trial — a trial that is not in
        `entries()` yet — cannot be aliased by `_replay_aliases()`, which walks
        the recorded rows. It needs the alias to exist *before* the first append,
        or the replay adds a redundant row and only the following run notices.

        The record already names the evidence: the content hash and the cost
        model it was produced under, and the legacy key that produced them. This
        turns those into a direct lookup, so resolution does not depend on which
        rows happen to be present. The record's `dataset_id` is what the legacy
        key was computed from, so no stem of the incoming trial is consulted.
        """
        targets = {}
        for legacy_key, record in self.provenance().items():
            identity = (record["data_sha256"], record["cost_model_version"])
            # Two records claiming the same content and cost for different
            # legacy keys is ambiguous evidence. Refusing to resolve is the
            # fail-closed direction: the count stays the honest larger number.
            if identity in targets and targets[identity] != legacy_key:
                targets[identity] = None
                continue
            targets.setdefault(identity, legacy_key)
        return {k: v for k, v in targets.items() if v is not None}

    def _alias_map(self, records):
        """`{content_key: legacy_key}` for rows that are already recorded."""
        if not records:
            return {}
        aliases = {}
        for trial in self.entries():
            if trial.data_sha256 is None:
                continue
            identity = (trial.data_sha256, trial.cost_model_version)
            legacy_key = self.provenance_targets().get(identity)
            if legacy_key is None:
                continue
            # The probe rebuilds the legacy key from the *record's* dataset_id,
            # not the content row's. The content row's name is not evidence: a
            # renamed copy of identical data must still alias, which is the
            # whole point of a content identity.
            probe = Trial(
                dataset_id=records[legacy_key].get("dataset_id",
                                                   trial.dataset_id),
                spec_sha256=trial.spec_sha256,
                cost_model_version=trial.cost_model_version,
                rule=trial.rule, params=trial.params,
                setups=trial.setups, expectancy_r=trial.expectancy_r,
                sharpe_r=trial.sharpe_r, data_sha256=None,
                note=trial.note)
            if probe.legacy_key() == legacy_key:
                aliases[trial.content_key()] = legacy_key
        return aliases

    def provenance(self):
        """The provenance records, keyed by `legacy_key`.

        Read from `docs/evidence/trial_provenance.jsonl` beside the ledger. A
        missing file means no legacy key is proven, which is the safe default:
        nothing aliases, and the count is the honest larger number.
        """
        if self._provenance_cache is not None:
            return self._provenance_cache
        path = self.path.parent / "trial_provenance.jsonl"
        records = {}
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                key = record.get("legacy_key")
                if not key or not record.get("data_sha256"):
                    continue
                if not record.get("dataset_id"):
                    # Without the original name the legacy key cannot be
                    # rebuilt, so the record cannot prove an alias. Skipping it
                    # is the safe direction: the count stays larger.
                    continue
                records[key] = record
        self._provenance_cache = records
        return records

    def unproven_legacy_keys(self):
        """Legacy keys with no provenance record, so the report can name them."""
        records = self.provenance()
        return tuple(sorted({t.legacy_key() for t in self.entries()
                             if t.data_sha256 is None
                             and t.legacy_key() not in records}))

    def identities(self):
        """The set of identities currently recorded, after reconciliation.

        A caller that is about to append can check this first: re-running a
        cell that is already recorded is a replay, and a replay must not add a
        row. The ledger stays append-only; this only lets a caller avoid a
        redundant append.
        """
        return {self.identity_of(trial) for trial in self.entries()}

    def identity_of(self, trial):
        """The identity a row is counted under, after replay reconciliation.

        A pending content trial — one that has not been appended yet — is
        resolved through `provenance_targets()` as well as through the recorded
        rows, so a caller can ask "would this append be redundant?" and get the
        right answer *before* the redundant row exists. That was the Checker's
        round-3 check 5 failure: resolution required the content row to already
        be in `entries()`.
        """
        if trial.data_sha256 is None:
            return trial.legacy_key()
        aliases = self._aliases()
        cached = aliases.get(trial.content_key())
        if cached is not None:
            return cached
        # `_targets()` is the record-side resolver and covers the pending case.
        # It is also used by `_alias_map()` for recorded rows, so the two agree
        # by construction rather than by coincidence.
        record = self._targets().get((trial.data_sha256,
                                      trial.cost_model_version))
        if record is not None and self._probe_matches(trial, record):
            return record
        return trial.content_key()

    def _targets(self):
        """`provenance_targets()` memoised until the next append."""
        if self._target_cache is None:
            self._target_cache = self.provenance_targets()
        return self._target_cache

    def _probe_matches(self, trial, legacy_key):
        """Rebuild `legacy_key` from the record and check it names this trial.

        The alias is only taken when the legacy key computed from the record's
        own `dataset_id`, this trial's rule, params and spec, equals the
        recorded key. That is what makes the record evidence about *this* trial
        rather than about any trial that shares a content hash.
        """
        record = self.provenance().get(legacy_key)
        if record is None:
            return False
        probe = Trial(
            dataset_id=record.get("dataset_id", trial.dataset_id),
            spec_sha256=trial.spec_sha256,
            cost_model_version=trial.cost_model_version,
            rule=trial.rule, params=trial.params, setups=trial.setups,
            expectancy_r=trial.expectancy_r, sharpe_r=trial.sharpe_r,
            data_sha256=None, note=trial.note)
        return probe.legacy_key() == legacy_key

    def _identity(self, trial):
        return self.identity_of(trial)

    def _aliases(self):
        """`_replay_aliases()` memoised until the next append."""
        if self._alias_cache is None:
            self._alias_cache = self._replay_aliases()
        return self._alias_cache

    def expectancies(self, *, dataset_id=None, rule=None):
        """The expectancy of every distinct trial, for the dispersion estimate."""
        seen = {}
        for trial in self.entries():
            if dataset_id is not None and trial.dataset_id != dataset_id:
                continue
            if rule is not None and trial.rule != rule:
                continue
            seen.setdefault(self.identity_of(trial),
                             trial.expectancy_r)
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
            seen.setdefault(self.identity_of(trial),
                             trial.sharpe_r)
        return tuple(seen.values())

    def migration_table(self):
        """Which rows predate T-E1's identity fields (report-only).

        T-E1 added `cost_model_version` and `data_sha256` to the trial key. Rows
        written before it carry neither, so their key is computed from the old
        fields and stays stable. This reports the split so a reader can see how
        much of the history is in the old form, without rewriting a single row.

        Returns a dict: `rows`, `distinct_keys`, `with_data_sha256`,
        `without_data_sha256`, and `distinct_keys_without_data_sha256`.
        """
        entries = self.entries()
        with_hash = [t for t in entries if t.data_sha256 is not None]
        without = [t for t in entries if t.data_sha256 is None]
        return {
            "rows": len(entries),
            "distinct_keys": self.trial_count(),
            "with_data_sha256": len(with_hash),
            "without_data_sha256": len(without),
            "distinct_keys_without_data_sha256": len(
                {t.key() for t in without}),
        }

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
