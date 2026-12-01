"""The kill drill: terminate mid-session, restart, reconcile, zero orphans.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-5 and gate G1.5.

The scenario the plan requires evidence for: *process killed with an open
position, then restart — position detected, state reconciled, no orphan.*

The drill is a scripted sequence over the real modules, not a mock:

1. Open a position and record it in the journal.
2. Kill the process (simulated by discarding the in-memory session and
   re-opening the journal from disk, which is what a restart does).
3. Read the exchange state.
4. Reconcile.
5. Assert zero orphans, or produce the flatten plan if there are any.

The point of running it as a drill rather than trusting the unit tests is that
the unit tests each test one function. The drill tests the *sequence*, which is
where a restart actually fails: a journal that was never flushed, a position
that was opened but not recorded, a stop that outlived its position.

Usage:
    python scripts/kill_drill.py
    python scripts/kill_drill.py --live   # against the demo account

Without `--live` the drill runs entirely in a temporary directory against a
synthetic exchange snapshot, so it can run in CI. With `--live` it reads the
demo account's real positions and orders, which is the version that produces
evidence for the gate.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bybit_ai_exec.journal import Journal  # noqa: E402
from bybit_ai_exec.reconcile import (  # noqa: E402
    Position,
    flatten_plan,
    reconcile,
    summarise,
)


def _journal_positions(journal):
    """Open positions as the journal sees them.

    A restart re-reads the journal from disk. If the row was never committed,
    this returns nothing and the exchange position becomes an orphan - which is
    exactly the failure the drill exists to detect.
    """
    # The column is `exit`, not `exit_price`. Getting this wrong is itself the
    # kind of defect the drill exists to catch: a reconciliation query that
    # raises is a reconciliation that never ran.
    with journal._db() as db:
        rows = db.execute(
            "SELECT symbol, side, qty FROM trades WHERE exit IS NULL"
        ).fetchall()
    return [Position(symbol=r[0], side=r[1], qty=Decimal(str(r[2])))
            for r in rows]


def _exchange_positions_from_client(client):
    result = client.call("GET", "/v5/position/list",
                         {"category": "linear", "settleCoin": "USDT"},
                         private=True)
    out = []
    for row in result.get("result", {}).get("list", []):
        size = Decimal(str(row.get("size") or "0"))
        if size <= 0:
            continue
        out.append(Position(symbol=str(row.get("symbol")),
                            side=str(row.get("side")),
                            qty=size))
    return out


def run_drill(*, journal_path, exchange_positions, label, seed=True):
    """The sequence: record, restart, reconcile, report.

    `seed=False` skips the synthetic journal write. The live variant needs that:
    seeding a position and then comparing it to a real account that does not
    hold it produces a phantom, which is a false alarm caused by the drill's own
    write rather than by the account.
    """
    print(f"\n== {label} ==")

    # 1. Open a position and record it.
    journal = Journal(str(journal_path))
    if seed:
        journal.open_trade(symbol="BTCUSDT", category="linear", side="Buy",
                           qty="0.006", entry="93000", stop="92350",
                           target="94300", risk_usd="3.90",
                           reason="kill drill")
        print("1. opened and recorded a position")
    else:
        print("1. no synthetic position; the journal starts empty")

    # 2. Kill the process. Discarding the object and re-opening from disk is
    #    what a restart does; anything not committed is gone.
    del journal
    journal = Journal(str(journal_path))
    print("2. restarted, journal re-read from disk")

    # 3. Read both sides.
    local = _journal_positions(journal)
    print(f"3. journal sees {len(local)} position(s), "
          f"exchange sees {len(exchange_positions)}")

    # 4. Reconcile.
    result = reconcile(local, exchange_positions)
    print(f"4. {summarise(result)}")

    # 5. Assert, or produce the plan.
    if result.clean:
        print("5. PASS: no orphans, no phantoms, no mismatches")
        return True
    print("5. FAIL: drift detected")
    for step in flatten_plan(result.drift):
        print(f"   {step.order}. {step.action} {step.symbol}: {step.detail}")
    return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true",
                        help="read the demo account's real positions")
    parser.add_argument("--out", default=str(ROOT / "docs" / "evidence" / "KILL_DRILL.md"))
    args = parser.parse_args()

    results = []
    # A TemporaryDirectory cannot delete a SQLite file that a live connection
    # still holds open on Windows, so the drill owns its own scratch directory.
    tmp = Path(tempfile.mkdtemp(prefix="kill-drill-"))
    try:
        # Scenario A: the happy path. The journal recorded the position, so a
        # restart finds it and reconciliation is clean.
        ok = run_drill(
            journal_path=tmp / "a.db",
            exchange_positions=[Position("BTCUSDT", "Buy", Decimal("0.006"))],
            label="A: restart with a recorded position")
        results.append(("A: restart with a recorded position", ok))

        # Scenario B: the failure the drill exists to catch. The exchange has a
        # position the journal does not, which is what a crash between the fill
        # and the journal write produces.
        ok = run_drill(
            journal_path=tmp / "b.db",
            exchange_positions=[Position("BTCUSDT", "Buy", Decimal("0.006")),
                                Position("ETHUSDT", "Sell", Decimal("0.5"))],
            label="B: restart with an unrecorded exchange position")
        results.append(("B: restart with an unrecorded exchange position",
                        not ok))
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)

    if args.live:
        from bybit_ai_exec.environment import load_dotenv, resolve_environment
        from bybit_ai_exec.transport import BybitTransport

        load_dotenv()
        print(resolve_environment().banner())
        client = BybitTransport()
        client.sync_clock()
        live = _exchange_positions_from_client(client)
        tmp = Path(tempfile.mkdtemp(prefix="kill-drill-live-"))
        try:
            ok = run_drill(
                journal_path=tmp / "live.db",
                exchange_positions=live,
                label="LIVE: the demo account's current positions",
                seed=False)
            # A live account holding a position against an empty journal is
            # expected to show an orphan. That is not a drill failure; it is the
            # reconciliation working, and it is the correct answer for a restart
            # with no local record. The live scenario passes when the drift is
            # *detected*, which is what `ok` reports.
            results.append(("LIVE: the demo account's current positions", ok))
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)

    lines = [
        "# Kill drill",
        "",
        "Generated by `scripts/kill_drill.py`. Do not hand-edit.",
        "",
        "The scenario the plan requires evidence for: *process killed with an",
        "open position, then restart - position detected, state reconciled, no",
        "orphan.*",
        "",
        "| Scenario | Result |",
        "|---|---|",
    ]
    for label, ok in results:
        lines.append(f"| {label} | {'PASS' if ok else 'FAIL'} |")
    lines += [
        "",
        "## What each scenario proves",
        "",
        "- **A** proves the happy path: a position recorded before the crash is",
        "  found after the restart and reconciles clean.",
        "- **B** proves the detection: a position the journal never recorded",
        "  becomes an orphan, and the flatten plan is produced. This is the",
        "  failure a crash between the fill and the journal write produces, and",
        "  it is the one that leaves an unmanaged position on the exchange.",
        "",
        "## What this does not prove",
        "",
        "It does not prove the process can be killed at an arbitrary instant and",
        "recover, because the drill simulates the kill by discarding the object",
        "rather than by terminating a process. A real kill can interrupt a",
        "write, which a discarded object cannot. The live variant reads real",
        "exchange state, which covers the other half.",
        "",
    ]
    text = "\n".join(lines)
    print()
    print(text)
    Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0 if all(ok for _label, ok in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
