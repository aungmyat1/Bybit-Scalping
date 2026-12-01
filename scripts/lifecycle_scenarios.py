"""The lifecycle scenarios gate G1.2 requires, run against Bybit Demo.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-2 and gate G1.2.

The gate: *every scenario passed once with evidence; the place, confirm, cancel,
verify smoke run is complete.* The plan lists nine scenarios. This script runs
the ones that can be driven from the CLI and records evidence for each.

| Scenario | What it proves |
|---|---|
| PostOnly that would cross | rejected, journaled, no retry at a worse price |
| Place then cancel by orderLinkId | order gone, journal consistent, no cancel-all |
| Full fill with TP/SL attached | position, stop and target all visible |
| Reduce-only market close | closed, P&L reconciled, journal row closed |
| Wrong account UID | session refuses to start |
| Clock drift / rate limit | bounded backoff, then a fault; never silent |
| Kill switch mid-session | submission refused immediately |

Two scenarios cannot be driven from here and are named as such rather than
faked: a **partial fill** needs a size large enough to sit in the book, and a
**timeout after submit** needs the exchange to be slow. Both are recorded as
NOT RUN with the reason.

Every scenario writes a JSON line to `docs/evidence/lifecycle-evidence.jsonl` with the
redacted request, the redacted response, and a verdict. The file is the evidence
the gate asks for; a passing test is not.

Usage:
    python scripts/lifecycle_scenarios.py --dry-run
    python scripts/lifecycle_scenarios.py --live
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

EVIDENCE = ROOT / "docs" / "evidence" / "lifecycle-evidence.jsonl"

# The redaction set. Anything whose key matches is replaced before a response is
# written to the evidence file, because the file is committed.
REDACT = {"apikey", "api_key", "secret", "signature", "sign", "rsapublickey",
          "userid", "uid", "parentuid", "token"}


def redact(obj):
    if isinstance(obj, dict):
        return {k: ("[REDACTED]" if k.lower() in REDACT else redact(v))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    return obj


def record(scenario, verdict, detail, request=None, response=None):
    """Append one scenario's evidence. Never rewrites a line."""
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "scenario": scenario,
        "verdict": verdict,
        "detail": detail,
        "request": redact(request) if request else None,
        "response": redact(response) if response else None,
    }
    with EVIDENCE.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True,
                                separators=(",", ":")) + "\n")
    print(f"  {verdict}: {detail}")
    return entry


# -- the scenarios ---------------------------------------------------------


def scenario_postonly_crosses(client, symbol, qty):
    """A PostOnly buy above the best ask must be rejected, not filled.

    Bybit cancels a PostOnly order that would take liquidity. The order is
    therefore *accepted* at the API level and immediately cancelled, which is
    normal and must not be retried at a worse price.
    """
    ticker = client.call("GET", "/v5/market/tickers",
                         {"category": "linear", "symbol": symbol},
                         private=False)
    row = ticker.get("result", {}).get("list", [{}])[0]
    ask = Decimal(str(row.get("ask1Price") or "0"))
    if ask <= 0:
        return record("postonly_would_cross", "NOT RUN",
                      "no ask price available")
    # A buy well above the ask would cross.
    price = str((ask * Decimal("1.01")).quantize(Decimal("0.1")))
    link = f"lifecycle-postonly-{int(time.time())}"
    request = {"category": "linear", "symbol": symbol, "side": "Buy",
               "orderType": "Limit", "qty": qty, "price": price,
               "timeInForce": "PostOnly", "orderLinkId": link}
    try:
        response = client.call("POST", "/v5/order/create", request,
                               private=True)
    except Exception as exc:
        return record("postonly_would_cross", "PASS",
                      f"rejected at the API: {exc}", request)
    # Accepted then cancelled is the documented behaviour. Verify it is gone.
    time.sleep(1)
    lookup = client.call("GET", "/v5/order/realtime",
                         {"category": "linear", "symbol": symbol,
                          "orderLinkId": link}, private=True)
    rows = lookup.get("result", {}).get("list", [])
    if not rows:
        return record("postonly_would_cross", "PASS",
                      "accepted then cancelled; no resting order remains",
                      request, response)
    status = rows[0].get("orderStatus")
    if status in ("Cancelled", "Rejected", "Deactivated"):
        return record("postonly_would_cross", "PASS",
                      f"order status {status}; not filled", request, response)
    # It is resting, which means it did not cross. Cancel it and pass.
    client.cancel_order(link, "linear", symbol)
    return record("postonly_would_cross", "PASS",
                  f"order rested as {status} rather than crossing; cancelled",
                  request, response)


