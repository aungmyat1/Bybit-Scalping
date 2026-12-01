"""The child process the live kill drill terminates.

Source: the Stage 1 readiness task, T5. This is a separate module so the kill
lands on a real interpreter holding a real journal handle, not on a discarded
object.

It does three things and then loops:

1. Reads the live Demo position from the exchange.
2. Records it in the journal, so the journal and the exchange agree at the
   moment of the kill.
3. Prints `READY` and writes heartbeat rows in a tight loop until it is killed.

The heartbeats exist so the kill has a good chance of landing mid-write, which
is the case a graceful shutdown cannot reproduce. The parent waits for `READY`
rather than sleeping a fixed time: a fixed sleep either wastes time or kills
before the write happened, and the second case would make the drill pass for
the wrong reason.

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
    parser.add_argument("--cycles", type=int, default=5000)
    parser.add_argument("--symbol", default="BTCUSDT")
    args = parser.parse_args()

    from bybit_ai_exec.environment import load_dotenv
    from bybit_ai_exec.transport import BybitTransport

    load_dotenv()
    client = BybitTransport()
    client.sync_clock()

    response = client.call("GET", "/v5/position/list",
                           {"category": "linear", "settleCoin": "USDT"},
                           private=True)
    rows = [r for r in response.get("result", {}).get("list", [])
            if float(r.get("size") or 0) > 0]
    if not rows:
        print("NO_POSITION", flush=True)
        return 2

    row = rows[0]
    journal = Journal(args.db)
    journal.open_trade(
        symbol=str(row["symbol"]), category="linear", side=str(row["side"]),
        qty=str(row["size"]), entry=str(row["avgPrice"]),
        stop=str(row.get("stopLoss") or "0"),
        target=str(row.get("takeProfit") or "0"),
        risk_usd="4.92", reason="live process kill drill",
        order_link_id=f"drill-{int(datetime.now(timezone.utc).timestamp())}")

    with sqlite3.connect(args.db) as db:
        db.execute("CREATE TABLE IF NOT EXISTS heartbeats "
                   "(id INTEGER PRIMARY KEY, at_utc TEXT NOT NULL)")

    print(f"READY {row['symbol']} {row['side']} {row['size']}", flush=True)

    for _ in range(max(1, args.cycles)):
        with sqlite3.connect(args.db) as db:
            db.execute("INSERT INTO heartbeats (at_utc) VALUES (?)",
                       (datetime.now(timezone.utc).isoformat(),))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
