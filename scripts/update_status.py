"""Generate docs/STATUS.md from local project state.

Reads only local files and the journal database. Never contacts the exchange,
never reads .env, never writes anything except docs/STATUS.md.
"""
from __future__ import annotations

import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
STATUS_PATH = DOCS / "STATUS.md"

PHASES = [
    ("P0", "Baseline", ["pyproject.toml", "tests"]),
    ("P1", "Session + watch list", ["src/bybit_ai_exec/session.py"]),
    ("P2", "Scan decision record", ["src/bybit_ai_exec/scan.py"]),
    ("P3", "Cost model", ["src/bybit_ai_exec/costs.py"]),
    ("P4", "Signal generation", ["src/bybit_ai_exec/strategy"]),
    ("P5", "Alert surface", ["src/bybit_ai_exec/alert.py"]),
    ("P6", "Decision-quality report", ["src/bybit_ai_exec/report.py"]),
    ("P7", "R1 qualification run", []),
    ("P8", "Strategy viability verdict", ["docs/archive/SCALPING_REALITY.md"]),
]

# What an agent should do next, per phase. Kept here so the generated status is
# self-contained: anyone reading STATUS.md knows the next action without
# opening the plan.
NEXT_ACTION = {
    "P0": "Make the first commit and confirm `pytest tests -q` is green.",
    "P1": "Create `src/bybit_ai_exec/session.py` with Session + WatchItem "
          "dataclasses and `sessions` / `watch_items` journal tables.",
    "P2": "Create `src/bybit_ai_exec/scan.py` with a Decision enum "
          "(NO_SETUP / BLOCKED / TICKET), DecisionRecord, and a `decisions` "
          "table. One row per watched symbol per scan cycle.",
    "P3": "Cost model exists. Extend only if a setup needs funding or a new "
          "fee tier; re-verify fees against the live account tier first.",
    "P4": "Port `session_range.py` from aungmyat1/simple-smc-ag-trading-bot "
          "into `src/bybit_ai_exec/strategy/`. Freeze the rule spec first; "
          "exit gate is 20 tickets at 100% agreement.",
    "P5": "Create `src/bybit_ai_exec/alert.py`. Alert carries time, pair, "
          "entry, stop, target, expiry. An alert is not a ticket.",
    "P6": "Create `src/bybit_ai_exec/report.py`. Reads the journal only; "
          "regenerates identically from the same data.",
    "P7": "Run ten consecutive fault-free sessions against the demo feed. "
          "The readiness harness replays historical bars with a simulated "
          "clock, which is an integration check, not the objective's R1 gate. "
          "See docs/05-operations/READINESS.md.",
    "P8": "The search is closed on the evidence: six rule families measured, "
          "all negative net and all negative gross, and the flip control "
          "shows the sign is not inverted. Read docs/archive/SCALPING_REALITY.md "
          "section 11 before reopening it. A new family must be scored by the "
          "same walk-forward harness and the same cost arithmetic to count.",
}

REQUIRED_TABLES = {
    "P1": ["sessions", "watch_items"],
    "P2": ["decisions"],
}


def _run(args):
    try:
        proc = subprocess.run(
            args, cwd=str(ROOT), capture_output=True, text=True, timeout=120
        )
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, f"{type(exc).__name__}: {exc}"


def git_head():
    code, out = _run(["git", "rev-parse", "--short", "HEAD"])
    return out.strip() if code == 0 and out.strip() else "none"


def git_dirty():
    code, out = _run(["git", "status", "--porcelain"])
    return code == 0 and bool(out.strip())


def test_count():
    code, out = _run([sys.executable, "-m", "pytest", "tests", "-q", "--collect-only"])
    if code != 0:
        return "unknown"
    match = re.search(r"(\d+)\s+tests?\s+collected", out)
    if match:
        return match.group(1)
    match = re.search(r"(\d+)\s+tests?", out)
    return match.group(1) if match else "0"


def journal_path():
    return ROOT / "trades.db"


def journal_tables():
    path = journal_path()
    if not path.is_file():
        return set()
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
            rows = db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        return {row[0] for row in rows}
    except sqlite3.Error:
        return set()


