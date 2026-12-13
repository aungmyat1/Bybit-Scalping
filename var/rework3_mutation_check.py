"""Scratch shim: the canonical harness now lives in `scripts/`.

Kept so an existing `var/` invocation keeps working. The versioned copy is
`scripts/rework3_mutation_check.py`; this file only forwards to it, so the two
cannot drift.
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
runpy.run_path(str(ROOT / "scripts" / "rework3_mutation_check.py"),
               run_name="__main__")
