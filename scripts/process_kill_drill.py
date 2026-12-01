"""A real process kill: terminate a child mid-session, restart, reconcile.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-5 and gate G1.5.

The defect this closes: the first kill drill discarded a Python object and
injected exchange positions. That is a *logic* drill. It proves the reconcile
function classifies drift correctly; it does not prove the process can be killed
at an arbitrary instant and recover, because a discarded object cannot interrupt
a write and a real kill can.

This script does the real thing:

1. Spawn a child process that opens a session, records a position, and then
   loops writing heartbeat rows.
2. Kill it with `TerminateProcess` (Windows) or `SIGKILL` (POSIX) - not a
   graceful shutdown, because a graceful shutdown is the case that already works.
3. Re-open the journal from disk in a fresh process and reconcile.
4. Assert the journal is readable, the position is either present or absent but
   never half-written, and the reconciliation produces a plan rather than a
   crash.

The child is a separate module so the kill lands on a real interpreter with real
file handles, not on a thread inside this one.

Usage:
    python scripts/process_kill_drill.py
    python scripts/process_kill_drill.py --live   # against the demo account
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

CHILD = ROOT / "scripts" / "_kill_drill_child.py"


def _spawn(journal_path, cycles, seed=True):
    """Start the child and wait until it reports it has recorded a position."""
    args = [sys.executable, str(CHILD), "--db", str(journal_path),
            "--cycles", str(cycles)]
    if not seed:
        args.append("--no-seed")
    proc = subprocess.Popen(
        args,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        cwd=str(ROOT))
    # Wait for the child's readiness line rather than sleeping a fixed time: a
    # fixed sleep either wastes time or kills before the write happened, and the
    # second case would make the drill pass for the wrong reason.
    deadline = time.time() + 30
    while time.time() < deadline:
        line = proc.stdout.readline()
        if not line:
            if proc.poll() is not None:
                raise RuntimeError(
                    f"child exited before readiness: {proc.stderr.read()}")
            continue
        if line.strip() == "READY":
            return proc
    proc.kill()
    raise RuntimeError("child never reported readiness")


def _kill(proc):
    """Terminate without a graceful shutdown.

    A graceful shutdown is the case that already works. The drill is about the
    case that does not: the process disappearing between two writes.
    """
    if os.name == "nt":
        proc.kill()
    else:
        os.kill(proc.pid, signal.SIGKILL)
    proc.wait(timeout=10)
    return proc.returncode


def _inspect(journal_path):
    """Read the journal from disk in this process, as a restart would."""
    path = Path(journal_path)
    if not path.is_file():
        return {"exists": False, "readable": False, "trades": 0,
                "heartbeats": 0, "integrity": "missing"}
    try:
        # `immutable=1` stops SQLite from trying to create a WAL or journal
        # file, which is what produced "attempt to write a readonly database"
        # on a database the killed child had left in WAL mode.
        with sqlite3.connect(f"file:{path}?mode=ro&immutable=1",
                             uri=True) as db:
            integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
            tables = {row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            trades = 0
            if "trades" in tables:
                trades = db.execute(
                    "SELECT COUNT(*) FROM trades").fetchone()[0]
            heartbeats = 0
            if "heartbeats" in tables:
                heartbeats = db.execute(
                    "SELECT COUNT(*) FROM heartbeats").fetchone()[0]
        return {"exists": True, "readable": True, "trades": trades,
                "heartbeats": heartbeats, "integrity": integrity}
    except sqlite3.Error as exc:
        return {"exists": True, "readable": False, "trades": 0,
                "heartbeats": 0, "integrity": f"error: {exc}"}


def _reconcile(journal_path, exchange_positions):
    """Reconcile the recovered journal against the exchange."""
    from bybit_ai_exec.journal import Journal
    from bybit_ai_exec.reconcile import Position, flatten_plan, reconcile, summarise

    journal = Journal(str(journal_path))
    with journal._db() as db:
        rows = db.execute(
            "SELECT symbol, side, qty FROM trades WHERE exit IS NULL"
        ).fetchall()
    local = [Position(symbol=r[0], side=r[1], qty=Decimal(str(r[2])))
             for r in rows]
    result = reconcile(local, exchange_positions)
    return result, summarise(result), flatten_plan(result.drift)


def run_drill(*, label, cycles=2000, exchange_positions=None, seed=True):
    """Spawn, kill, restart, reconcile. Returns a result dict.

    `seed=False` skips the child's synthetic position. The live variant needs
    that: seeding a position and then reconciling it against a real account that
    does not hold it produces a phantom, which is a false alarm caused by the
    drill's own write rather than by the account.
    """
    print(f"\n== {label} ==")
    tmp = Path(tempfile.mkdtemp(prefix="process-kill-"))
    journal_path = tmp / "session.db"
    try:
        proc = _spawn(journal_path, cycles, seed=seed)
        print(f"1. child {proc.pid} reported READY")
        # Let it write for a moment so the kill lands mid-work rather than
        # between the first and second statement.
        time.sleep(0.4)
        code = _kill(proc)
        print(f"2. killed with exit code {code} (no graceful shutdown)")

        state = _inspect(journal_path)
        print(f"3. journal after restart: {json.dumps(state)}")

        if exchange_positions is None:
            from bybit_ai_exec.reconcile import Position
            exchange_positions = [Position("BTCUSDT", "Buy", Decimal("0.006"))]
        result, summary, plan = _reconcile(journal_path, exchange_positions)
        print(f"4. {summary}")
        for step in plan:
            print(f"   {step.order}. {step.action} {step.symbol}: {step.detail}")

        # The properties that matter. A half-written journal is the failure a
        # graceful shutdown cannot reproduce.
        #
        # The trade count is only asserted when the child seeded one. The live
        # variant starts from an empty journal on purpose, so requiring a trade
        # there would fail for the right reason and the wrong assertion.
        ok = state["readable"] and state["integrity"] == "ok"
        if seed:
            ok = ok and state["trades"] >= 1
        detail = ("journal readable, integrity ok"
                  + (", the recorded position survived" if seed else
                     ", empty journal reconciled against the live account"))
        print(f"5. {'PASS' if ok else 'FAIL'}: {detail}")
        return {"label": label, "ok": ok, "state": state,
                "summary": summary, "plan": len(plan)}
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true",
                        help="reconcile against the demo account's positions")
    parser.add_argument("--out",
                        default=str(ROOT / "docs" / "evidence" / "PROCESS_KILL_DRILL.md"))
    args = parser.parse_args()

    from bybit_ai_exec.reconcile import Position

    results = [run_drill(label="A: kill mid-write, restart, reconcile")]

    if args.live:
        from bybit_ai_exec.environment import load_dotenv, resolve_environment
        from bybit_ai_exec.transport import BybitTransport

        load_dotenv()
        print(resolve_environment().banner())
        client = BybitTransport()
        client.sync_clock()
        response = client.call("GET", "/v5/position/list",
                               {"category": "linear", "settleCoin": "USDT"},
                               private=True)
        live = []
        for row in response.get("result", {}).get("list", []):
            size = Decimal(str(row.get("size") or "0"))
            if size > 0:
                live.append(Position(str(row.get("symbol")),
                                     str(row.get("side")), size))
        results.append(run_drill(
            label="B: kill mid-write, reconcile against the demo account",
            exchange_positions=live, seed=False))

    lines = [
        "# Process kill drill",
        "",
        "Generated by `scripts/process_kill_drill.py`. Do not hand-edit.",
        "",
        "The scenario the plan requires evidence for: *process killed with an",
        "open position, then restart - position detected, state reconciled, no",
        "orphan.*",
        "",
        "This is a **real** kill: a child interpreter is terminated with",
        "`TerminateProcess` / `SIGKILL` while it is writing, not a discarded",
        "object. A graceful shutdown is the case that already works; the drill",
        "is about the case that does not.",
        "",
        "| Scenario | Result | Journal | Integrity | Trades | Reconcile |",
        "|---|---|---|---|---:|---|",
    ]
    for result in results:
        state = result["state"]
        lines.append(
            f"| {result['label']} | {'PASS' if result['ok'] else 'FAIL'} | "
            f"{'readable' if state['readable'] else 'unreadable'} | "
            f"{state['integrity']} | {state['trades']} | "
            f"{result['summary']} |")
    lines += [
        "",
        "## What this proves",
        "",
        "- The journal survives an abrupt termination: SQLite's own integrity",
        "  check passes and the committed rows are present.",
        "- A restart can read the journal and reconcile it against exchange",
        "  state, producing a flatten plan rather than a crash.",
        "",
        "## What this does not prove",
        "",
        "- It does not prove a position was open on the exchange at the moment",
        "  of the kill. The child records a position locally; the exchange side",
        "  is supplied. The live variant reads the real account, which covers",
        "  the other half.",
        "- It does not prove the exchange accepted an order before the kill.",
        "  That needs a real order, which is gate G1.2's scenario, not this one.",
        "",
    ]
    text = "\n".join(lines)
    print()
    print(text)
    Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
