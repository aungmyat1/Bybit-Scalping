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
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from .account import AccountError, AccountLimits
from .environment import EnvironmentError, load_dotenv, resolve_environment
from .operate import (
    AccountState,
    OperateError,
    make_position_reader,
    run_session,
)
from .reconcile import Position, flatten_plan, reconcile, summarise
from .spec import SpecError, load as load_spec
from .transport import BybitTransport, EndpointError, resolve_base_url

REDACTED_KEYS={"apikey","api_key","secret","signature","sign","rsapublickey","userid","uid","parentuid"}
def redact_for_report(obj):
    if isinstance(obj,dict):
        return {k:("[REDACTED]" if k.lower() in REDACTED_KEYS else redact_for_report(v)) for k,v in obj.items()}
    if isinstance(obj,list): return [redact_for_report(v) for v in obj]
    return obj


def _print_banner():
    """Print the resolved target account before any command does anything.

    Source: the two-stage plan S1-02. Which account a command touches must
    never be ambiguous, so the banner is printed on every run rather than only
    on the ones that mutate state. A command that cannot resolve its
    environment prints the reason and returns 2 without contacting the
    exchange.
    """
    try:
        load_dotenv()
        resolved = resolve_environment()
    except EnvironmentError as exc:
        print(f"environment error: {exc}", file=sys.stderr)
        return None
    print(resolved.banner())
    return resolved


def _cmd_clock(args):
    if _print_banner() is None:
        return 2
    client=BybitTransport()
    offset=client.check_clock()
    print("market_time="+json.dumps(client.last_clock_response,separators=(",",":")))
    print(json.dumps({"offset_ms":offset}))
    return 0


def _cmd_verify(args):
    if _print_banner() is None:
        return 2
    client=BybitTransport()
    offset=client.sync_clock()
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


def _read_account(client):
    """Read the UID and the USDT equity from the exchange.

    Equity is read rather than assumed. A default equity is a guess about how
    much money is at risk, and every sizing decision downstream inherits the
    guess: the same 0.5% risk is 50 USDT on a 10,000 account and 4.9 USDT on a
    984 account, which is the difference between an order that fits the caps
    and one that does not.
    """
    info = client.call("GET", "/v5/user/query-api", {}, private=True)
    uid = info.get("result", {}).get("userID")
    wallet = client.call("GET", "/v5/account/wallet-balance",
                         {"accountType": "UNIFIED"}, private=True)
    equity = None
    for account in wallet.get("result", {}).get("list", []):
        for coin in account.get("coin", []):
            if coin.get("coin") == "USDT":
                raw = coin.get("equity") or coin.get("walletBalance")
                if raw not in (None, ""):
                    equity = Decimal(str(raw))
    if equity is None or equity <= 0:
        raise OperateError("the exchange reported no positive USDT equity")
    return uid, equity


