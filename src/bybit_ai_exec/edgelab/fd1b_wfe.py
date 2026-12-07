"""D45 fixed-cell development WFE: temporal diagnostics, never verification.

Flat-start scored windows, causal full-prefix indicators, unresolved positions
censored rather than closed at the boundary. Canonical B1 simulation is not
changed. No I/O, candidate selection, gates or ledger append in this module.
"""
from __future__ import annotations

import bisect
import hashlib
import itertools
from datetime import timedelta
from decimal import Decimal

from bybit_ai_exec import b1_walkforward as b1
from bybit_ai_exec.accounting import require_accounting
from bybit_ai_exec.dataset_identity import verify_identity
from bybit_ai_exec.edgelab.descriptive import walk_forward_efficiency
from bybit_ai_exec.edgelab.fd1b import FD1bRefusal, digest
from bybit_ai_exec.edgelab.stage_config import descriptive_metrics_enabled
from bybit_ai_exec.report import trade_moments
from bybit_ai_exec.seal import refuse_sealed, SEAL_CUTOFF_UTC

STEP = timedelta(hours=4)
SEMANTICS = "fixed-cell-flat-prefix-close-censored-v1"


def folds(bars):
    """All complete expanding 365-day / 180-day development folds."""
    if not bars:
        raise FD1bRefusal("missing WFE bars")
    refuse_sealed(bars, context="FD-1b WFE folds")
    if any(b.open_utc - a.open_utc != STEP for a, b in zip(bars, bars[1:])):
        raise FD1bRefusal("WFE requires contiguous H4 bars")
    start, end = bars[0].open_utc, min(bars[-1].open_utc + STEP, SEAL_CUTOFF_UTC)
    boundary = start + timedelta(days=365)
    out = []
    while boundary + timedelta(days=180) <= end:
        out.append({"fold": len(out), "train_start": start,
                    "train_end": boundary, "test_start": boundary,
                    "test_end": boundary + timedelta(days=180)})
        boundary += timedelta(days=180)
    return out


def simulate_window(bars, cell, start, end, rt_cost, *, dataset_identity,
                    on_evaluation):
    """One scored population, with all prior indicators but no prior position.

    Entry decision close must be in [start,end); exits require an observed
    bar close <= end. All returned indices are in the original dataset.
    """
    require_accounting("edgelab.fd1b_wfe.simulate_window", on_evaluation)
    refuse_sealed(bars, context="FD-1b WFE window")
    if start >= end or end > SEAL_CUTOFF_UTC:
        raise FD1bRefusal("invalid WFE scored interval")
    if cell not in set(itertools.product(b1.ENTRY_GRID, b1.EXIT_GRID, b1.EMA_GRID)):
        raise FD1bRefusal("WFE outside frozen grid")
    if not isinstance(rt_cost, Decimal) or not rt_cost.is_finite() or rt_cost < 0:
        raise FD1bRefusal("negative WFE cost")
    entry, exit_, ema = cell
    # Never inspect future OHLC to resolve a boundary-censored position.
    opens = [b.open_utc for b in bars]
    available_end = bisect.bisect_right(opens, end - STEP)
    prefix = bars[:available_end]
    closes = [b.close for b in prefix]
    highs, lows = [b.high for b in prefix], [b.low for b in prefix]
    ev = b1._ema_series(closes, ema, long_series=True)
    ins = b1._donchian_series(highs, lows, entry, long_series=True)
    outs = b1._donchian_series(highs, lows, exit_, long_series=True)
    i = max(b1.reference_scan_origin(entry, ema),
            bisect.bisect_left(opens, start - STEP))
    complete, unresolved = [], []
    while i < len(prefix) - 1:
        decision = prefix[i].open_utc + STEP
        if decision >= end:
            break
        channel = ins[i]
        if channel is None:
            i += 1
            continue
        upper, lower = channel
        price = closes[i]
        if price > upper and ev[i] is not None and price > ev[i]:
            side, stop = "Buy", lower
        elif price < lower and ev[i] is not None and price < ev[i]:
            side, stop = "Sell", upper
        else:
            i += 1
            continue
        risk = abs(price - stop)
        if risk <= 0:
            i += 1
            continue
        setup_id = digest([dataset_identity, list(cell), opens[i].isoformat(), side])
        common = {"setup_id": setup_id, "entry_index": i, "entry_utc": opens[i],
                  "entry_decision_utc": decision, "side": side, "entry": price,
                  "stop": stop, "risk": risk}
        final, exit_price = None, None
        for j in range(i + 1, len(prefix)):
            bar, channel_out = prefix[j], outs[j]
            if side == "Buy":
                if bar.low <= stop:
                    final, exit_price = j, stop
                elif channel_out is not None and bar.close < channel_out[1]:
                    final, exit_price = j, bar.close
            else:
                if bar.high >= stop:
                    final, exit_price = j, stop
                elif channel_out is not None and bar.close > channel_out[0]:
                    final, exit_price = j, bar.close
            if final is not None:
                break
        if final is None:
            unresolved.append({**common, "status": "UNRESOLVED_AT_BOUNDARY",
                               "boundary_utc": end})
            break
        gross = ((exit_price - price) if side == "Buy" else (price - exit_price)) / risk
        cost = rt_cost / (risk / price)
        complete.append({**common, "exit_index": final, "exit_utc": opens[final],
                         "exit_observed_close_utc": opens[final] + STEP,
                         "exit_price": exit_price, "bars_held": final - i,
                         "gross_r": gross, "cost_r": cost, "net_r": gross - cost,
                         "r": gross - cost,
                         "trade_id": digest([setup_id, opens[final].isoformat(),
                                             str(gross), str(cost)])})
        i = final + 1
    population = {"start": start, "end": end, "trades": complete,
                  "unresolved": unresolved, "warmup": "all available past bars",
                  "position_at_start": "FLAT", "semantics": SEMANTICS}
    on_evaluation(population)
    return population


