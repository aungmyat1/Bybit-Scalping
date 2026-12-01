"""R2 conformance: re-derive every recorded ticket and compare.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-6 and defect D7.

Usage:
    python scripts/conformance.py --db demo_session.db --bars data/BTCUSDT_15m_bars.csv
    python scripts/conformance.py --db demo_session.db --bars ... --spec specs/orf-btcusdt-m15-v1.json

The command reads the journal's recorded tickets, re-runs the pinned spec's rule
over the bars up to each ticket's decision bar, and compares. It exits 0 only
when R2 is met: at least 20 tickets at 100% agreement.

A journal with no tickets exits 1 with "no tickets to check". That is the honest
answer: R2 cannot be claimed on an empty record, and a script that reported
success on an empty journal would be the exact defect this harness exists to
close.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bybit_ai_exec.bars import CsvBarSource  # noqa: E402
from bybit_ai_exec.conformance import (  # noqa: E402
    RecordedTicket,
    check,
    render,
)
from bybit_ai_exec.operate import make_rule  # noqa: E402
from bybit_ai_exec.spec import load as load_spec  # noqa: E402


def read_tickets(db_path):
    """Every recorded ticket, oldest first.

    The journal stores decisions with a `decision` column; only TICKET rows are
    candidates. A row whose prices are missing cannot be checked and is skipped
    with a note rather than silently dropped.
    """
    path = Path(db_path)
    if not path.is_file():
        return [], f"journal not found: {db_path}"
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(decisions)")}
        if not columns:
            return [], "the journal has no decisions table"
        rows = db.execute(
            "SELECT symbol, decided_utc, decision, detail, setup_side, "
            "setup_entry, setup_stop, setup_target FROM decisions "
            "WHERE decision = 'TICKET' ORDER BY decided_utc"
        ).fetchall() if {"setup_side", "setup_entry", "setup_stop",
                         "setup_target"} <= columns else []
        if not rows:
            # Fall back to the trades table, which records what was actually
            # opened. A ticket that became a trade is the strongest evidence.
            trade_columns = {row[1] for row in
                             db.execute("PRAGMA table_info(trades)")}
            if {"symbol", "side", "entry", "stop", "target"} <= trade_columns:
                rows = db.execute(
                    "SELECT symbol, opened_utc, 'TICKET', '', side, entry, "
                    "stop, target FROM trades ORDER BY opened_utc"
                ).fetchall()
    tickets = []
    skipped = 0
    for symbol, stamp, _decision, _detail, side, entry, stop, target in rows:
        if not all((symbol, stamp, side, entry, stop, target)):
            skipped += 1
            continue
        try:
            moment = datetime.fromisoformat(
                str(stamp).replace("Z", "+00:00"))
        except ValueError:
            skipped += 1
            continue
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        tickets.append(RecordedTicket(
            symbol=str(symbol), side=str(side),
            entry=Decimal(str(entry)), stop=Decimal(str(stop)),
            target=Decimal(str(target)), decided_utc=moment))
    note = f"{skipped} row(s) skipped for missing prices" if skipped else ""
    return tickets, note


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--bars", required=True)
    parser.add_argument("--spec", default="specs/orf-btcusdt-m15-v1.json")
    parser.add_argument("--interval-minutes", type=int, default=15)
    parser.add_argument("--tick", default=None,
                        help="instrument price step; prices compare to it")
    parser.add_argument("--out", default=str(ROOT / "docs" / "evidence" / "CONFORMANCE.md"))
    args = parser.parse_args()

    spec = load_spec(args.spec)
    rule = make_rule(spec)
    bars = CsvBarSource(args.bars,
                        interval_minutes=args.interval_minutes).bars()
    tickets, note = read_tickets(args.db)
    if note:
        print(note)

    result = check(tickets, bars, lambda _t: rule,
                   tick=Decimal(args.tick) if args.tick else None)
    text = render(result, generated_utc=datetime.now(
        timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    print(text)
    Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    print(result.describe())
    return 0 if result.meets_r2 else 1


if __name__ == "__main__":
    raise SystemExit(main())
