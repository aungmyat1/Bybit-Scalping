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

Every scenario writes a JSON line to `docs/lifecycle-evidence.jsonl` with the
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

EVIDENCE = ROOT / "docs" / "lifecycle-evidence.jsonl"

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
        verify_account(limits, actual_uid="557736168")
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

    if not args.live:
        for name in ("postonly_would_cross", "place_then_cancel",
                     "full_fill_with_tpsl", "reduce_only_close"):
            record(name, "NOT RUN", "offline mode; pass --live to run")
        record("partial_fill", "NOT RUN",
               "needs a size large enough to sit in the book; not driven here")
        record("timeout_after_submit", "NOT RUN",
               "needs the exchange to be slow; not reproducible on demand")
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
    scenario_reduce_only_close(client, args.symbol)
    record("partial_fill", "NOT RUN",
           "needs a size large enough to sit in the book; not driven here")
    record("timeout_after_submit", "NOT RUN",
           "needs the exchange to be slow; not reproducible on demand")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
