"""FD-1b BTC H4 development integration; no verification or execution path.

Each frozen parameter cell is simulated once using the reference grid origin.
Stage-1 windows partition those records by entry-bar membership; they do not
restart the strategy or close positions at window boundaries. The full-cell
evaluation and each scored window are counted, even when empty. Descriptive
summaries reuse these populations and are never additional trials or gates.
"""
from __future__ import annotations

import csv
import hashlib
import itertools
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from bybit_ai_exec import b1_walkforward as b1
from bybit_ai_exec.accounting import LedgerSink
from bybit_ai_exec.dataset_identity import verify_identity
from bybit_ai_exec.edgelab import stage1
from bybit_ai_exec.edgelab.descriptive import describe
from bybit_ai_exec.edgelab.guard import DEVELOPMENT
from bybit_ai_exec.report import trade_moments
from bybit_ai_exec.seal import SEAL_CUTOFF_UTC as SEAL_CUTOFF, refuse_sealed
from bybit_ai_exec.strategy.opening_range_fade import Bar


class FD1bRefusal(ValueError):
    """Required scope, provenance or isolation is absent."""


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True,
                                    separators=(",", ":")).encode()).hexdigest()


def load_development(csv_path, manifest_path):
    """Verify 01A and coverage before opening bars; never consume sealed OHLC.

    Legacy manifests cannot be upgraded from a CSV: raw-page provenance is
    unavailable. A timestamp is checked before its row's OHLC bytes are read.
    The complete consumed file must match its pinned 01A content hash.
    """
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if (manifest.get("symbol"), manifest.get("interval")) != ("BTCUSDT", "240"):
        raise FD1bRefusal("FD-1b requires BTCUSDT H4 only")
    if not manifest.get("dataset_identity"):
        raise FD1bRefusal("01A dataset_identity unavailable in stored manifest; "
                          "no evaluation or bars read")
    verify_identity(manifest)
    last = manifest.get("last_bar_utc")
    try:
        end = (datetime.fromtimestamp(int(last) / 1000, timezone.utc)
               if str(last).isdigit() else
               datetime.fromisoformat(last.replace("Z", "+00:00")))
    except (ValueError, TypeError, OverflowError):
        raise FD1bRefusal("manifest last_bar_utc unavailable") from None
    if end.tzinfo is None or end >= SEAL_CUTOFF:
        raise FD1bRefusal("manifest includes sealed population; bars not opened")
    bars = []
    sha = hashlib.sha256()
    with Path(csv_path).open("rb") as handle:
        header = handle.readline()
        sha.update(header)
        columns = next(csv.reader([header.decode("utf-8").strip()]))
        if columns[0] != "bar_open_utc":
            raise FD1bRefusal("timestamp must precede OHLC")
        while True:
            stamp_bytes = bytearray()
            while True:
                char = handle.read(1)
                if not char or char == b",":
                    break
                stamp_bytes.extend(char)
                if len(stamp_bytes) > 40:
                    raise FD1bRefusal("invalid timestamp prefix")
            if not char and not stamp_bytes:
                break
            stamp = datetime.fromisoformat(stamp_bytes.decode().replace("Z", "+00:00"))
            if stamp.tzinfo is None or stamp >= SEAL_CUTOFF:
                raise FD1bRefusal("sealed or unlabelled timestamp; OHLC not read")
            tail = handle.readline()
            raw = bytes(stamp_bytes) + char + tail
            sha.update(raw)
            row = dict(zip(columns, next(csv.reader([raw.decode().strip()]))))
            bar = Bar(stamp, *(Decimal(row[k]) for k in ("open", "high", "low", "close")))
            if bars and bar.open_utc <= bars[-1].open_utc:
                raise FD1bRefusal("unordered or duplicate bars")
            bars.append(bar)
    if (sha.hexdigest() != manifest["csv_sha256"]
            or len(bars) != manifest["rows"] or not bars
            or bars[-1].open_utc != end):
        raise FD1bRefusal("CSV content/coverage does not match 01A manifest")
    refuse_sealed(bars, context="FD-1b load")
    return bars, manifest


def sample_outcome(cell, config):
    """Only the existing sample and range criteria; no diagnostic inputs."""
    if cell.trades_n is None or cell.trades_n < config.sample_floor:
        return "INSUFFICIENT_SAMPLE"
    if cell.range_to_cost is None or cell.range_to_cost < config.range_to_cost_min:
        return "RANGE_TO_COST_FAIL"
    return "GOOD"


