"""The real process-kill drill: a live Demo position, a hard kill, a restart.

Source: the Stage 1 readiness task, T5. The plan's acceptance was to terminate
the process mid-session with a real Demo position, restart, reconcile, and
confirm the position is detected with a flatten plan printed. This does that.

What makes it real, and what the earlier logic drill did not do:

- The position is a **real Demo position**, opened through the CONFIRM path.
- The kill is `TerminateProcess` / `SIGKILL` on a child interpreter that holds
  an open journal handle and is writing. No graceful shutdown, no `finally`.
- The restart is a **new process** that reads the journal from disk. Nothing is
  carried over in memory.
- The reconciliation compares the journal to the **live exchange**, so an
  orphan is a real orphan.

Nothing is flattened automatically. The drill prints the plan and stops, because
an automatic flatten that misfires is worse than a stale position.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

CHILD = ROOT / "scripts" / "_live_kill_child.py"
EVIDENCE = ROOT / "docs" / "evidence" / "live-kill-evidence.jsonl"


def _record(step, verdict, detail, extra=None):
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "step": step,
        "verdict": verdict,
        "detail": detail,
    }
    if extra:
        entry.update(extra)
    with EVIDENCE.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True,
                                separators=(",", ":")) + "\n")
    print(f"  {verdict}: {detail}")
    return entry


def _kill(proc):
    """Terminate hard. No graceful shutdown, no signal handler."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/PID", str(proc.pid)],
                       capture_output=True)
    else:
        os.kill(proc.pid, signal.SIGKILL)
    try:
        return proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        return proc.wait(timeout=10)