def ratio(train, test):
    ins = [t["net_r"] for t in train["trades"]]
    outs = [t["net_r"] for t in test["trades"]]
    value = walk_forward_efficiency(ins, outs)
    reason = None
    if not ins or not outs:
        reason = "empty IS or chronological-test completed-trade population"
    elif sum(ins, Decimal(0)) / len(ins) <= 0:
        reason = "IS mean is not positive"
    return {"wfe": value, "undefined_reason": reason,
            "in_sample_n": len(ins), "test_n": len(outs),
            "in_sample_mean_r": sum(ins, Decimal(0)) / len(ins) if ins else None,
            "test_mean_r": sum(outs, Decimal(0)) / len(outs) if outs else None,
            "descriptive_not_gate": True}


def evaluate(bars, *, manifest, config, rt_cost, code_identity, protocol_sha256,
             sink, on_population, on_plan, cells=None):
    require_accounting("edgelab.fd1b_wfe.evaluate", on_population)
    if not callable(on_plan):
        raise FD1bRefusal("WFE fold plan must be persisted before evaluation")
    if (manifest.get("symbol"), manifest.get("interval")) != ("BTCUSDT", "240"):
        raise FD1bRefusal("WFE requires BTCUSDT H4")
    verify_identity(manifest)
    if config.sample_floor != 30 or config.n_definition != "trades":
        raise FD1bRefusal("WFE requires existing config-v2 trade floor")
    if len(protocol_sha256) != 64 or any(c not in "0123456789abcdef" for c in protocol_sha256):
        raise FD1bRefusal("missing WFE protocol hash")
    allowed = tuple(itertools.product(b1.ENTRY_GRID, b1.EXIT_GRID, b1.EMA_GRID))
    cells = allowed if cells is None else tuple(cells)
    if len(set(cells)) != len(cells) or any(c not in allowed for c in cells):
        raise FD1bRefusal("WFE outside frozen grid or duplicate cell")
    plan = folds(bars)
    on_plan(plan)  # Must succeed before the first cell is simulated.
    config_sha = hashlib.sha256(config.as_json().encode()).hexdigest()
    populations, metrics = [], []
    for fold in plan:
        for cell in cells:
            paired = {}
            for role in ("train", "test"):
                start, end = fold[role + "_start"], fold[role + "_end"]
                pop = simulate_window(bars, cell, start, end, rt_cost,
                       dataset_identity=manifest["dataset_identity"],
                       on_evaluation=lambda _population: None)
                rs = [t["net_r"] for t in pop["trades"]]
                moments = trade_moments(rs) if rs else None
                params = {"entry_lookback": str(cell[0]), "exit_lookback": str(cell[1]),
                    "ema_period": str(cell[2]), "stage": "fd1b-development-wfe",
                    "role": role, "fold": str(fold["fold"]),
                    "scored_start": start.isoformat(), "scored_end": end.isoformat(),
                    "semantics": SEMANTICS, "dataset_identity": manifest["dataset_identity"],
                    "config_sha256": config_sha, "code_identity_sha256": digest(code_identity),
                    "protocol_sha256": protocol_sha256,
                    "cost_sha256": digest({"version": "costs-v1", "rt_cost": str(rt_cost)})}
                row = sink.row(dataset_id=manifest["dataset_identity"],
                    data_sha256=manifest["csv_sha256"], spec_sha256=b1.SPEC_SHA256,
                    cost_model_version="costs-v1", rule="trend_following",
                    params=tuple(params.items()), setups=len(rs),
                    expectancy_r=sum(rs, Decimal(0)) / len(rs) if rs else Decimal(0),
                    sharpe_r=None if moments is None else moments["sharpe"],
                    note="D45 fixed-cell chronological development; unresolved excluded; funding omitted")
                on_population(row)
                pop.update(cell=cell, role=role, fold=fold["fold"],
                           trades_n=len(rs), trial_content_key=row.content_key(),
                           sample_annotation="INSUFFICIENT_SAMPLE" if len(rs) < 30 else "SAMPLE_SUFFICIENT")
                paired[role] = pop
                populations.append(pop)
            values = (ratio(paired["train"], paired["test"])
                      if descriptive_metrics_enabled(config)["wfe"] else
                      {"wfe": None, "undefined_reason": "WFE descriptive flag disabled",
                       "descriptive_not_gate": True})
            metrics.append({"cell": cell, "fold": fold["fold"], **values})
    return {"folds": plan, "populations": populations, "per_cell_fold": metrics,
            "protocol_sha256": protocol_sha256, "funding": "OMITTED",
            "selection": "NONE", "verification": "NOT_RUN; development diagnostics only",
            "unavailable_reason": None if plan else "no complete 365/180-day fold",
            "pooled_wfe": None, "stage_window_wfe": None}
