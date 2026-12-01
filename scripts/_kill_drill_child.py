"""The child process the kill drill terminates.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-5.

This is a separate module so the kill lands on a real interpreter with real file
handles. It records a position, prints `READY`, then writes heartbeat rows in a
tight loop until it is killed. The heartbeats exist so the kill has a good chance
of landing mid-write, which is the case a graceful shutdown cannot reproduce.

It is not imported by anything. It is only ever run as a subprocess.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bybit_ai_exec.journal import Journal  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--cycles", type=int, default=2000)
    parser.add_argument("--no-seed", action="store_true",
                        help="skip the synthetic position; the live variant "
                             "reconciles against a real account")
    args = parser.parse_args()

    journal = Journal(args.db)
    if not args.no_seed:
        journal.open_trade(symbol="BTCUSDT", category="linear", side="Buy",
                           qty="0.006", entry="93000", stop="92350",
                           target="94300", risk_usd="3.90",
                           reason="process kill drill")

    with sqlite3.connect(args.db) as db:
        db.execute("CREATE TABLE IF NOT EXISTS heartbeats "
                   "(id INTEGER PRIMARY KEY, at_utc TEXT NOT NULL)")

    # The parent waits for this line rather than sleeping a fixed time: a fixed
    # sleep either wastes time or kills before the write happened, and the
    # second case would make the drill pass for the wrong reason.
    print("READY", flush=True)

    for _ in range(max(1, args.cycles)):
        with sqlite3.connect(args.db) as db:
            db.execute("INSERT INTO heartbeats (at_utc) VALUES (?)",
                       (datetime.now(timezone.utc).isoformat(),))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