def journal_count(table):
    path = journal_path()
    if not path.is_file():
        return None
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
            return int(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    except sqlite3.Error:
        return None


def phase_state(phase, paths, tables, head="none"):
    if phase == "P0":
        # P0's exit gate is a commit baseline plus a collectable suite.
        if head == "none":
            return "PARTIAL (no commit)"
        return "DONE" if all((ROOT / p).exists() for p in paths) else "MISSING"
    if phase == "P7":
        sessions = journal_count("sessions")
        if sessions is None:
            return "MISSING"
        return "DONE" if sessions >= 10 else f"PARTIAL ({sessions}/10 sessions)"
    present = [p for p in paths if (ROOT / p).exists()]
    if not present:
        return "MISSING"
    if len(present) < len(paths):
        return "PARTIAL"
    required = REQUIRED_TABLES.get(phase)
    if required:
        # The module owns its schema and creates the tables on first use, so a
        # missing live database is not a missing deliverable. Check the module
        # declares the tables instead.
        declared = _declared_tables(paths)
        if not set(required).issubset(declared):
            return "PARTIAL (tables not declared)"
    return "DONE"


def _declared_tables(paths):
    """Table names a phase's modules declare in their schema constants."""
    found = set()
    for rel in paths:
        target = ROOT / rel
        if target.is_dir():
            files = list(target.rglob("*.py"))
        elif target.suffix == ".py":
            files = [target]
        else:
            files = []
        for path in files:
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            found.update(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", text))
    return found


def last_verification():
    path = ROOT / "live-verification.jsonl"
    if not path.is_file():
        return "none"
    stamp = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    return stamp.strftime("%Y-%m-%d %H:%M UTC")


def render():
    tables = journal_tables()
    count = test_count()
    head = git_head()
    dirty = git_dirty()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    states = {p: phase_state(p, paths, tables, head) for p, _, paths in PHASES}
    current = next((p for p, _, _ in PHASES if not states[p].startswith("DONE")), None)

    lines = [
        "# Live status",
        "",
        "Generated by `scripts/update_status.py`. Do not hand-edit.",
        "",
        f"- Generated: {now}",
        f"- Git HEAD: `{head}`" + (" (dirty)" if dirty else " (clean)"),
        f"- Tests collected: {count}",
        f"- Journal: `{journal_path().name}`"
        + (f" - tables: {', '.join(sorted(tables))}" if tables else " - not created"),
        f"- Last read-only verification: {last_verification()}",
        "",
        "## Objective",
        "",
        "Make net profit on Bybit through a supervised, Demo-only AI-assisted system.",
        "The AI scans, analyses and proposes; the owner confirms every trade. Profit",
        "is claimed only for a card that passes the gates and a forward Demo test.",
        "",
        "Full text: [OBJECTIVE.md](./01-charter/OBJECTIVE.md)",
        "",
        "## Expected result",
        "",
        "| Tier | Result | Gate |",
        "|---|---|---|",
        "| R1 | Operational qualification | 10 consecutive fault-free sessions |",
        "| R2 | Signal conformance | 20 tickets per strategy, 100% rule agreement |",
        "| R3 | Decision-quality record | Complete record, reproducible from the journal |",
        "",
        "R3 is reporting, not a profit claim. A clean R1 proves the plumbing only.",
        "",
        "## Current phase",
        "",
    ]
    if current is None:
        lines += ["All phases report DONE. Verify each exit gate by hand before",
                  "claiming the objective is met.", ""]
    else:
        scope = next(s for p, s, _ in PHASES if p == current)
        lines += [
            f"**{current} — {scope}** ({states[current]})",
            "",
            f"Next action: {NEXT_ACTION[current]}",
            "",
        ]

    lines += [
        "## Phases",
        "",
        "| Phase | Scope | State |",
        "|---|---|---|",
    ]
    for phase, scope, _ in PHASES:
        lines.append(f"| {phase} | {scope} | {states[phase]} |")

    lines += [
        "",
        "## Requirements to reach the objective",
        "",
        "1. P1 session object — R1 cannot count sessions without it.",
        "2. P2 decision record — R1 requires `NO_SETUP` to be a recorded outcome.",
        "3. P3 cost model — a setup below 3x round-trip cost is noise.",
        "4. P4 one strategy — R2 needs 20 tickets at 100% agreement.",
        "5. P5 alert surface — time, pair, entry, expiry.",
        "6. P6 decision-quality report — R3 needs a reproducible record.",
        "7. P7 ten fault-free sessions — the only hard gate.",
        "",
        "P1 and P2 must land before P4. A strategy that cannot record `NO_SETUP`",
        "produces a system that looks like it works and can never prove it was",
        "watching.",
        "",
        "## Journal counts",
        "",
    ]
    if tables:
        for table in sorted(tables):
            lines.append(f"- `{table}`: {journal_count(table)}")
    else:
        lines.append("- no journal database yet")

    lines += [
        "",
        "## Notes",
        "",
        "- Phase state is derived from file presence and journal tables, not from",
        "  test outcomes. A `DONE` phase still needs its exit gate verified.",
        "- P7 counts sessions only; fault-free status is not inferred here.",
        "",
    ]
    return "\n".join(lines)


def main():
    DOCS.mkdir(parents=True, exist_ok=True)
    STATUS_PATH.write_text(render(), encoding="utf-8")
    print(f"wrote {STATUS_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
