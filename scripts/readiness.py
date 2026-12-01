"""The readiness harness: prove R1, R2 and R3 against real bars.

Source: the "ready to trade, not backtest" sign-off criteria. The three
requirements are operational, not statistical:

- **R1** — 10 sessions, each with zero faults and at least one recorded
  decision. This proves the lifecycle runs end to end without an infrastructure
  error masquerading as a quiet market.
- **R2** — at least 20 tickets, each stamped with the frozen spec hash. This
  proves the ticket path is reachable and that every ticket is attributable to
  the exact rules that produced it.
- **R3** — the journal reconciles: every decision recorded, every ticket
  alerted, every session closed. This proves the record is trustworthy.

What this harness deliberately does **not** do is claim the strategy is
profitable. A run that produces zero tickets and ten fault-free sessions is a
*pass* for R1 and a *fail* for R2, and the report says so rather than hiding it.

Usage:
    python scripts/readiness.py --bars data/BTCUSDT_15m_bars.csv
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bybit_ai_exec.operate import (  # noqa: E402
    AccountState,
    OperateError,
    run_session,
)
from bybit_ai_exec.scan import Decision, ScanStore  # noqa: E402
from bybit_ai_exec.session import SessionStore  # noqa: E402
from bybit_ai_exec.spec import load_pinned  # noqa: E402

DEFAULT_SPEC = ROOT / "specs" / "orf-btcusdt-m15-v1.json"
DEFAULT_BARS = ROOT / "data" / "BTCUSDT_15m_bars.csv"
R1_SESSIONS = 10
R2_TICKETS = 20


@dataclass
class ReadinessReport:
    sessions_run: int = 0
    qualified_sessions: int = 0
    total_decisions: int = 0
    total_tickets: int = 0
    total_faults: int = 0
    tickets_with_spec_hash: int = 0
    sessions_closed: int = 0
    decisions_recorded: int = 0
    alerts_recorded: int = 0
    failures: list = field(default_factory=list)
    fault_details: list = field(default_factory=list)

    @property
    def r1(self):
        return (self.qualified_sessions >= R1_SESSIONS
                and self.total_faults == 0)

    @property
    def r2(self):
        return (self.total_tickets >= R2_TICKETS
                and self.tickets_with_spec_hash == self.total_tickets)

    @property
    def r3(self):
        return (self.sessions_closed == self.sessions_run
                and self.decisions_recorded == self.total_decisions
                and self.alerts_recorded == self.total_tickets)

    @property
    def ready(self):
        return self.r1 and self.r2 and self.r3


def _fresh_db(path):
    """Require a fresh database path; never remove an existing journal."""
    path = Path(path)
    if path.exists():
        raise FileExistsError(
            f"refusing to overwrite existing database: {path}; choose a new --db path")
    return path


def run(*, spec_path, bars_path, db_path, sessions=R1_SESSIONS,
        cycles=1, risk_frac=Decimal("0.005"), equity=Decimal("10000"),
        now=None, interval_minutes=15, start_utc=None):
    """Run `sessions` sessions and measure R1/R2/R3.

    Each session walks its clock forward one bar per cycle, which is what a
    live session does. A session that evaluated a single frozen instant would
    record one decision and could never produce the ticket volume R2 needs, so
    the clock advance is part of the measurement rather than a convenience.

    The bar source is the same file throughout, which is what makes the run
    reproducible: the same start instant and the same file give the same
    decisions.
    """
    spec, pinned_sha256 = load_pinned(spec_path)
    db_path = _fresh_db(db_path)
    account = AccountState(equity=equity)

    base = start_utc or now or datetime(2026, 1, 5, 7, 0, tzinfo=timezone.utc)
    step = timedelta(minutes=interval_minutes)
    report = ReadinessReport()

    for index in range(sessions):
        # Each session starts one bar later than the last, so the sessions are
        # distinct and the fault-free streak can advance.
        session_start = base + step * index
        clock = _advancing_clock(session_start, step)
        try:
            result = run_session(
                spec_path=spec_path, pinned_sha256=pinned_sha256,
                bars_path=bars_path, db_path=db_path, account=account,
                risk_frac=risk_frac, cycles=cycles, now=clock,
                interval_minutes=interval_minutes)
        except OperateError as exc:
            report.failures.append(f"session {index}: {exc}")
            report.sessions_run += 1
            continue

        report.sessions_run += 1
        report.total_decisions += result.decisions
        report.total_faults += result.fault_count
        if result.qualified:
            report.qualified_sessions += 1
        else:
            report.failures.append(
                f"session {index}: not qualified ({result.qualification_reason})")
        for event in result.faults:
            report.fault_details.append(
                f"session {index}: {event.category.value} — {event.detail}")

    # R2 and R3 are read back from the database, not from the in-memory
    # report. A harness that trusts its own counters cannot detect a store that
    # silently dropped a row.
    scans = ScanStore(db_path)
    sessions_store = SessionStore(db_path)
    for session_id in _session_ids(db_path):
        records = scans.decisions(session_id)
        report.decisions_recorded += len(records)
        for record in records:
            if record["decision"] == Decision.TICKET.value:
                report.total_tickets += 1
                if record["spec_sha256"] == spec.sha256:
                    report.tickets_with_spec_hash += 1
        stored = sessions_store.get_session(session_id)
        if stored is not None and stored.get("ended_utc"):
            report.sessions_closed += 1

    report.alerts_recorded = _count_alerts(db_path)
    return report, spec


def _advancing_clock(start, step):
    """A clock that returns `start`, then `start + step`, and so on.

    The runner calls `now()` several times per cycle (to classify the window,
    to stamp the decision, to close the session). Returning a new value on
    every call would make one cycle span several bars, so the value only
    advances when the caller asks for the next cycle explicitly.
    """
    state = {"moment": start}

    def _now():
        return state["moment"]

    def _advance():
        state["moment"] = state["moment"] + step

    _now.advance = _advance
    return _now


def _session_ids(db_path):
    import sqlite3
    with sqlite3.connect(str(db_path)) as db:
        rows = db.execute("SELECT session_id FROM sessions ORDER BY started_utc"
                          ).fetchall()
    return [row[0] for row in rows]


def _count_alerts(db_path):
    import sqlite3
    with sqlite3.connect(str(db_path)) as db:
        try:
            row = db.execute("SELECT COUNT(*) FROM alerts").fetchone()
        except sqlite3.OperationalError:
            return 0
    return int(row[0]) if row else 0


def render(report, spec, *, spec_path, bars_path):
    def mark(ok):
        return "PASS" if ok else "FAIL"

    lines = [
        "# Readiness report",
        "",
        f"Spec: `{Path(spec_path).name}` (sha256 `{spec.sha256[:16]}…`)",
        f"Bars: `{Path(bars_path).name}`",
        "",
        "This is an **operational** sign-off, not a profitability claim. It asks",
        "whether the lifecycle runs end to end with a trustworthy record, not",
        "whether the rule makes money.",
        "",
        "This run replays historical CSV bars with a simulated clock. It is an",
        "integration check and does not count as ten independent live sessions.",
        "",
        "| Requirement | Target | Measured | Verdict |",
        "|---|---|---|---|",
        f"| R1 fault-free covered sessions | {R1_SESSIONS} | "
        f"{report.qualified_sessions} | {mark(report.r1)} |",
        f"| R1 total faults | 0 | {report.total_faults} | "
        f"{mark(report.total_faults == 0)} |",
        f"| R2 tickets | {R2_TICKETS} | {report.total_tickets} | "
        f"{mark(report.r2)} |",
        f"| R2 tickets pinned to spec hash | all | "
        f"{report.tickets_with_spec_hash}/{report.total_tickets} | "
        f"{mark(report.tickets_with_spec_hash == report.total_tickets)} |",
        f"| R3 sessions closed | {report.sessions_run} | "
        f"{report.sessions_closed} | {mark(report.r3)} |",
        f"| R3 decisions recorded | {report.total_decisions} | "
        f"{report.decisions_recorded} | "
        f"{mark(report.decisions_recorded == report.total_decisions)} |",
        f"| R3 alerts recorded | {report.total_tickets} | "
        f"{report.alerts_recorded} | "
        f"{mark(report.alerts_recorded == report.total_tickets)} |",
        "",
        f"**Overall: {mark(report.ready)}.**",
        "",
    ]
    if report.fault_details:
        lines += ["## Faults", ""]
        lines += [f"- {item}" for item in report.fault_details]
        lines.append("")
    if report.failures:
        lines += ["## Failures", ""]
        lines += [f"- {item}" for item in report.failures]
        lines.append("")
    if not report.r2:
        lines += [
            "## Why R2 did not pass",
            "",
            "R2 needs 20 tickets. A ticket is only produced when a candidate",
            "clears the pinned stop floor, the cost gate and the exposure cap,",
            "so a low ticket count is a *rule* result, not a wiring fault. The",
            "distinction matters: R1 passing while R2 fails means the system is",
            "operationally sound and the strategy is simply not offering trades.",
            "",
        ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", default=str(DEFAULT_SPEC))
    parser.add_argument("--bars", default=str(DEFAULT_BARS))
    parser.add_argument("--db", default=str(ROOT / "var" / "readiness.db"))
    parser.add_argument("--sessions", type=int, default=R1_SESSIONS)
    parser.add_argument("--cycles", type=int, default=1)
    parser.add_argument("--interval-minutes", type=int, default=15)
    parser.add_argument("--out",
                        default=str(ROOT / "docs" / "evidence" / "READINESS.generated.md"))
    args = parser.parse_args()
    Path(args.db).parent.mkdir(parents=True, exist_ok=True)

    report, spec = run(spec_path=args.spec, bars_path=args.bars,
                       db_path=args.db, sessions=args.sessions,
                       cycles=args.cycles,
                       interval_minutes=args.interval_minutes)
    text = render(report, spec, spec_path=args.spec, bars_path=args.bars)
    print(text)
    Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0 if report.ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