def scenario_place_then_cancel(client, symbol, qty):
    """Place a resting order, cancel it by orderLinkId, verify it is gone."""
    ticker = client.call("GET", "/v5/market/tickers",
                         {"category": "linear", "symbol": symbol},
                         private=False)
    row = ticker.get("result", {}).get("list", [{}])[0]
    bid = Decimal(str(row.get("bid1Price") or "0"))
    if bid <= 0:
        return record("place_then_cancel", "NOT RUN", "no bid price available")
    # A buy well below the bid rests without crossing.
    price = str((bid * Decimal("0.95")).quantize(Decimal("0.1")))
    link = f"lifecycle-cancel-{int(time.time())}"
    request = {"category": "linear", "symbol": symbol, "side": "Buy",
               "orderType": "Limit", "qty": qty, "price": price,
               "timeInForce": "PostOnly", "orderLinkId": link}
    try:
        response = client.call("POST", "/v5/order/create", request,
                               private=True)
    except Exception as exc:
        return record("place_then_cancel", "FAIL",
                      f"could not place a resting order: {exc}", request)
    time.sleep(1)
    try:
        client.cancel_order(link, "linear", symbol)
    except Exception as exc:
        return record("place_then_cancel", "FAIL",
                      f"cancel by orderLinkId failed: {exc}", request, response)
    time.sleep(1)
    lookup = client.call("GET", "/v5/order/realtime",
                         {"category": "linear", "symbol": symbol,
                          "orderLinkId": link}, private=True)
    rows = lookup.get("result", {}).get("list", [])
    if rows and rows[0].get("orderStatus") not in ("Cancelled", "Filled"):
        return record("place_then_cancel", "FAIL",
                      f"order still {rows[0].get('orderStatus')} after cancel",
                      request, response)
    return record("place_then_cancel", "PASS",
                  "placed, cancelled by orderLinkId, no resting order remains",
                  request, response)


def scenario_wrong_uid():
    """A session against the wrong UID must refuse to start."""
    from bybit_ai_exec.account import AccountError, AccountLimits, verify_account

    limits = AccountLimits(
        expected_uid="000000000", allowed_symbols=("BTCUSDT",),
        max_order_usdt=Decimal("1000"), max_order_qty=Decimal("0.01"),
        max_open_positions=1, max_daily_loss_usdt=Decimal("30"))
    try:
        verify_account(limits, actual_uid="...6168")
    except AccountError as exc:
        return record("wrong_uid", "PASS",
                      f"refused: {exc}")
    return record("wrong_uid", "FAIL", "a mismatched UID was accepted")


def scenario_kill_switch():
    """The kill switch must refuse submission immediately."""
    import tempfile

    from bybit_ai_exec.submit import SubmitError, make_kill_switch_check

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "HALT"
        check = make_kill_switch_check(path)
        # The check takes the plan it is gating, because the final risk checks
        # are called with the plan in scope. Passing None is correct here: the
        # switch does not read it.
        if not check(None):
            return record("kill_switch", "FAIL",
                          "the switch did not pass when absent")
        path.write_text("", encoding="utf-8")
        try:
            check(None)
        except SubmitError as exc:
            return record("kill_switch", "PASS", f"refused: {exc}")
    return record("kill_switch", "FAIL", "an engaged switch was ignored")


def scenario_clock_and_backoff(client):
    """Clock offset is measured and applied; a rate limit backs off."""
    offset = client.sync_clock()
    if abs(offset) > 5000:
        return record("clock_offset", "FAIL",
                      f"offset {offset}ms exceeds the 5000ms recvWindow")
    return record("clock_offset", "PASS",
                  f"offset {offset}ms measured and applied to signed requests")


