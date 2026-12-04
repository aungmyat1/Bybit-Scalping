"""FD-1 development guard: holdout refusal, data-class labelling, scratch ledger.

Three jobs, all fail-closed.

1. **Refuse holdout or protected data.** Stages 1-5 are development. They may
   read the development population and nothing else. A bar series or a cell
   that claims to be, or could be, the protected verification population is
   refused with `HoldoutRefusal` rather than silently scored. The refusal is
   keyed on an explicit, declared data class, never on a heuristic: a guard
   that guessed would eventually guess wrong in the direction that costs a
   non-renewable window.

   `development_bars()` is the only sanctioned entry point for a stage 1-2
   caller. It raises when the data is not declared `DEVELOPMENT`.

2. **Ledger tagging.** Every FD-1a evaluation appends **exactly one** row to a
   **scratch** ledger, never to `docs/evidence/trials.jsonl`. `ScratchLedger`
   refuses any path that resolves to the real ledger, so a caller cannot
   append to the record by passing the wrong string. Rows carry
   `note="funnel_dev"` and `["stage","<n>"]` in `params`.

3. **No clock, no network, no I/O beyond the scratch file it is given.**

FD-1a is tooling on synthetic fixtures (D34). Nothing here is a gate, a
verdict or an edge claim.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from bybit_ai_exec.ledger import Ledger, Trial

# The declared class of a population. Closed vocabulary.
DEVELOPMENT = "DEVELOPMENT"
HOLDOUT = "HOLDOUT"
PROTECTED = "PROTECTED"

REFUSED_CLASSES = (HOLDOUT, PROTECTED)

# The one file FD-1a must never write. Resolved, so a relative path, an
# absolute path or a symlink to it all compare equal.
REAL_LEDGER = "docs/evidence/trials.jsonl"

# The tag every FD-1a row carries (FUNNEL_DEV_CARD.md, Ledger).
FUNNEL_NOTE = "funnel_dev"

# The scratch ledger a fixture or a driver passes in. Not a default: a caller
# must name its scratch path, so there is no accidental write to the real file.
SCRATCH_ENV_HINT = "FD1_SCRATCH_LEDGER"


class HoldoutRefusal(RuntimeError):
    """A development stage was handed the protected population. Refuse."""


class GuardError(ValueError):
    """The guard is misconfigured: an unlabelled population, a bad stage."""


@dataclass(frozen=True)
class DataClass:
    """What a population is, and why we believe it."""

    kind: str
    reason: str = ""

    def __post_init__(self):
        if self.kind not in (DEVELOPMENT, HOLDOUT, PROTECTED):
            raise GuardError(
                f"unknown data class {self.kind!r}; expected one of "
                f"{DEVELOPMENT}, {HOLDOUT}, {PROTECTED}")

    @property
    def is_refused(self) -> bool:
        return self.kind in REFUSED_CLASSES


def development_data(reason="declared development population"):
    return DataClass(DEVELOPMENT, reason)


def holdout_data(reason="protected verification window"):
    return DataClass(HOLDOUT, reason)


def protected_data(reason="named protected population (OD-3)"):
    return DataClass(PROTECTED, reason)


def refuse_holdout(data_class):
    """Raise unless `data_class` is DEVELOPMENT.

    Accepts a `DataClass`, the bare string, or any object with a `kind`
    attribute. An object with no recognisable class is refused, because an
    unlabelled population cannot be shown to be development data and the
    fail-closed direction is to refuse.
    """
    if isinstance(data_class, DataClass):
        cls = data_class
    elif isinstance(data_class, str):
        try:
            cls = DataClass(data_class)
        except GuardError:
            raise HoldoutRefusal(
                f"{data_class!r} is not a declared data class; an undeclared "
                f"population is refused in a development stage") from None
    else:
        kind = getattr(data_class, "kind", None)
        if kind is None:
            raise HoldoutRefusal(
                "unlabelled population: a stage 1-2 caller must declare its "
                "data class, and an undeclared class is refused")
        cls = DataClass(kind, getattr(data_class, "reason", ""))
    if cls.is_refused:
        raise HoldoutRefusal(
            f"{cls.kind} data refused in a development stage"
            + (f": {cls.reason}" if cls.reason else ""))
    return cls


def development_bars(bars, data_class):
    """The only sanctioned door into stage 1-2: refuse, then hand the bars back.

    Kept as a function rather than an assertion so the refusal cannot be
    compiled out, and so a caller that reads the source sees the guard at the
    point of use rather than in a comment.
    """
    refuse_holdout(data_class)
    return bars


def scratch_path(path, root=None):
    """Resolve `path` and refuse it when it is the real ledger.

    A scratch ledger lives outside the repository, or at least outside
    `docs/evidence/`. Both cases are enforced here rather than trusted.
    """
    resolved = Path(path).resolve()
    target = (Path(root) / REAL_LEDGER).resolve() if root else None
    if target is not None and resolved == target:
        raise GuardError(
            f"scratch ledger must not be the real ledger ({REAL_LEDGER})")
    if resolved.parts[-2:] == ("evidence", "trials.jsonl"):
        raise GuardError(
            f"scratch ledger must not live beside the real ledger "
            f"({resolved}); pass a temp path")
    return resolved


class ScratchLedger:
    """One row per evaluation, into a scratch file, tagged `funnel_dev`.

    Deliberately a thin wrapper over `Ledger`: the write path, the canonical
    JSON and the identity keys are the project's, so a scratch row and a real
    row cannot drift apart. What this class adds is the refusal, the tag and
    the one-row-per-evaluation counter.
    """

    def __init__(self, path, *, root=None):
        self.path = scratch_path(path, root=root)
        self._ledger = Ledger(self.path)
        self.appended = 0

    def record(self, *, stage, dataset_id, spec_sha256, rule, params,
               setups, expectancy_r, cost_model_version="costs-v1",
               sharpe_r=None, data_sha256=None):
        """Append exactly one row for one evaluation and return it."""
        if not isinstance(stage, int) or isinstance(stage, bool) or stage < 0:
            raise GuardError("stage must be a non-negative int")
        merged = dict(params or {})
        if "stage" in merged:
            raise GuardError("params must not carry 'stage'; the tag owns it")
        merged["stage"] = str(stage)
        trial = Trial(
            dataset_id=dataset_id,
            spec_sha256=spec_sha256,
            cost_model_version=cost_model_version,
            rule=rule,
            params=tuple(merged.items()),
            setups=int(setups),
            expectancy_r=Decimal(str(expectancy_r)),
            sharpe_r=None if sharpe_r is None else Decimal(str(sharpe_r)),
            data_sha256=data_sha256,
            note=FUNNEL_NOTE,
        )
        self._ledger.append(trial)
        self.appended += 1
        return trial

    def rows(self):
        return self._ledger.entries()

    def digest(self):
        """Content hash of the scratch file, so two runs can be compared."""
        if not self.path.is_file():
            return None
        return hashlib.sha256(self.path.read_bytes()).hexdigest()

    def require_tagged(self):
        """Fail unless every row is tagged `funnel_dev` and carries a stage."""
        bad = []
        for index, entry in enumerate(self.rows()):
            if entry.note != FUNNEL_NOTE:
                bad.append((index, "note", entry.note))
            params = dict(entry.params)
            if "stage" not in params:
                bad.append((index, "stage", None))
        if bad:
            raise GuardError(f"untagged scratch rows: {bad}")
        return True