def evaluate(bars, *, manifest, config, cost, code_identity, sink,
             on_population, cells=None, symbol="BTCUSDT", interval="240"):
    """Evaluate only the 27 frozen cells (or an explicit subset for fixtures).

    ``on_population(Trial)`` is the Card B accounting hook. Callers reconcile
    via Ledger.identity_of before counting. No implicit real-ledger path.
    """
    sink.refuse_real_ledger(why="FD-1b proposal only")
    if not callable(on_population):
        raise FD1bRefusal("accounting hook required")
    if (symbol, interval) != ("BTCUSDT", "240"):
        raise FD1bRefusal("FD-1b requires BTCUSDT H4 only")
    if (manifest.get("symbol"), manifest.get("interval")) != (symbol, interval):
        raise FD1bRefusal("manifest scope differs")
    verify_identity(manifest)
    allowed = tuple(itertools.product(b1.ENTRY_GRID, b1.EXIT_GRID, b1.EMA_GRID))
    cells = allowed if cells is None else tuple(cells)
    if len(set(cells)) != len(cells) or any(c not in allowed for c in cells):
        raise FD1bRefusal("parameter outside frozen 27-cell grid or duplicate")
    if config.n_definition != "trades" or config.sample_floor != 30:
        raise FD1bRefusal("FD-1b requires config v2 trade floor")
    bars = refuse_sealed(bars, context="FD-1b evaluation")
    if not bars:
        raise FD1bRefusal("missing evaluation data, not zero trades")
    options = dict(data_class=DEVELOPMENT, dimensions=config.dimensions,
                   atr_period=config.atr_period, funding_hours=config.funding_hours,
                   proximity_minutes=config.funding_proximity_minutes,
                   causal_atr=True)
    memberships = stage1.dimension_values(bars, **options)
    config_sha = hashlib.sha256(config.as_json().encode()).hexdigest()
    all_trades, populations = [], []
    cost_id = digest({"version": cost.version,
                      "round_trip_fraction": str(cost.round_trip_fraction)})
    for entry, exit_, ema in cells:
        cell_id = f"B1:{entry}:{exit_}:{ema}"
        records = b1._simulate(
            bars, entry_lookback=entry, exit_lookback=exit_, ema_period=ema,
            rt_cost=cost.round_trip_fraction, records=True,
            scan_origin=b1.reference_scan_origin(entry, ema),
            final_bar_entry=False, on_evaluation=lambda *_: None)
        for record in records:
            setup_id = digest([manifest["dataset_identity"], cell_id,
                               record["entry_utc"].isoformat(), record["side"]])
            trade_id = digest([setup_id, record["exit_utc"].isoformat(),
                               str(record["gross_r"]), str(record["cost_r"])])
            record["setup_id"], record["trade_id"] = setup_id, trade_id
            all_trades.append({**record, "net_r": record["r"],
                               "cell_id": cell_id,
                               "window": memberships[record["entry_index"]]})
        # Setups are the actual B1 entries, never an unrelated detector.
        entries = {r["entry_index"] for r in records}
        windows = stage1.score_windows(
            bars, cost=cost, setup_fn=lambda _bars, i: i in entries,
            n_definition=config.n_definition, trade_records=records, **options)
        groups = [(None, records, None)] + [
            (w.key, [r for r in records if memberships[r["entry_index"]] == w.key], w)
            for w in windows]
        for key, group, window in groups:
            rs = [r["r"] for r in group]
            moments = trade_moments(rs) if rs else None
            mean = sum(rs, Decimal(0)) / len(rs) if rs else Decimal(0)
            # Explicit semantics distinguish these stage populations from old
            # selectors; no alias is invented to suppress trial accounting.
            params = {"entry_lookback": str(entry), "exit_lookback": str(exit_),
                      "ema_period": str(ema), "stage": "1",
                      "window": json.dumps(key, separators=(",", ":")),
                      "membership": "causal-entry-close-v1",
                      "config_sha256": config_sha, "cost_sha256": cost_id,
                      "code_identity_sha256": digest(code_identity),
                      "dataset_identity": manifest["dataset_identity"]}
            row = sink.row(dataset_id=manifest["dataset_identity"],
                           data_sha256=manifest["csv_sha256"],
                           spec_sha256=b1.SPEC_SHA256, cost_model_version=cost.version,
                           rule="trend_following", params=tuple(params.items()),
                           setups=len(rs), expectancy_r=mean,
                           sharpe_r=None if moments is None else moments["sharpe"],
                           note="funnel_dev FD-1b; full-cell" if key is None else
                           "funnel_dev FD-1b; entry-window population")
            on_population(row)
            metrics = describe(config, rs)
            reasons = {"wfe": "unavailable: no authorized IS/OOS fold run; "
                       "development population is not out-of-sample"}
            if metrics.get("profit_factor") is None:
                reasons["profit_factor"] = "undefined: no loss R (or empty population)"
            if not rs:
                reasons["monte_carlo_drawdown"] = "undefined: empty trade population"
            populations.append({"cell_id": cell_id, "window": key,
                                "evaluation": "EVALUATED", "trades_n": len(rs),
                                "trade_ids": [r["trade_id"] for r in group],
                                "stage1": None if window is None else window.as_dict(),
                                "label": ("INSUFFICIENT_SAMPLE" if len(rs) < config.sample_floor
                                          else "SAMPLE_SUFFICIENT") if window is None
                                else sample_outcome(window, config),
                                "trial_content_key": row.content_key(),
                                "descriptive_not_gates": metrics,
                                "undefined_reasons": reasons})
    return {"dataset_identity": manifest["dataset_identity"],
            "data_sha256": manifest["csv_sha256"], "code_identity": code_identity,
            "config_sha256": config_sha, "cost_sha256": cost_id,
            "funding": "OMITTED; costs-v1 fees and slippage only",
            "membership": "causal-entry-close-v1; windows partition trades, no resets",
            "selection": "none; no best-cell selection, verification or strategy approval",
            "trades": all_trades, "populations": populations}


def json_default(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(type(value).__name__)