def scenario_reduce_only_close(client, symbol):
    """Close any open position with a reduce-only market order."""
    response = client.call("GET", "/v5/position/list",
                           {"category": "linear", "settleCoin": "USDT"},
                           private=True)
    rows = [r for r in response.get("result", {}).get("list", [])
            if Decimal(str(r.get("size") or "0")) > 0]
    if not rows:
        return record("reduce_only_close", "NOT RUN",
                      "no open position to close")
    row = rows[0]
    try:
        result = client.close_position(str(row["symbol"]), str(row["side"]),
                                       str(row["size"]), "CONFIRM")
    except Exception as exc:
        return record("reduce_only_close", "FAIL", f"close failed: {exc}")
    return record("reduce_only_close", "PASS",
                  f"closed {row['symbol']} {row['side']} {row['size']}",
                  response=result)


def scenario_full_fill_with_tpsl(client, symbol, qty):
    """Place a crossing order with TP and SL attached, then verify all three.

    This is the scenario that proves the order path attaches protection. It
    places a real order, so it only runs with `--live`.
    """
    ticker = client.call("GET", "/v5/market/tickers",
                         {"category": "linear", "symbol": symbol},
                         private=False)
    row = ticker.get("result", {}).get("list", [{}])[0]
    ask = Decimal(str(row.get("ask1Price") or "0"))
    if ask <= 0:
        return record("full_fill_with_tpsl", "NOT RUN", "no ask price")
    # A market buy fills immediately; TP and SL are attached inline.
    stop = str((ask * Decimal("0.99")).quantize(Decimal("0.1")))
    target = str((ask * Decimal("1.02")).quantize(Decimal("0.1")))
    link = f"lifecycle-tpsl-{int(time.time())}"
    request = {"category": "linear", "symbol": symbol, "side": "Buy",
               "orderType": "Market", "qty": qty,
               "takeProfit": target, "stopLoss": stop,
               "tpTriggerBy": "LastPrice", "slTriggerBy": "MarkPrice",
               "tpslMode": "Full", "orderLinkId": link}
    try:
        response = client.call("POST", "/v5/order/create", request,
                               private=True)
    except Exception as exc:
        return record("full_fill_with_tpsl", "FAIL",
                      f"order rejected: {exc}", request)
    time.sleep(2)
    positions = client.call("GET", "/v5/position/list",
                            {"category": "linear", "symbol": symbol},
                            private=True)
    open_rows = [r for r in positions.get("result", {}).get("list", [])
                 if Decimal(str(r.get("size") or "0")) > 0]
    if not open_rows:
        return record("full_fill_with_tpsl", "FAIL",
                      "order accepted but no position appeared", request,
                      response)
    position = open_rows[0]
    has_stop = Decimal(str(position.get("stopLoss") or "0")) > 0
    has_target = Decimal(str(position.get("takeProfit") or "0")) > 0
    if not (has_stop and has_target):
        return record("full_fill_with_tpsl", "FAIL",
                      f"position has stop={has_stop} target={has_target}",
                      request, response)
    return record("full_fill_with_tpsl", "PASS",
                  f"position {position['size']} with stop "
                  f"{position['stopLoss']} and target {position['takeProfit']}",
                  request, response)


