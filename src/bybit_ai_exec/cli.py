"""Operational CLI: verify the environment, run a session, reconcile state.

The read-only `verify` command is the pre-flight check. `session` runs one
session against a pinned spec and a bar file. `reconcile` compares the journal
against a supplied exchange snapshot and prints a flatten plan if they differ.

Nothing here submits an order. `session` produces tickets and alerts; the
owner confirms and executes. That boundary is the objective, not a gap.
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal

from .operate import AccountState, OperateError, run_session
from .reconcile import Position, flatten_plan, reconcile, summarise
from .spec import SpecError, load as load_spec
from .transport import BybitTransport, EndpointError, resolve_base_url

REDACTED_KEYS={"apikey","api_key","secret","signature","sign","rsapublickey","userid","uid","parentuid"}
def redact_for_report(obj):
    if isinstance(obj,dict):
        return {k:("[REDACTED]" if k.lower() in REDACTED_KEYS else redact_for_report(v)) for k,v in obj.items()}
    if isinstance(obj,list): return [redact_for_report(v) for v in obj]
    return obj


def _cmd_clock(args):
    client=BybitTransport()
    offset=client.check_clock()
    print("market_time="+json.dumps(client.last_clock_response,separators=(",",":")))
    print(json.dumps({"offset_ms":offset}))
    return 0


def _cmd_verify(args):
    client=BybitTransport()
    offset=client.check_clock()
    print("market_time="+json.dumps(client.last_clock_response,separators=(",",":")))
    print("clock_offset_ms="+str(offset))
    calls=[("api","/v5/user/query-api",{}),("wallet","/v5/account/wallet-balance",{"accountType":"UNIFIED"}),
           ("positions","/v5/position/list",{"category":"linear","settleCoin":"USDT"}),
           ("orders","/v5/order/realtime",{"category":"linear","settleCoin":"USDT"}),
           ("instrument","/v5/market/instruments-info",{"category":"linear","symbol":"BTCUSDT"}),
           ("spot_instrument","/v5/market/instruments-info",{"category":"spot","symbol":"BTCUSDT"})]
    for name,path,params in calls:
        try:
            public=path.startswith("/v5/market/")
            result=client.call("GET",path,params,private=not public)
            print(name+"="+json.dumps(redact_for_report(result),separators=(",",":")))
        except Exception as exc:
            print(name+"_ERROR="+str(exc))
    return 0


def _cmd_session(args):
    """Run one session. Produces tickets; never submits an order."""
    try:
        spec = load_spec(args.spec)
    except SpecError as exc:
        print(f"spec error: {exc}", file=sys.stderr)
        return 2
    account = AccountState(equity=Decimal(args.equity))
    start = datetime.now(timezone.utc)
    try:
        report = run_session(
            spec_path=args.spec, pinned_sha256=spec.sha256,
            bars_path=args.bars, db_path=args.db, account=account,
            risk_frac=Decimal(args.risk_frac), cycles=args.cycles,
            interval_minutes=args.interval_minutes)
    except OperateError as exc:
        print(f"cannot start session: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({
        "session_id": report.session_id,
        "decisions": report.decisions,
        "tickets": report.tickets,
        "faults": report.fault_count,
        "qualified": report.qualified,
        "qualification_reason": report.qualification_reason,
    }, indent=2))
    return 0 if report.qualified else 1


def _cmd_reconcile(args):
    """Compare a journal snapshot against an exchange snapshot.

    Both files are JSON lists of `{symbol, side, qty}`. The command prints the
    drift and, when there is any, an ordered flatten plan for the owner to
    execute. It never calls the exchange itself.
    """
    try:
        journal = [Position(**item) for item in json.loads(
            open(args.journal, encoding="utf-8").read())]
        exchange = [Position(**item) for item in json.loads(
            open(args.exchange, encoding="utf-8").read())]
    except (OSError, ValueError, TypeError) as exc:
        print(f"cannot read snapshots: {exc}", file=sys.stderr)
        return 2
    result = reconcile(journal, exchange)
    print(summarise(result))
    for item in result.drift:
        print(f"  {item.kind}: {item.detail}")
    plan = flatten_plan(result.drift)
    if plan:
        print("\nflatten plan (owner executes; nothing here submits):")
        for step in plan:
            print(f"  {step.order}. {step.action} {step.symbol}: {step.detail}")
    return 0 if result.clean else 1


def main():
    parser=argparse.ArgumentParser(prog="bybit-ai-exec")
    sub=parser.add_subparsers(dest="command",required=True)

    sub.add_parser("clock", help="check the exchange clock offset")
    sub.add_parser("verify", help="read-only pre-flight check")

    session = sub.add_parser("session", help="run one session (no orders)")
    session.add_argument("--spec", default="specs/orf-btcusdt-m15-v1.json")
    session.add_argument("--bars", required=True)
    session.add_argument("--db", default="trades.db")
    session.add_argument("--cycles", type=int, default=1)
    session.add_argument("--interval-minutes", type=int, default=15)
    session.add_argument("--equity", default="10000")
    session.add_argument("--risk-frac", default="0.005")

    rec = sub.add_parser("reconcile", help="compare journal to exchange state")
    rec.add_argument("--journal", required=True)
    rec.add_argument("--exchange", required=True)

    args=parser.parse_args()
    handlers = {"clock": _cmd_clock, "verify": _cmd_verify,
                "session": _cmd_session, "reconcile": _cmd_reconcile}
    try:
        return handlers[args.command](args)
    except EndpointError as exc:
        print(f"endpoint error: {exc}", file=sys.stderr)
        return 2


if __name__=="__main__":
    raise SystemExit(main())