def _cmd_session(args):
    """Run one session. Produces tickets; never submits an order.

    The account identity is verified against the exchange before the session
    opens, so a run against the wrong UID fails before it records anything.
    Equity is read from the exchange unless `--equity` overrides it, which is
    only appropriate for an offline run.
    """
    if not args.no_limits and _print_banner() is None:
        return 2
    try:
        spec = load_spec(args.spec)
    except SpecError as exc:
        print(f"spec error: {exc}", file=sys.stderr)
        return 2

    limits = None
    full_limits = None
    actual_uid = None
    position_reader = None
    equity = Decimal(args.equity) if args.equity else None
    if not args.no_limits:
        try:
            # The full Limits object is the source of truth; AccountLimits is
            # the subset the account guards act on. Both are needed: the guard
            # enforces the streak and trade caps that AccountLimits does not
            # carry, and a limit that is declared but never passed to a check
            # is a limit that does not exist.
            from .limits import Limits
            full_limits = Limits.from_env()
            limits = AccountLimits.from_limits(full_limits)
        except (AccountError, Exception) as exc:
            print(f"limits error: {exc}", file=sys.stderr)
            return 2
        try:
            client = BybitTransport()
            # Measure and apply the server offset before any signed request.
            # Without this a drifting local clock fails every private call with
            # retCode 10002 even though the offset check itself passed.
            client.sync_clock()
            actual_uid, live_equity = _read_account(client)
            position_reader = make_position_reader(client)
        except Exception as exc:
            print(f"cannot read the account: {exc}", file=sys.stderr)
            return 2
        if equity is None:
            equity = live_equity
    if equity is None:
        equity = Decimal("10000")

    account = AccountState(equity=equity)
    clock = None
    if args.at:
        try:
            start = datetime.fromisoformat(args.at.replace("Z", "+00:00"))
        except ValueError as exc:
            print(f"--at is not a valid ISO 8601 instant: {exc}", file=sys.stderr)
            return 2
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
        start = start.astimezone(timezone.utc)
        step = timedelta(minutes=args.interval_minutes)
        state = {"now": start}

        def clock():
            return state["now"]

        def advance():
            state["now"] = state["now"] + step

        clock.advance = advance
    try:
        report = run_session(
            spec_path=args.spec, pinned_sha256=spec.sha256,
            bars_path=args.bars, db_path=args.db, account=account,
            risk_frac=Decimal(args.risk_frac), cycles=args.cycles,
            interval_minutes=args.interval_minutes, limits=limits,
            actual_uid=actual_uid, position_reader=position_reader,
            full_limits=full_limits, now=clock)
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
        "account_uid": actual_uid,
        "equity": str(equity),
        "limits_enforced": limits is not None,
        "limits_sha256": full_limits.sha256() if full_limits else None,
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


def _read_qty_step(client, symbol, category="linear"):
    """The instrument's quantity step, which the exchange enforces.

    Read rather than assumed: a quantity that is not a multiple of the step is
    rejected, and the step differs per symbol.
    """
    result = client.call("GET", "/v5/market/instruments-info",
                         {"category": category, "symbol": symbol},
                         private=False)
    rows = result.get("result", {}).get("list", [])
    if not rows:
        raise OperateError(f"no instrument info for {symbol}")
    lot = rows[0].get("lotSizeFilter", {})
    step = lot.get("qtyStep")
    if not step:
        raise OperateError(f"{symbol} did not report a qtyStep")
    return Decimal(str(step))