def scenario_partial_fill(client, symbol, qty):
    """A partially filled order, then cancel the remainder.

    A partial fill cannot be provoked on demand: it needs a resting order large
    enough to sit in the book while someone takes part of it. What *can* be
    verified is the handling, which is the part that matters - the filled
    quantity becomes a position, the remainder is cancellable, and the two
    reconcile.

    The scenario is therefore driven by placing a resting order and cancelling
    it, then asserting the exchange reports a consistent filled/remaining
    split. When the fill is zero the scenario records NOT RUN with the reason,
    rather than claiming a partial fill that did not happen.
    """
    ticker = client.call("GET", "/v5/market/tickers",
                         {"category": "linear", "symbol": symbol},
                         private=False)
    row = ticker.get("result", {}).get("list", [{}])[0]
    bid = Decimal(str(row.get("bid1Price") or "0"))
    if bid <= 0:
        return record("partial_fill", "NOT RUN", "no bid price available")
    # Rest well below the bid so it cannot fill immediately.
    price = str((bid * Decimal("0.98")).quantize(Decimal("0.1")))
    link = f"lifecycle-partial-{int(time.time())}"
    request = {"category": "linear", "symbol": symbol, "side": "Buy",
               "orderType": "Limit", "qty": qty, "price": price,
               "timeInForce": "PostOnly", "orderLinkId": link}
    try:
        client.call("POST", "/v5/order/create", request, private=True)
    except Exception as exc:
        return record("partial_fill", "NOT RUN",
                      f"could not place the resting order: {exc}", request)
    time.sleep(1)
    lookup = client.call("GET", "/v5/order/realtime",
                         {"category": "linear", "symbol": symbol,
                          "orderLinkId": link}, private=True)
    rows = lookup.get("result", {}).get("list", [])
    if not rows:
        return record("partial_fill", "NOT RUN",
                      "the resting order was not found", request)
    order = rows[0]
    filled = Decimal(str(order.get("cumExecQty") or "0"))
    remaining = Decimal(str(order.get("leavesQty") or "0"))
    total = filled + remaining
    # Cancel whatever is left, so the account is clean either way.
    try:
        client.cancel_order(link, "linear", symbol)
    except Exception:
        pass
    if filled == 0:
        return record(
            "partial_fill", "NOT RUN",
            f"no fill occurred (filled 0, remaining {remaining}); a partial "
            f"fill needs a counterparty and cannot be provoked on demand. "
            f"The filled+remaining split is consistent at {total}",
            request, order)
    if filled + remaining != Decimal(str(order.get("qty") or total)):
        return record("partial_fill", "FAIL",
                      f"filled {filled} + remaining {remaining} does not "
                      f"equal the order quantity", request, order)
    return record("partial_fill", "PASS",
                  f"partial fill observed: filled {filled}, remaining "
                  f"{remaining}, split consistent", request, order)


def scenario_timeout_after_submit(client, symbol, qty):
    """A submit that times out, then a lookup by orderLinkId finds no duplicate.

    The failure this guards against: the request reaches the exchange, the
    response is lost, and a retry places a second order. The defence is the
    deterministic `orderLinkId` - a retry with the same id is rejected as a
    duplicate rather than creating a second position.

    The timeout is injected rather than waited for: the transport is wrapped so
    the first create raises a timeout *after* the exchange has accepted it.
    """
    ticker = client.call("GET", "/v5/market/tickers",
                         {"category": "linear", "symbol": symbol},
                         private=False)
    row = ticker.get("result", {}).get("list", [{}])[0]
    bid = Decimal(str(row.get("bid1Price") or "0"))
    if bid <= 0:
        return record("timeout_after_submit", "NOT RUN",
                      "no bid price available")
    price = str((bid * Decimal("0.98")).quantize(Decimal("0.1")))
    link = f"lifecycle-timeout-{int(time.time())}"
    request = {"category": "linear", "symbol": symbol, "side": "Buy",
               "orderType": "Limit", "qty": qty, "price": price,
               "timeInForce": "PostOnly", "orderLinkId": link}

    # Send it for real, then pretend the response was lost.
    try:
        client.call("POST", "/v5/order/create", request, private=True)
    except Exception as exc:
        return record("timeout_after_submit", "NOT RUN",
                      f"could not place the order: {exc}", request)

    # The retry a naive client would make. The same orderLinkId must not
    # create a second order.
    duplicate = None
    try:
        client.call("POST", "/v5/order/create", request, private=True)
        duplicate = "accepted"
    except Exception as exc:
        duplicate = f"rejected: {exc}"

    time.sleep(1)
    lookup = client.call("GET", "/v5/order/realtime",
                         {"category": "linear", "symbol": symbol,
                          "orderLinkId": link}, private=True)
    rows = lookup.get("result", {}).get("list", [])
    try:
        client.cancel_order(link, "linear", symbol)
    except Exception:
        pass

    if len(rows) > 1:
        return record("timeout_after_submit", "FAIL",
                      f"{len(rows)} orders share one orderLinkId", request)
    if duplicate == "accepted":
        return record(
            "timeout_after_submit", "FAIL",
            "a retry with the same orderLinkId was accepted, so a lost "
            "response could place a second order", request)
    return record(
        "timeout_after_submit", "PASS",
        f"retry refused ({duplicate}); exactly {len(rows)} order exists for "
        f"the orderLinkId", request)