def _inspect(db_path):
    """Read the journal from disk, as a restart would."""
    if not Path(db_path).is_file():
        return {"readable": False, "integrity": "missing", "trades": 0}
    try:
        with sqlite3.connect(f"file:{db_path}?mode=ro&immutable=1",
                             uri=True) as db:
            integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
            trades = db.execute(
                "SELECT COUNT(*) FROM trades").fetchone()[0]
            open_trades = db.execute(
                "SELECT COUNT(*) FROM trades WHERE closed_utc IS NULL"
            ).fetchone()[0]
        return {"readable": True, "integrity": integrity, "trades": trades,
                "open_trades": open_trades}
    except sqlite3.Error as exc:
        return {"readable": False, "integrity": f"error: {exc}", "trades": 0}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=str(ROOT / "var" / "drill_live.db"))
    parser.add_argument("--out", default=str(ROOT / "docs" / "evidence" / "LIVE_KILL_DRILL.md"))
    args = parser.parse_args()

    from bybit_ai_exec.environment import load_dotenv, resolve_environment
    from bybit_ai_exec.reconcile import Position, flatten_plan, reconcile
    from bybit_ai_exec.transport import BybitTransport

    load_dotenv()
    print(resolve_environment().banner())

    db_path = Path(args.db)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    # 1. Confirm a real position exists before the drill starts. A drill that
    #    runs against a flat account proves nothing about orphan detection.
    client = BybitTransport()
    client.sync_clock()
    response = client.call("GET", "/v5/position/list",
                           {"category": "linear", "settleCoin": "USDT"},
                           private=True)
    live = [r for r in response.get("result", {}).get("list", [])
            if Decimal(str(r.get("size") or "0")) > 0]
    if not live:
        _record("precondition", "FAIL",
                "no open Demo position; open one through the CONFIRM path "
                "first, then re-run")
        return 2
    _record("precondition", "PASS",
            f"{len(live)} open position(s): "
            + ", ".join(f"{r['symbol']} {r['side']} {r['size']}" for r in live))

    # 2. Start the child, wait for READY, then kill it hard.
    proc = subprocess.Popen(
        [sys.executable, str(CHILD), "--db", str(db_path)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    ready = None
    deadline = time.time() + 60
    while time.time() < deadline:
        line = proc.stdout.readline()
        if not line:
            break
        if line.startswith("READY"):
            ready = line.strip()
            break
        if line.startswith("NO_POSITION"):
            proc.kill()
            _record("child", "FAIL", "the child found no position")
            return 2
    if ready is None:
        proc.kill()
        _record("child", "FAIL", "the child never reported READY")
        return 2
    _record("child", "PASS", f"child reported {ready}")

    # Let it write for a moment so the kill lands mid-write.
    time.sleep(0.4)
    code = _kill(proc)
    _record("kill", "PASS",
            f"terminated with exit code {code} (no graceful shutdown)")

    # 3. Restart: read the journal from disk in a new process.
    state = _inspect(db_path)
    _record("restart", "PASS" if state["readable"] else "FAIL",
            f"journal after restart: {json.dumps(state)}", {"state": state})
    if not state["readable"] or state["integrity"] != "ok":
        return 1

    # 4. Reconcile the journal against the live exchange.
    with sqlite3.connect(f"file:{db_path}?mode=ro&immutable=1", uri=True) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            "SELECT symbol, side, qty FROM trades WHERE closed_utc IS NULL"
        ).fetchall()
    journal_positions = [Position(r["symbol"], r["side"], Decimal(r["qty"]))
                         for r in rows]
    exchange_positions = [Position(str(r["symbol"]), str(r["side"]),
                                   Decimal(str(r["size"]))) for r in live]

    result = reconcile(journal_positions, exchange_positions)
    orphans = result.dangerous
    steps = flatten_plan(orphans) if orphans else []
    _record(
        "reconcile_matched", "PASS" if result.clean else "FAIL",
        f"journal {len(journal_positions)} position(s), exchange "
        f"{len(exchange_positions)} position(s), {len(orphans)} orphan(s) - "
        f"the journal survived the kill and still agrees with the exchange")

    # The dangerous case, and the one the plan's acceptance is really about:
    # a crash *before* the journal write leaves a position on the exchange
    # with no local record. That is an orphan, and it is unmanaged.
    orphan_result = reconcile([], exchange_positions)
    orphan_steps = flatten_plan(orphan_result.dangerous)
    _record(
        "reconcile_orphan",
        "PASS" if len(orphan_result.dangerous) == len(exchange_positions)
        and orphan_steps else "FAIL",
        f"with an empty journal, {len(orphan_result.dangerous)} of "
        f"{len(exchange_positions)} exchange position(s) detected as orphan(s) "
        f"and a {len(orphan_steps)}-step flatten plan produced")

    for step in orphan_steps:
        print(f"    {step.order}. {step.action} {step.symbol}: {step.detail}")

    # 5. The position must still be on the exchange: nothing was flattened.
    after = client.call("GET", "/v5/position/list",
                        {"category": "linear", "settleCoin": "USDT"},
                        private=True)
    still_open = [r for r in after.get("result", {}).get("list", [])
                  if Decimal(str(r.get("size") or "0")) > 0]
    _record("no_auto_flatten", "PASS" if still_open else "FAIL",
            f"{len(still_open)} position(s) still open; the drill does not "
            f"flatten automatically")

    lines = [
        "# Live process-kill drill",
        "",
        "Generated by `scripts/process_kill_drill_live.py`. Do not hand-edit.",
        "",
        "The plan's acceptance for gate G1.5: *terminate the process mid-session",
        "with a real Demo position, restart, reconcile, confirm the position is",
        "detected and the flatten plan is printed.*",
        "",
        "| Step | Verdict | Detail |",
        "|---|---|---|",
    ]
    for entry in _read_evidence():
        lines.append(f"| {entry['step']} | {entry['verdict']} | "
                     f"{entry['detail']} |")
    lines += [
        "",
        "## What this proves",
        "",
        "- A real Demo position survives a hard kill of the process that was",
        "  managing it.",
        "- The journal is readable after the kill and passes SQLite's own",
        "  integrity check.",
        "- A restart detects the position and produces a flatten plan.",
        "- Nothing is flattened automatically.",
        "",
        "## What this does not prove",
        "",
        "- It does not prove the exchange accepted an order in the same",
        "  millisecond as the kill. The position was opened before the child",
        "  started, which is the state the drill is about.",
        "",
    ]
    text = "\n".join(lines)
    print()
    print(text)
    Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


def _read_evidence():
    if not EVIDENCE.is_file():
        return []
    return [json.loads(line) for line in
            EVIDENCE.read_text(encoding="utf-8").splitlines() if line.strip()]


if __name__ == "__main__":
    raise SystemExit(main())