def _utcnow():
    """The submission clock (T-T1b). A function so tests can inject one."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc)


def _read_ticket_max_age(args):
    """D17 maximum ticket age for --submit, or None after printing a refusal.

    Read before any exchange call so a missing or invalid value refuses
    without touching the network (fail closed, no default).
    """
    from .limits import LimitsError, ticket_max_age_from_env
    try:
        return ticket_max_age_from_env()
    except LimitsError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return None


def _cmd_confirm(args):
    """Turn a recorded ticket into a reviewed plan, then gate it on CONFIRM.

    Reads the ticket from the session database rather than taking prices on the
    command line, so the plan is built from what the runner actually recorded
    and not from what someone typed.
    """
    import sqlite3
    from .ticket import Ticket, TicketError, build_plan, confirm, review

    try:
        # The full Limits object, not the AccountLimits subset: the daily cap
        # is the lower of the USDT cap and the percentage cap, and only the
        # full object carries both.
        from .limits import Limits
        full_limits = Limits.from_env()
        limits = AccountLimits.from_limits(full_limits)
    except (AccountError, Exception) as exc:
        print(f"limits error: {exc}", file=sys.stderr)
        return 2

    max_age = None
    if getattr(args, "submit", False):
        max_age = _read_ticket_max_age(args)
        if max_age is None:
            return 2

    try:
        with sqlite3.connect(args.db) as db:
            db.row_factory = sqlite3.Row
            row = db.execute(
                "SELECT d.symbol, d.category, d.spec_sha256, d.session_id, "
                "a.* "
                "FROM decisions d JOIN alerts a "
                "ON d.session_id = a.session_id AND d.symbol = a.symbol "
                "WHERE d.decision = 'TICKET' ORDER BY a.id DESC LIMIT 1"
            ).fetchone()
    except sqlite3.Error as exc:
        print(f"cannot read the ticket: {exc}", file=sys.stderr)
        return 2
    if row is None:
        print("no recorded ticket in this database", file=sys.stderr)
        return 1

    try:
        candidate = Ticket(
            symbol=row["symbol"], category=row["category"], side=row["side"],
            entry=row["entry"], stop=row["stop"], target=row["target"],
            spec_sha256=row["spec_sha256"], session_id=row["session_id"])
        # The quantity step is read from the exchange, not assumed: a size that
        # is not a multiple of it is rejected at submission.
        qty_step = None
        try:
            probe = BybitTransport()
            probe.sync_clock()
            qty_step = _read_qty_step(probe, row["symbol"], row["category"])
        except Exception as exc:
            print(f"warning: could not read qtyStep ({exc}); "
                  f"the size may be rejected", file=sys.stderr)
        # The ticket's age runs from when the runner recorded it
        # (`alerts.alerted_utc`), not from when this command rebuilt the plan,
        # so re-running confirm cannot refresh a stale ticket (T-T1b).
        # Fail closed (T-T1b F1): with --submit, a recorded ticket without an
        # alerted_utc has no age origin, and the build time must not stand in
        # for it. A preview (no --submit) still renders from build time.
        raw_alerted = (str(row["alerted_utc"] or "").strip()
                       if "alerted_utc" in row.keys() else "")
        created = None
        if raw_alerted:
            from datetime import datetime, timezone
            try:
                created = datetime.fromisoformat(raw_alerted)
            except ValueError:
                raise TicketError("alerted_utc is not an ISO timestamp") from None
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
        elif getattr(args, "submit", False):
            raise TicketError("ticket expiry refused: the recorded ticket has "
                              "no alerted_utc, so its age cannot be checked")
        plan = build_plan(candidate, equity=Decimal(args.equity),
                          risk_frac=Decimal(args.risk_frac), limits=limits,
                          qty_step=qty_step, created_utc=created)
        # The card label comes from the resolved environment (T-F4). A failed
        # resolution shows UNRESOLVED; --submit resolves again and refuses.
        try:
            card_env = resolve_environment()
        except EnvironmentError:
            card_env = None
        shown = review(plan, dry_run=limits.dry_run, environment=card_env)
    except TicketError as exc:
        print(f"cannot build a plan: {exc}", file=sys.stderr)
        return 2

    print(shown.card)
    print(f"\nFingerprint: {shown.fingerprint[:16]}")
    if not args.confirm:
        print("\nNot confirmed. Re-run with --confirm CONFIRM to approve.")
        return 0

    if not args.submit:
        try:
            _, submitted = confirm(plan, shown, args.confirm,
                                   dry_run=limits.dry_run)
        except TicketError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        print(f"\nConfirmed. Submitted: {submitted}"
              + (" (DRY_RUN)" if not submitted else ""))
        return 0

    # --submit builds the three final risk checks and reaches the workflow.
    # It still cannot send an order while DRY_RUN is set.
    from .submit import (
        SubmitError,
        make_daily_loss_check,
        make_kill_switch_check,
        make_open_position_check,
        make_validator,
        submit as submit_order,
    )

    try:
        client = BybitTransport()
        client.sync_clock()
        live_uid, live_equity = _read_account(client)
        position_reader = make_position_reader(client)
    except Exception as exc:
        print(f"cannot reach the exchange: {exc}", file=sys.stderr)
        return 2

    # The shared order-path checks. Before this existed the confirm path
    # enforced none of the account pin, the symbol allowlist, the leverage cap
    # or the daily-loss cap, so the path that actually submits was the least
    # guarded one. Every order path calls this, and a test asserts it.
    from .orderpath import OrderPathError, order_path_checks

    try:
        environment = resolve_environment()
        verdict = order_path_checks(
            environment=environment, limits=full_limits, actual_uid=live_uid,
            symbol=plan.symbol, price=Decimal(plan.price),
            qty=Decimal(plan.qty), leverage=plan.leverage,
            open_count=position_reader(), equity=live_equity,
            stop=Decimal(plan.stop))
    except OrderPathError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"refused: order-path checks failed: {exc}", file=sys.stderr)
        return 2
    if not verdict.allowed:
        print(f"refused: {verdict.detail}", file=sys.stderr)
        return 2

    # Preflight is a requirement, not a recommendation, on every order path.
    from .preflight import PreflightError, read_pass
    try:
        read_pass(limits=full_limits, uid=live_uid)
    except PreflightError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        print(f"  limits sha256={full_limits.sha256()[:16]} "
              f"uid_tail={str(live_uid).strip()[-4:]}", file=sys.stderr)
        return 2

    from .journal import Journal
    journal = Journal(args.db)
    trades = _closed_trades_today(journal)

    final_checks = (
        make_kill_switch_check(),
        make_daily_loss_check(trades, equity=live_equity,
                              risk_frac=Decimal(args.risk_frac),
                              limits=limits),
        make_open_position_check(limits, open_count=position_reader),
    )
    try:
        result = submit_order(
            plan=plan, review_result=shown, confirmation=args.confirm,
            client=client, journal=journal,
            session_check=lambda p: True, bias_check=lambda p: True,
            setup_check=lambda p: True, risk_check=lambda p: True,
            final_risk_checks=final_checks,
            validator=make_validator(client, equity=live_equity),
            dry_run=limits.dry_run,
            max_leverage=full_limits.max_leverage,
            environment=environment, limits=full_limits, actual_uid=live_uid,
            open_count=position_reader, equity=live_equity, trades=trades,
            ticket_max_age_seconds=max_age, now=_utcnow())
    except SubmitError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    print(f"\n{result.detail}")
    print(f"OrderLinkId: {result.order_link_id}")
    return 0


def _closed_trades_today(journal, now=None):
    """The closed trades from the current UTC day, as `TradeOutcome`s.

    The daily-loss cap is a running total across closed trades. Passing an
    empty sequence makes it permanently inert, which is how a documented limit
    stops being a limit. Reading it from the journal is the only way the cap
    can see a loss that already happened.
    """
    from datetime import datetime, timezone

    from .guard import TradeOutcome

    now = now or datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    out = []
    try:
        import sqlite3
        with sqlite3.connect(f"file:{journal.path}?mode=ro&immutable=1",
                             uri=True) as db:
            db.row_factory = sqlite3.Row
            has = db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' "
                "AND name='trades'").fetchone()
            if has is None:
                return ()
            rows = db.execute(
                "SELECT r_multiple, closed_utc, mistake_tag FROM trades "
                "WHERE closed_utc IS NOT NULL").fetchall()
    except sqlite3.Error:
        return ()
    for row in rows:
        try:
            closed = datetime.fromisoformat(str(row["closed_utc"]))
        except (TypeError, ValueError):
            continue
        if closed.tzinfo is None:
            closed = closed.replace(tzinfo=timezone.utc)
        if closed < start:
            continue
        r = row["r_multiple"]
        if r is None:
            continue
        out.append(TradeOutcome(
            rule_violation=bool(row["mistake_tag"]),
            r_multiple=Decimal(str(r)), closed_utc=closed))
    return tuple(out)


def _cmd_preflight(args):
    """The required first step of every session.

    Exits non-zero unless every condition holds. Each check is reported, so one
    failure does not hide the others.
    """
    from pathlib import Path

    from .environment import resolve_environment
    from .limits import Limits
    from .preflight import run_preflight
    from .reconcile import Position
    from .submit import kill_switch_path

    if _print_banner() is None:
        return 2

    try:
        full_limits = Limits.from_env()
    except Exception as exc:
        print(f"limits error: {exc}", file=sys.stderr)
        return 2

    try:
        environment = resolve_environment()
    except EnvironmentError as exc:
        print(f"environment error: {exc}", file=sys.stderr)
        return 2

    try:
        client = BybitTransport()
        offset = client.sync_clock()
        api_info = client.call("GET", "/v5/user/query-api", {}, private=True)
        uid = api_info.get("result", {}).get("userID")
        instrument = client.call(
            "GET", "/v5/market/instruments-info",
            {"category": "linear", "symbol": args.symbol}, private=False)
        positions = client.call(
            "GET", "/v5/position/list",
            {"category": "linear", "settleCoin": "USDT"}, private=True)
    except Exception as exc:
        print(f"cannot reach the exchange: {exc}", file=sys.stderr)
        return 2

    exchange_positions = [
        Position(str(r["symbol"]), str(r["side"]), Decimal(str(r["size"])))
        for r in positions.get("result", {}).get("list", [])
        if Decimal(str(r.get("size") or "0")) > 0]

    # The resting orders, so a journal trade whose order has not filled is not
    # mistaken for a phantom position.
    try:
        open_orders = client.call(
            "GET", "/v5/order/realtime",
            {"category": "linear", "settleCoin": "USDT"}, private=True)
        exchange_orders = [
            str(o.get("orderLinkId"))
            for o in open_orders.get("result", {}).get("list", [])
            if o.get("orderLinkId")]
    except Exception:
        exchange_orders = []

    # The journal's open positions, if the journal exists. A missing journal is
    # an empty journal, which makes every exchange position an orphan - the
    # correct reading for a first run.
    journal_positions = []
    journal_path = Path(args.db)
    if journal_path.is_file():
        import sqlite3
        try:
            with sqlite3.connect(f"file:{journal_path}?mode=ro&immutable=1",
                                 uri=True) as db:
                db.row_factory = sqlite3.Row
                # A file that exists but has no trades table is not a journal.
                # That is an empty journal, not an error: the preflight's own
                # writability probe creates the file before the schema exists.
                has_table = db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' "
                    "AND name='trades'").fetchone()
                if has_table is not None:
                    rows = db.execute(
                        "SELECT symbol, side, qty, order_link_id FROM trades "
                        "WHERE closed_utc IS NULL").fetchall()
                    journal_positions = [
                        Position(r["symbol"], r["side"], Decimal(r["qty"]),
                                 order_link_id=r["order_link_id"])
                        for r in rows]
        except sqlite3.Error as exc:
            print(f"cannot read the journal: {exc}", file=sys.stderr)
            return 2

    result = run_preflight(
        environment=environment, actual_uid=uid, clock_offset_ms=offset,
        api_info=api_info, halt_path=kill_switch_path(),
        journal_path=journal_path, limits=full_limits,
        journal_positions=journal_positions,
        exchange_positions=exchange_positions,
        journal_orders=(), exchange_orders=exchange_orders,
        instrument_info=instrument, symbol=args.symbol)

    print(result.render())
    if result.passed:
        from .preflight import write_pass
        written = write_pass(result, limits=full_limits, uid=uid)
        print(f"pass written: expires {written['expires_utc']}")
    return 0 if result.passed else 1


def _cmd_ticket(args):
    """Build a manual plumbing card, print it, and gate it on CONFIRM.

    This is the Stage 1 path: a real order through the real gates with no
    strategy behind it. It bypasses exactly one check - the cost-viability
    gate - and records that bypass in the journal. Everything else applies.
    """
    from .environment import resolve_environment
    from .limits import Limits
    from .orderpath import OrderPathError, order_path_checks
    from .plumbing import (
        PLUMBING_REASON,
        PlumbingError,
        build_plumbing_card,
        journal_row,
        to_plan,
    )
    from .ticket import TicketError, confirm, review

    if args.card != "plumbing":
        print(f"unknown card {args.card!r}; only 'plumbing' exists",
              file=sys.stderr)
        return 2

    if _print_banner() is None:
        return 2

    try:
        full_limits = Limits.from_env()
    except Exception as exc:
        print(f"limits error: {exc}", file=sys.stderr)
        return 2

    max_age = None
    if getattr(args, "submit", False):
        max_age = _read_ticket_max_age(args)
        if max_age is None:
            return 2

    try:
        environment = resolve_environment()
    except EnvironmentError as exc:
        print(f"environment error: {exc}", file=sys.stderr)
        return 2

    # The demo lock runs before any exchange call. Checking it after reading
    # the account would mean a mainnet run had already authenticated and read
    # a real balance before refusing, which is the wrong order: the refusal
    # must not depend on the network being reachable.
    from .orderpath import OrderPathError, assert_demo_environment
    try:
        assert_demo_environment(environment)
    except OrderPathError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2

    # Read the account and the instrument filters from the exchange. The
    # quantity step is not assumed: a size that is not a multiple of it is
    # rejected at submission, and rounding up would breach the risk budget.
    try:
        client = BybitTransport()
        client.sync_clock()
        live_uid, live_equity = _read_account(client)
        qty_step = _read_qty_step(client, args.symbol, "linear")
        position_reader = make_position_reader(client)
    except Exception as exc:
        print(f"cannot reach the exchange: {exc}", file=sys.stderr)
        return 2

    # The live balance, never an override. A caller-supplied equity is a guess
    # about how much money is at risk, and every sizing decision downstream
    # inherits the guess.
    equity = live_equity

    try:
        card = build_plumbing_card(
            environment=environment, limits=full_limits, symbol=args.symbol,
            side=args.side, entry=args.entry, stop=args.stop,
            target=args.target, equity=equity,
            risk_frac=Decimal(args.risk_frac), qty_step=qty_step)
        plan = to_plan(card)
        shown = review(plan, dry_run=full_limits.dry_run,
                       environment=environment)
    except (PlumbingError, TicketError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2

    for line in card.describe():
        print(line)
    print()
    print(shown.card)
    print(f"\nFingerprint: {shown.fingerprint[:16]}")
    print(f"Reason code: {PLUMBING_REASON} "
          f"(excluded from edge statistics)")

    if not args.confirm:
        print("\nNot confirmed. Re-run with --confirm CONFIRM to approve.")
        return 0

    # The shared order-path checks, before the CONFIRM gate is read. A refusal
    # must not depend on the owner having typed the right word first.
    try:
        verdict = order_path_checks(
            environment=environment, limits=full_limits, actual_uid=live_uid,
            symbol=card.symbol, price=card.entry, qty=card.qty,
            leverage=1, open_count=position_reader(), equity=equity,
            stop=card.stop)
    except OrderPathError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    if not verdict.allowed:
        print(f"refused: {verdict.detail}", file=sys.stderr)
        return 2

    if not args.submit:
        try:
            _, submitted = confirm(plan, shown, args.confirm,
                                   dry_run=full_limits.dry_run)
        except TicketError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 2
        print(f"\nConfirmed. Submitted: {submitted}"
              + (" (DRY_RUN)" if not submitted else ""))
        return 0

    from .preflight import PreflightError, read_pass
    from .submit import (
        SubmitError,
        make_daily_loss_check,
        make_kill_switch_check,
        make_open_position_check,
        make_validator,
        submit as submit_order,
    )

    # Preflight is a requirement, not a recommendation. Without a current pass
    # the "required first step" is documentation only.
    try:
        read_pass(limits=full_limits, uid=live_uid)
    except PreflightError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        print(f"  limits sha256={full_limits.sha256()[:16]} "
              f"uid_tail={str(live_uid).strip()[-4:]}", file=sys.stderr)
        return 2

    # The realised loss so far, read from the journal. An empty tuple here
    # would make the daily cap permanently inert, which is how a documented
    # limit stops being a limit.
    from .journal import Journal
    journal = Journal(args.db)
    trades = _closed_trades_today(journal)

    final_checks = (
        make_kill_switch_check(),
        make_daily_loss_check(trades, equity=equity,
                              risk_frac=Decimal(args.risk_frac),
                              limits=AccountLimits.from_limits(full_limits)),
        make_open_position_check(AccountLimits.from_limits(full_limits),
                                 open_count=position_reader),
    )
    try:
        result = submit_order(
            plan=plan, review_result=shown, confirmation=args.confirm,
            client=client, journal=journal,
            session_check=lambda p: True, bias_check=lambda p: True,
            setup_check=lambda p: True, risk_check=lambda p: True,
            final_risk_checks=final_checks,
            validator=make_validator(client, equity=equity),
            dry_run=full_limits.dry_run,
            max_leverage=full_limits.max_leverage,
            environment=environment, limits=full_limits, actual_uid=live_uid,
            open_count=position_reader, equity=equity, trades=trades,
            ticket_max_age_seconds=max_age, now=_utcnow())
    except SubmitError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2

    print(f"\n{result.detail}")
    print(f"OrderLinkId: {result.order_link_id}")
    print(f"Journal: {args.db} reason={PLUMBING_REASON}")
    return 0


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
    session.add_argument("--equity", default=None,
                         help="override the equity read from the exchange")
    session.add_argument("--risk-frac", default="0.005")
    session.add_argument("--no-limits", action="store_true",
                         help="skip the account pin and size caps (offline only)")
    session.add_argument("--at", default=None,
                         help="run the session at this UTC instant "
                              "(ISO 8601), for replaying bars inside a window")

    rec = sub.add_parser("reconcile", help="compare journal to exchange state")
    rec.add_argument("--journal", required=True)
    rec.add_argument("--exchange", required=True)

    conf = sub.add_parser("confirm",
                          help="review a recorded ticket and gate it on CONFIRM")
    conf.add_argument("--db", required=True)
    conf.add_argument("--equity", required=True)
    conf.add_argument("--risk-frac", default="0.005")
    conf.add_argument("--confirm", default=None,
                      help='the literal string CONFIRM to approve')
    conf.add_argument("--submit", action="store_true",
                      help="run the final risk checks and reach the workflow "
                           "(still blocked by DRY_RUN)")

    pre = sub.add_parser(
        "preflight", help="the required first step of every session")
    pre.add_argument("--symbol", default="BTCUSDT")
    pre.add_argument("--db", default="trades.db")

    tick = sub.add_parser(
        "ticket", help="build a manual plumbing card and gate it on CONFIRM")
    tick.add_argument("--card", required=True, choices=["plumbing"])
    tick.add_argument("--symbol", default="BTCUSDT")
    tick.add_argument("--side", required=True, choices=["Buy", "Sell"])
    tick.add_argument("--entry", required=True)
    tick.add_argument("--stop", required=True)
    tick.add_argument("--target", required=True)
    # No --equity override. A caller-supplied equity is a guess about how much
    # money is at risk, and every sizing decision downstream inherits the guess.
    # The live balance is the only value that is true.
    tick.add_argument("--risk-frac", default="0.005")
    tick.add_argument("--db", default="trades.db",
                      help="the journal the order is recorded in")
    tick.add_argument("--confirm", default=None,
                      help='the literal string CONFIRM to approve')
    tick.add_argument("--submit", action="store_true",
                      help="run the final risk checks and reach the workflow "
                           "(still blocked by DRY_RUN)")

    from . import mt5_link
    mt5c = sub.add_parser(
        "mt5-check", help="read-only check of the local MT5 demo terminal")
    mt5_link.add_arguments(mt5c)

    args=parser.parse_args()
    handlers = {"mt5-check": mt5_link.run,
                "clock": _cmd_clock, "verify": _cmd_verify,
                "session": _cmd_session, "reconcile": _cmd_reconcile,
                "confirm": _cmd_confirm, "ticket": _cmd_ticket,
                "preflight": _cmd_preflight}
    try:
        return handlers[args.command](args)
    except EndpointError as exc:
        print(f"endpoint error: {exc}", file=sys.stderr)
        return 2
    except EnvironmentError as exc:
        print(f"environment error: {exc}", file=sys.stderr)
        return 2


if __name__=="__main__":
    raise SystemExit(main())