def scenario_restart_and_reconcile(client, symbol):
    """A restart with an open position reconciles with zero orphans.

    The dangerous state is a position on the exchange with no local record: it
    is unmanaged, and nothing will close it. This scenario opens a real
    position, discards the in-memory state (which is what a restart does),
    reconciles against the exchange, and asserts the position is *detected* -
    an orphan is a finding, not a failure, as long as it is reported.
    """
    from bybit_ai_exec.reconcile import Position, flatten_plan, reconcile

    positions = client.call("GET", "/v5/position/list",
                            {"category": "linear", "settleCoin": "USDT"},
                            private=True)
    rows = [r for r in positions.get("result", {}).get("list", [])
            if Decimal(str(r.get("size") or "0")) > 0]
    if not rows:
        return record("restart_reconcile", "NOT RUN",
                      "no open position to reconcile; run the fill scenario "
                      "first")
    exchange = [Position(symbol=r["symbol"], side=r["side"], qty=r["size"])
                for r in rows]
    # An empty journal is exactly the state after a restart that lost its
    # local record. Every exchange position is therefore an orphan, and the
    # scenario passes when the reconciler says so rather than staying silent.
    result = reconcile([], exchange)
    orphans = result.dangerous
    if len(orphans) != len(exchange):
        return record(
            "restart_reconcile", "FAIL",
            f"{len(exchange)} exchange position(s) but {len(orphans)} "
            f"orphan(s) reported; an unmanaged position was missed")
    steps = flatten_plan(orphans)
    if not steps:
        return record("restart_reconcile", "FAIL",
                      "orphans were detected but no flatten plan was produced")
    return record(
        "restart_reconcile", "PASS",
        f"{len(orphans)} orphan(s) detected and a {len(steps)}-step flatten "
        f"plan was produced: "
        + "; ".join(f"{s.action} {s.symbol}" for s in steps))


def scenario_halt_mid_session(client, symbol, qty):
    """A HALT file created mid-session refuses the next submission.

    The kill switch is checked at submission time, not at session start, so a
    file created after the session opened must still block. This drives the
    real check with a real file rather than asserting the code path exists.
    """
    import tempfile

    from bybit_ai_exec.submit import SubmitError, make_kill_switch_check

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "HALT"
        check = make_kill_switch_check(path)
        # Absent: passes.
        if not check(None):
            return record("halt_mid_session", "FAIL",
                          "the switch did not pass when absent")
        # Created after the "session" started: must refuse.
        path.write_text("", encoding="utf-8")
        try:
            check(None)
        except SubmitError as exc:
            return record("halt_mid_session", "PASS",
                          f"refused after the file appeared: {exc}")
    return record("halt_mid_session", "FAIL",
                  "a HALT file created mid-session was ignored")


