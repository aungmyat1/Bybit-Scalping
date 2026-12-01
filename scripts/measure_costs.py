"""Record real fills and measure what they cost.

Source: "Bybit AI Exec: Two-Stage Optimization and Implementation Plan"
(1 Dec 2026), S1-3.

Usage:
    python scripts/measure_costs.py --fills fills.jsonl
    python scripts/measure_costs.py --from-exchange --out docs/evidence/COSTS.md

Two sources:

- `--fills` reads a JSON Lines file of recorded fills. This is the path that
  produces a decision-grade measurement, because it can include mainnet fills.
- `--from-exchange` reads the demo account's execution history. It measures the
  plumbing, not the liquidity: the plan is explicit that Demo fills do not
  reflect mainnet, so a measurement taken only here is labelled as such.

The command never changes a cost default. It reports, and the plan's rule is
that a default changes only by a committed diff citing this file's hash.
"""
from __future__ import annotations

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bybit_ai_exec.costs import (  # noqa: E402
    LIMIT_SLIPPAGE,
    MAKER_FEE,
    SLIPPAGE,
    TAKER_FEE,
)
from bybit_ai_exec.execution_costs import (  # noqa: E402
    CostMeasurementError,
    Fill,
    OrderType,
    compare_to_assumption,
    compare_to_default,
    measure_all,
    measure_by_symbol,
    render,
)


def load_fills(path):
    """Read a JSON Lines file of fills.

    Each line: `{symbol, order_type, intended_price, fill_price, qty,
    fee_paid, filled, latency_ms}`. A malformed line raises rather than being
    skipped: a measurement that silently drops records is not a measurement.
    """
    out = []
    for number, line in enumerate(
            Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as exc:
            raise CostMeasurementError(f"line {number}: {exc}") from None
        try:
            out.append(Fill(
                symbol=raw["symbol"],
                order_type=OrderType(raw.get("order_type", "maker")),
                intended_price=(None if raw.get("intended_price") is None
                                else Decimal(str(raw["intended_price"]))),
                fill_price=(None if raw.get("fill_price") is None
                            else Decimal(str(raw["fill_price"]))),
                qty=Decimal(str(raw["qty"])),
                fee_paid=Decimal(str(raw.get("fee_paid", "0"))),
                filled=bool(raw.get("filled", True)),
                latency_ms=int(raw.get("latency_ms", 0)),
            ))
        except (KeyError, ValueError) as exc:
            raise CostMeasurementError(f"line {number}: {exc}") from None
    return out


def fills_from_exchange(client, *, category="linear", limit=100):
    """Read the demo account's execution history as fills.

    The execution record carries the fee actually charged, which is the only
    way to learn the account's real fee tier rather than assuming VIP0.
    """
    result = client.call("GET", "/v5/execution/list",
                         {"category": category, "limit": limit}, private=True)
    rows = result.get("result", {}).get("list", [])
    out = []
    for row in rows:
        try:
            qty = Decimal(str(row.get("execQty") or "0"))
            price = Decimal(str(row.get("execPrice") or "0"))
            if qty <= 0 or price <= 0:
                continue
            fee = Decimal(str(row.get("execFee") or "0"))
            # Bybit reports a maker execution with isMaker=true.
            kind = (OrderType.MAKER if str(row.get("isMaker")).lower() == "true"
                    else OrderType.TAKER)
            # `orderPrice` is only an intended price for a Limit order. For a
            # Market order it is the position's entry price, so using it as an
            # intended exit price produced a 10x "slippage" reading that was
            # entirely an artefact of the field's meaning. A market fill has no
            # intended price, so it measures its fee and fill rate and not its
            # slippage.
            order_type_raw = str(row.get("orderType") or "").upper()
            intended = None
            if order_type_raw == "LIMIT":
                candidate = Decimal(str(row.get("orderPrice") or "0"))
                if candidate > 0:
                    intended = candidate
            out.append(Fill(
                symbol=str(row.get("symbol") or ""),
                order_type=kind,
                intended_price=intended,
                fill_price=price,
                qty=qty,
                fee_paid=abs(fee),
            ))
        except (ValueError, ArithmeticError):
            continue
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fills", default=None,
                        help="JSON Lines file of recorded fills")
    parser.add_argument("--from-exchange", action="store_true",
                        help="read the demo account's execution history")
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--out", default=str(ROOT / "docs" / "evidence" / "COSTS.md"))
    args = parser.parse_args()

    if args.fills:
        fills = load_fills(args.fills)
        source = f"recorded fills from `{Path(args.fills).name}`"
    elif args.from_exchange:
        from bybit_ai_exec.environment import load_dotenv, resolve_environment
        from bybit_ai_exec.transport import BybitTransport

        load_dotenv()
        resolved = resolve_environment()
        print(resolved.banner())
        client = BybitTransport()
        client.sync_clock()
        fills = fills_from_exchange(client, limit=args.limit)
        source = "the demo account's execution history"
    else:
        print("pass --fills or --from-exchange", file=sys.stderr)
        return 2

    measurements = measure_all(fills)
    assumptions = {}
    maker = measurements[OrderType.MAKER]
    taker = measurements[OrderType.TAKER]
    if maker.slippage_p50 is not None:
        assumptions["limit slippage"] = compare_to_assumption(
            maker, LIMIT_SLIPPAGE)
    if taker.slippage_p50 is not None:
        assumptions["market slippage"] = compare_to_assumption(
            taker, SLIPPAGE)

    # The fee comparison is computed, not described. A commit message in this
    # project's history claimed the measured fees were below the defaults when
    # both were above, which is the unsafe direction to be wrong in.
    by_symbol = measure_by_symbol(fills)
    fee_defaults = {}
    for symbol, paths in by_symbol.items():
        for kind, measurement in paths.items():
            if measurement.fee_frac is None:
                continue
            default = MAKER_FEE if kind is OrderType.MAKER else TAKER_FEE
            fee_defaults[f"{symbol} {kind.value}"] = compare_to_default(
                measurement, default)

    text = render(list(measurements.values()), assumptions,
                  by_symbol=by_symbol, fee_defaults=fee_defaults)
    text = text.replace("Generated by `scripts/measure_costs.py`. Do not hand-edit.",
                        f"Generated by `scripts/measure_costs.py` from {source}. "
                        f"Do not hand-edit.")
    print(text)
    Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(f"wrote {args.out}")

    # Exit non-zero when neither path has a usable sample, so a CI step can
    # gate on it without pretending a small sample is a measurement.
    return 0 if any(m.usable for m in measurements.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