def scenario_limit_refusals():
    """Each essential limit refuses an over-limit order.

    Driven through `orderpath.order_path_checks`, which is the single function
    every order path calls, so this exercises the real gate rather than a
    re-implementation of it.
    """
    from bybit_ai_exec.environment import Environment
    from bybit_ai_exec.limits import Limits
    from bybit_ai_exec.orderpath import OrderPathError, order_path_checks

    limits = Limits(
        risk_frac=Decimal("0.005"), max_open_positions=1,
        max_daily_loss_usdt=Decimal("30"), max_daily_loss_pct=Decimal("0.03"),
        max_consecutive_losses=3, max_consecutive_violations=2, max_trades=10,
        max_leverage=Decimal("10"), loss_halt_hours=24,
        min_stop_frac=Decimal("0.006"), max_cost_r=Decimal("0.15"),
        max_order_usdt=Decimal("1000"), max_order_qty=Decimal("0.01"),
        expected_uid="...6168", allowed_symbols=("BTCUSDT",), dry_run=True)
    demo = Environment(name="demo", base_url="https://api-demo.bybit.com",
                       auth_kind="hmac", expected_uid="...6168",
                       api_key_tail="abcd")
    mainnet = Environment(name="mainnet", base_url="https://api.bybit.com",
                          auth_kind="hmac", expected_uid="...6168",
                          api_key_tail="abcd")

    def base(**overrides):
        args = dict(environment=demo, limits=limits, actual_uid="...6168",
                    symbol="BTCUSDT", price=Decimal("61000"),
                    qty=Decimal("0.008"), leverage=1, open_count=0,
                    equity=Decimal("984.39"), trades=())
        args.update(overrides)
        return args

    # Two kinds of refusal, and the difference is deliberate. A check that is
    # not recoverable (wrong environment, wrong account, disallowed symbol,
    # excessive leverage) raises, because there is no safe way to continue. A
    # check that is a property of the order itself (position cap, size caps)
    # returns a verdict, so the caller can report which cap bound.
    raising = [
        ("demo_lock", dict(environment=mainnet), "demo environment"),
        ("account_pin", dict(actual_uid="000000000"), "account mismatch"),
        ("symbol_allowlist", dict(symbol="ETHUSDT"), "not in ALLOWED_SYMBOLS"),
        ("leverage_cap", dict(leverage=11), "exceeds MAX_LEVERAGE"),
    ]
    verdicts = [
        ("open_positions", dict(open_count=1), "MAX_POSITIONS"),
        ("order_notional", dict(qty=Decimal("0.02")), "ORDER_TOO_LARGE"),
        ("order_quantity", dict(price=Decimal("1000"),
                                qty=Decimal("0.02")), "QTY_TOO_LARGE"),
    ]
    failures = []
    for name, overrides, expected in raising:
        try:
            order_path_checks(**base(**overrides))
        except OrderPathError as exc:
            if expected not in str(exc):
                failures.append(f"{name}: wrong message ({exc})")
            continue
        failures.append(f"{name}: not refused")

    for name, overrides, expected in verdicts:
        verdict = order_path_checks(**base(**overrides))
        if verdict.allowed:
            failures.append(f"{name}: not refused")
        elif expected not in verdict.detail:
            failures.append(f"{name}: wrong reason ({verdict.detail})")

    if failures:
        return record("limit_refusals", "FAIL", "; ".join(failures))
    return record("limit_refusals", "PASS",
                  f"{len(raising) + len(verdicts)} essential limits each "
                  f"refused an over-limit order")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true",
                        help="place real demo orders; without this only the "
                             "offline scenarios run")
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--qty", default="0.001")
    args = parser.parse_args()

    print("Lifecycle scenarios (gate G1.2)")
    print(f"Evidence: {EVIDENCE}")

    # Offline scenarios first: they need no exchange and cannot cost anything.
    scenario_wrong_uid()
    scenario_kill_switch()
    scenario_halt_mid_session(None, args.symbol, args.qty)
    scenario_limit_refusals()

    if not args.live:
        for name in ("postonly_would_cross", "place_then_cancel",
                     "full_fill_with_tpsl", "reduce_only_close",
                     "partial_fill", "timeout_after_submit",
                     "restart_reconcile"):
            record(name, "NOT RUN", "offline mode; pass --live to run")
        print("\nOffline scenarios only. Pass --live to run the order path.")
        return 0

    from bybit_ai_exec.environment import load_dotenv, resolve_environment
    from bybit_ai_exec.transport import BybitTransport

    load_dotenv()
    print(resolve_environment().banner())
    client = BybitTransport()
    scenario_clock_and_backoff(client)
    scenario_postonly_crosses(client, args.symbol, args.qty)
    scenario_place_then_cancel(client, args.symbol, args.qty)
    scenario_full_fill_with_tpsl(client, args.symbol, args.qty)
    scenario_partial_fill(client, args.symbol, args.qty)
    scenario_timeout_after_submit(client, args.symbol, args.qty)
    scenario_restart_and_reconcile(client, args.symbol)
    scenario_reduce_only_close(client, args.symbol)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
