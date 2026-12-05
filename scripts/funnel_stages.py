"""FD-1a driver: build the stage 1 window table and the stage 2 pair table.

    python scripts/funnel_stages.py --out <dir> --data-class DEVELOPMENT
    python scripts/funnel_stages.py --out <dir> --data-class DEVELOPMENT \
        --cache-dir var/fd1a-cache --check-determinism

FD-1a is tooling on **synthetic fixtures** (D34). This driver therefore refuses
real market data: `--bars` only accepts a file under the synthetic fixture root,
and the default fixture is generated in memory. There is no flag that reads
`data/`.

Every run:

- writes the window table and the pair table as canonical JSON and as fixed
  width text into `--out` (a temp directory by default);
- appends **exactly one** scratch-ledger row per evaluation — one per stage 1
  window cell and one per stage 2 pair evaluation (FUNNEL_DEV_CARD.md, Ledger) —
  into `--scratch` (a temp file). The real ledger `docs/evidence/trials.jsonl`
  is never opened for write, and the driver refuses a `--scratch` that resolves
  to it;
- prints a digest of each table. `--check-determinism` runs the whole thing
  twice and fails when the two digests differ, which is the card's
  "two runs must be byte-identical" acceptance item.

**Data class (F-04).** `--data-class` is required. The driver does not assume
`DEVELOPMENT`: it takes the class from the fixture or from the flag and refuses
when neither supplies one. A `HOLDOUT` or `PROTECTED` declaration is refused by
the guard before any bar is read.

**Cache (F-02).** `--cache-dir` is passed through to `run_once()`. With it set,
both stages are cached under a key that carries the actual cost fraction, the
`n_definition`, the canonical hash of the whole stage config, the data hash and
the code version. A second run is served from the cache and produces
byte-identical tables.

Exit codes: 0 ok, 1 a self-check failed, 2 a bad argument or a refusal.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.edgelab import stage1, stage2  # noqa: E402
from bybit_ai_exec.edgelab.guard import (  # noqa: E402
    DEVELOPMENT,
    HOLDOUT,
    PROTECTED,
    DataClass,
    GuardError,
    HoldoutRefusal,
    ScratchLedger,
    refuse_holdout,
)
from bybit_ai_exec.edgelab.stage_config import load_config  # noqa: E402
from bybit_ai_exec.seal import refuse_sealed  # noqa: E402
from bybit_ai_exec.edgelab.descriptive import describe  # noqa: E402
from bybit_ai_exec.runcache import RunCache, cache_key, code_version, window_digest  # noqa: E402

# The driver's own synthetic identifier. It is not a dataset in data/.
SYNTHETIC_DATASET_ID = "synth-fd1a-driver"
# A spec digest for a synthetic run. FD-1a freezes nothing, so this names the
# fixture, not a strategy.
SYNTHETIC_SPEC_SHA256 = hashlib.sha256(b"fd1a-synthetic-fixture-v1").hexdigest()
# The symbols the synthetic pair table names. They are labels, not downloads.
SYNTHETIC_SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT")

DATA_CLASSES = (DEVELOPMENT, HOLDOUT, PROTECTED)


class DriverError(RuntimeError):
    """The driver cannot proceed as asked."""


# ---------------------------------------------------------------------------
# Synthetic fixture: bars
# ---------------------------------------------------------------------------

def _load_bar_class():
    """`Bar` lives in scripts/stop_distribution.py; import it without running main."""
    scripts = str(ROOT / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    from stop_distribution import Bar  # noqa: E402
    return Bar


def make_bars(n=2400, *, start_minutes=0, minutes=15, seed=17):
    """Deterministic synthetic bars: `n` bars of `minutes`, from a fixed start.

    The price path is a bounded random walk with a slowly varying range, so the
    ATR regime has three populated buckets and the setup detector finds setups
    across the clock. None of it is market data.
    """
    Bar = _load_bar_class()
    origin = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(
        minutes=start_minutes)
    state = seed
    price = Decimal("50000")
    bars = []
    for index in range(n):
        state = (1103515245 * state + 12345) % (2 ** 31)
        step = Decimal(state % 2001 - 1000) / Decimal(100)
        price = max(Decimal("1000"), price + step)
        swing = Decimal(50 + index % 150) / Decimal(100)
        high = price + swing
        low = price - swing
        close = price + Decimal(state % 101 - 50) / Decimal(100)
        close = min(max(close, low), high)
        bars.append(Bar(origin + timedelta(minutes=minutes * index),
                        price, high, low, close))
    return bars


# ---------------------------------------------------------------------------
# Setup detector: a declared, trivial synthetic rule
# ---------------------------------------------------------------------------

def sweep_setup(bars, index, *, lookback=8):
    """A synthetic setup detector: a close beyond the prior `lookback` range.

    Deliberately simple and declared, so the driver's numbers are reproducible
    from the printed definition. It is not B1 and makes no claim about B1.
    """
    if index < lookback:
        return False
    window = bars[index - lookback:index]
    high = max(b.high for b in window)
    low = min(b.low for b in window)
    return bars[index].close > high or bars[index].close < low


# ---------------------------------------------------------------------------
# Synthetic pair rows
# ---------------------------------------------------------------------------

def synth_pairs(window_key, *, symbols=SYNTHETIC_SYMBOLS, seed=5):
    """Deterministic synthetic pair rows for one window cell."""
    rows = []
    for position, symbol in enumerate(symbols):
        state = (seed * 7919 + position * 104729) % (2 ** 31)
        def frac(scale, offset=0):
            return Decimal(state % scale + offset) / Decimal(scale)
        rows.append(stage2.PairInput(
            symbol=symbol,
            window_key=tuple(window_key),
            volume_rank=position + 1,
            spread_fraction=Decimal("0.00001") + frac(50) / Decimal(100000),
            range_to_cost=Decimal("1.5") + frac(400) / Decimal(100),
            atr_pct=Decimal("0.002") + frac(300) / Decimal(100000),
            btc_correlation=Decimal("0.3") + frac(600) / Decimal(1000),
            trades_n=40 + state % 260,
            setups_n=25 + state % 180,
            bars_n=500 + state % 4000,
            baseline_net_expectancy_r=(Decimal(state % 401 - 200)
                                       / Decimal(1000)),
        ))
    return rows


# ---------------------------------------------------------------------------
# Cache key (F-02)
# ---------------------------------------------------------------------------

def _config_sha256(config):
    """Canonical hash of the whole stage config."""
    return hashlib.sha256(config.as_json().encode("utf-8")).hexdigest()


def pairs_digest(pairs):
    """Content hash of the exact pair rows a stage 2 run will rank.

    The stage 2 output is a pure function of (pairs, sample_floor,
    `n_definition`, `range_to_cost_min`). Hashing the rows themselves is
    stronger than hashing the inputs they were derived from: it binds the key
    to the actual list, so any change to `pairs_per_cell`, to the window
    selection or to the per-symbol row values is a different key by
    construction rather than by enumeration.
    """
    payload = json.dumps([{
        "symbol": p.symbol,
        "window_key": list(p.window_key),
        "volume_rank": p.volume_rank,
        "spread_fraction": str(p.spread_fraction),
        "range_to_cost": str(p.range_to_cost),
        "atr_pct": str(p.atr_pct),
        "btc_correlation": str(p.btc_correlation),
        "trades_n": p.trades_n,
        "setups_n": p.setups_n,
        "bars_n": p.bars_n,
        "baseline_net_r": (None if p.baseline_net_expectancy_r is None
                           else str(p.baseline_net_expectancy_r)),
    } for p in pairs], sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def stage1_cache_key(*, bars, cost, config, code_sha256):
    """The identity of the stage 1 window table.

    Stage 1 reads bars plus `(cost fraction, dimensions, ATR period, funding
    grid, proximity minutes, setup detector, n_definition)`. Every one of those
    is either an explicit parameter here or inside `config.as_json()`, whose
    hash is `config_sha256`.

    The Checker's F-02 was that the first cut keyed on the config id and the
    cost-model version only: a cost change 0.001→0.002 returned the stale table
    and a changed `n_definition` returned cached `n=None`.
    """
    params = {
        "stage": "1",
        "cost_fraction": str(cost.round_trip_fraction),
        "n_definition": str(config.n_definition),
        "config_sha256": _config_sha256(config),
        "setup": "funnel_stages.sweep_setup",
    }
    return cache_key(
        data_sha256=window_digest(bars),
        code_sha256=code_sha256,
        params=params,
        cost_model_version=config.cost_model_version,
        window_sha256=window_digest(bars),
    )


def stage2_cache_key(*, bars, cost, config, code_sha256, pairs,
                     pairs_per_cell):
    """The identity of the stage 2 pair table.

    Round-2 F-02: `pairs_per_cell` changes the stage 2 table — a warm run asked
    for 1 window returned the cached 15 pairs where a fresh run gives 5 — so it
    must be in the key. It is, together with `pairs_sha256`, the content hash of
    the actual pair rows.

    Every argument of the stage 2 path and whether it is in the key:

    | Argument | In the key? | Why |
    |---|---|---|
    | `pairs` | **yes**, as `pairs_sha256` | the ranked rows; the output is a pure function of the list |
    | `pairs_per_cell` | **yes**, as `pairs_per_cell` | it selects how many windows `pairs` covers, so it changes the output |
    | `bars` / `n_for_spec` | **yes**, as `data_sha256` and `window_sha256` | the pair rows and the window keys derive from the bars |
    | `cost.round_trip_fraction` | **yes**, as `cost_fraction` | passed to `PairInput` construction downstream and part of the run identity |
    | `config.n_definition` | **yes**, as `n_definition` | decides `n`, which decides the floor label |
    | `config.sample_floor` | **yes**, via `config_sha256` | the floor is the label switch |
    | `config.range_to_cost_min` | **yes**, via `config_sha256` | the `RANGE_TO_COST_FAIL` threshold |
    | `config.dimensions`, `atr_period`, `funding_hours`, `funding_proximity_minutes` | **yes**, via `config_sha256` | they shape the stage 1 cells that supply the window keys |
    | `config.cost_model_version` | **yes**, as `cost_model_version` | separate key component |
    | the setup detector | **yes**, as `setup` | `sweep_setup` supplies the cells the window keys come from |
    | the code | **yes**, as `code_sha256` | `runcache.CODE_FILES` |
    | `out_dir` | no | the output path does not change the bytes |
    | `scratch` | no | the ledger is a record, not an input to the table |
    | `cache_dir` | no | where a result is stored does not change it |

    `pairs_sha256` makes `pairs_per_cell` redundant by construction — a change to
    the window count changes the rows — but the explicit parameter is kept so the
    key names the input a reader would look for, and so a future change that
    decoupled the two could not silently pass.
    """
    params = {
        "stage": "2",
        "cost_fraction": str(cost.round_trip_fraction),
        "n_definition": str(config.n_definition),
        "config_sha256": _config_sha256(config),
        "pairs_per_cell": str(pairs_per_cell),
        "pairs_sha256": pairs_digest(pairs),
        "setup": "funnel_stages.sweep_setup",
    }
    return cache_key(
        data_sha256=window_digest(bars),
        code_sha256=code_sha256,
        params=params,
        cost_model_version=config.cost_model_version,
        window_sha256=window_digest(bars),
    )


def _code_sha256():
    """The code version, or a stable fallback when the cache is off."""
    try:
        return code_version(ROOT)
    except Exception:  # noqa: BLE001 - the cache is optional
        return hashlib.sha256(b"fd1a-driver").hexdigest()


# ---------------------------------------------------------------------------
# One full run
# ---------------------------------------------------------------------------

def run_once(*, out_dir, scratch, config, data_class, cache_dir=None,
             pairs_per_cell=3, n_for_spec=1800):
    """Build both tables, write them, append the rows, return the digests.

    `pairs_per_cell` and `n_for_spec` exist so a test can build a small run
    quickly; the driver's defaults are the full ones.

    `data_class` is required (F-04): the caller declares the population and the
    guard refuses anything that is not development data. `cache_dir` is passed
    through to both stages (F-02); `None` means the cache is off.

    **The guard is the first statement (round-2 F-04).** It runs before the bars
    are hashed, before the cache is opened and before anything is read. The
    earlier cut guarded only inside the scorers, so a run whose caches both hit
    never reached a scorer and a PROTECTED population was accepted. A cache hit
    must never skip the refusal.
    """
    refuse_holdout(data_class)
    bars = make_bars(n_for_spec)
    refuse_sealed(bars, context="funnel run")   # D39: before the cache
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=False)
    cost = stage1.CostModel(round_trip_fraction=rt,
                            version=config.cost_model_version)
    code_sha256 = _code_sha256()
    cache = RunCache(cache_dir) if cache_dir else RunCache(enabled=False)

    stage1_key = stage1_cache_key(bars=bars, cost=cost, config=config,
                                  code_sha256=code_sha256)
    hit = cache.get(stage1_key, consumer="stage1")
    if hit is not None:
        cells = _cells_from_payload(hit["cells"])
        stage1_hit = True
    else:
        cells = stage1.score_windows(
            bars, data_class=data_class, cost=cost, setup_fn=sweep_setup,
            dimensions=config.dimensions, atr_period=config.atr_period,
            funding_hours=config.funding_hours,
            proximity_minutes=config.funding_proximity_minutes,
            n_definition=config.n_definition)
        cache.put(stage1_key,
                  {"cells": [c.as_dict() for c in cells],
                   "digest": stage1.table_digest(cells)}, consumer="stage1")
        stage1_hit = False

    top = [c.key for c in cells[:pairs_per_cell]] or [()]
    pairs = []
    for key in top:
        pairs.extend(synth_pairs(key))

    # The stage 2 key is built from the pair rows this run will actually rank,
    # so `pairs_per_cell` cannot return a stale table (round-2 F-02).
    stage2_key = stage2_cache_key(bars=bars, cost=cost, config=config,
                                  code_sha256=code_sha256, pairs=pairs,
                                  pairs_per_cell=pairs_per_cell)
    hit2 = cache.get(stage2_key, consumer="stage2")
    if hit2 is not None:
        rankings = _rankings_from_payload(hit2["rankings"])
        baseline_rows = _baselines_from_payload(hit2["baselines"])
        stage2_hit = True
    else:
        rankings = stage2.rank_pairs(
            pairs, data_class=data_class, sample_floor=config.sample_floor,
            n_definition=config.n_definition,
            min_range_to_cost=config.range_to_cost_min)
        baseline_rows = stage2.baselines(pairs, data_class=data_class)
        cache.put(stage2_key,
                  {"rankings": [r.as_dict() for r in rankings],
                   "baselines": [b.as_dict() for b in baseline_rows],
                   "digest": stage2.table_digest(rankings, baseline_rows)},
                  consumer="stage2")
        stage2_hit = False

    window_digest_value = stage1.table_digest(cells)
    pair_digest_value = stage2.table_digest(rankings, baseline_rows)

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "stage1_windows.json").write_bytes(stage1.to_json(cells))
    (out_dir / "stage2_pairs.json").write_bytes(json.dumps(
        {"rankings": [r.as_dict() for r in rankings],
         "baselines": [b.as_dict() for b in baseline_rows]},
        sort_keys=True, separators=(",", ":")).encode("utf-8"))
    # OD-c (D39): descriptive output only. Stage 1-2 cells carry counts and
    # cost ratios, not per-trade R, so each enabled metric is reported as null
    # with that reason rather than invented. Nothing reads this file back.
    (out_dir / "descriptive_metrics.json").write_bytes(json.dumps({
        "config_id": config.config_id,
        "descriptive_only": True,
        "metrics": describe(config, []),
        "note": "stage 1-2 cells carry no per-trade R; values are null",
    }, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8"))
    (out_dir / "stage1_windows.txt").write_text(
        stage1.render_table(cells) + "\n", encoding="utf-8", newline="\n")
    (out_dir / "stage2_pairs.txt").write_text(
        stage2.render_rankings(rankings) + "\n\n"
        + stage2.render_baselines(baseline_rows) + "\n",
        encoding="utf-8", newline="\n")

    # Exactly one scratch row per evaluation (F-03): one per stage 1 window
    # cell, one per stage 2 pair evaluation. FUNNEL_DEV_CARD.md, Ledger.
    for cell in cells:
        scratch.record(
            stage=1, dataset_id=SYNTHETIC_DATASET_ID,
            spec_sha256=SYNTHETIC_SPEC_SHA256, rule="funnel_stage1_window_cell",
            params={"window_key": "|".join(str(k) for k in cell.key),
                    "bars_n": cell.bars_n, "setups_n": cell.setups_n,
                    "config": config.config_id},
            setups=cell.setups_n,
            expectancy_r=(cell.net_range_over_cost
                          if cell.net_range_over_cost is not None
                          else Decimal("0")),
            cost_model_version=config.cost_model_version)
    for ranking in rankings:
        scratch.record(
            stage=2, dataset_id=SYNTHETIC_DATASET_ID,
            spec_sha256=SYNTHETIC_SPEC_SHA256, rule="funnel_stage2_pair",
            params={"symbol": ranking.pair.symbol,
                    "window_key": "|".join(str(k)
                                           for k in ranking.pair.window_key),
                    "label": ranking.label, "config": config.config_id},
            setups=(ranking.n if ranking.n is not None else 0),
            expectancy_r=(ranking.pair.baseline_net_expectancy_r
                          if ranking.pair.baseline_net_expectancy_r is not None
                          else Decimal("0")),
            cost_model_version=config.cost_model_version)

    return {
        "stage1_digest": window_digest_value,
        "stage2_digest": pair_digest_value,
        "cells": len(cells),
        "pairs": len(pairs),
        "baseline_cells": len(baseline_rows),
        "scratch_rows": scratch.appended,
        "scratch_digest": scratch.digest(),
        "stage1_hit": stage1_hit,
        "stage2_hit": stage2_hit,
        "cache_dir": str(cache_dir) if cache_dir else None,
    }


def _cells_from_payload(payload):
    """Rebuild `WindowCell`s from a cache entry, so a hit is the same object."""
    return [stage1.WindowCell(
        key=tuple(row["key"]), dimensions=tuple(row["dimensions"]),
        bars_n=row["bars_n"], setups_n=row["setups_n"],
        trades_n=row["trades_n"], n=row["n"],
        n_definition=row["n_definition"],
        setup_density_pct=_dec(row["setup_density_pct"]),
        median_range=_dec(row["median_range"]),
        reference_price=_dec(row["reference_price"]),
        cost_in_price=_dec(row["cost_in_price"]),
        range_to_cost=_dec(row["range_to_cost"]),
        net_range_over_cost=_dec(row["net_range_over_cost"]),
    ) for row in payload]


def _rankings_from_payload(payload):
    """Rebuild `PairRanking`s from a cache entry."""
    out = []
    for row in payload:
        pair = stage2.PairInput(
            symbol=row["symbol"], window_key=tuple(row["window_key"]),
            volume_rank=row["volume_rank"],
            spread_fraction=Decimal(row["spread_fraction"]),
            range_to_cost=Decimal(row["range_to_cost"]),
            atr_pct=Decimal(row["atr_pct"]),
            btc_correlation=Decimal(row["btc_correlation"]),
            baseline_net_expectancy_r=_dec(row["baseline_net_expectancy_r"]))
        out.append(stage2.PairRanking(
            pair=pair, n=row["n"], n_definition=row["n_definition"],
            eligible=row["eligible"], good=row["good"], label=row["label"],
            reasons=tuple(row["reasons"]), rank=row["rank"]))
    return out


def _baselines_from_payload(payload):
    """Rebuild `Baseline`s from a cache entry."""
    return [stage2.Baseline(
        window_key=tuple(row["window_key"]), members=row["members"],
        net_expectancy_r=_dec(row["net_expectancy_r"]),
        positive_members=row["positive_members"], note=row["note"])
        for row in payload]


def _dec(value):
    return None if value is None else Decimal(value)


# ---------------------------------------------------------------------------
# Cache (single-stage helper, kept for callers that only need stage 1)
# ---------------------------------------------------------------------------

def cached_stage1(bars, *, data_class, cost, config, cache_dir,
                  consumer="stage1"):
    """Stage 1 through `RunCache`, keyed on data, code, cost and config.

    A hit is a memo, not a record: it appends no ledger row. The scratch rows
    are the record.

    The guard runs before the cache is consulted, so a refused population is
    refused whether or not a cache entry exists (F-04).
    """
    refuse_holdout(data_class)
    refuse_sealed(bars, context="funnel stage 1")   # D39: before the cache
    cache = RunCache(cache_dir) if cache_dir else RunCache(enabled=False)
    key = stage1_cache_key(bars=bars, cost=cost, config=config,
                           code_sha256=_code_sha256())
    hit = cache.get(key, consumer=consumer)
    if hit is not None:
        return hit, True
    cells = stage1.score_windows(
        bars, data_class=data_class, cost=cost, setup_fn=sweep_setup,
        dimensions=config.dimensions, atr_period=config.atr_period,
        funding_hours=config.funding_hours,
        proximity_minutes=config.funding_proximity_minutes,
        n_definition=config.n_definition)
    payload = {"cells": [c.as_dict() for c in cells],
               "digest": stage1.table_digest(cells)}
    cache.put(key, payload, consumer=consumer)
    return payload, False

def build_parser():
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default=None,
                        help="directory for the tables (default: a temp dir)")
    parser.add_argument("--scratch", default=None,
                        help="scratch ledger path (default: a temp file)")
    parser.add_argument("--config", default=None,
                        help="stage config JSON (default: the shipped one)")
    parser.add_argument("--bars", default=None,
                        help="synthetic bars file; must sit under --fixture-root "
                             "(real market data is refused in FD-1a)")
    parser.add_argument("--fixture-root", default=None,
                        help="the only directory --bars may read from")
    parser.add_argument("--cache-dir", default=None,
                        help="runcache directory (default: off)")
    parser.add_argument("--data-class", default=None, choices=DATA_CLASSES,
                        help="the declared class of the bars; required, and "
                             "only DEVELOPMENT is scored (F-04)")
    parser.add_argument("--check-determinism", action="store_true",
                        help="run twice and fail when the digests differ")
    parser.add_argument("--quiet", action="store_true", help="print nothing")
    return parser


def _resolve_data_class(declared, fixture_class=None):
    """The data class, from the fixture or the flag. Never assumed (F-04).

    The driver used to label its input `DEVELOPMENT` unconditionally, which
    meant a caller could not express a holdout or protected population and the
    guard was never exercised. Now the class must be declared, and an absent
    declaration is refused rather than defaulted.
    """
    if fixture_class is not None:
        return fixture_class
    if declared is None:
        raise DriverError(
            "--data-class is required: the driver does not assume DEVELOPMENT "
            "(F-04). Pass --data-class DEVELOPMENT for a synthetic fixture")
    return DataClass(declared, "declared on the command line")


def fixture_data_class(bars_path):
    """The class a fixture declares for itself, or None.

    A synthetic fixture may carry a sidecar `<bars>.class.json` holding
    `{"data_class": "DEVELOPMENT"}`. That is the "class from the fixture" half
    of F-04: the declaration travels with the data rather than being restated
    on every command line. A sidecar that names a refused class is returned as
    declared, so the guard refuses it rather than the driver silently
    downgrading it.
    """
    sidecar = Path(str(bars_path) + ".class.json")
    if not sidecar.is_file():
        return None
    try:
        payload = json.loads(sidecar.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise DriverError(f"{sidecar} is not valid JSON: {exc}") from None
    if not isinstance(payload, dict) or "data_class" not in payload:
        raise DriverError(f"{sidecar} must be an object with 'data_class'")
    return DataClass(str(payload["data_class"]),
                     f"declared by the fixture {sidecar.name}")


def _refuse_real_bars(path, fixture_root):
    """FD-1a is synthetic only. A path that is not under the fixture root is refused."""
    candidate = Path(path).resolve()
    if fixture_root is None:
        raise DriverError(
            "--bars needs --fixture-root; FD-1a scores synthetic fixtures only "
            "(D34) and there is no flag that reads data/")
    root = Path(fixture_root).resolve()
    if root not in candidate.parents and candidate != root:
        raise DriverError(
            f"--bars {candidate} is outside the fixture root {root}; real "
            f"market data is refused in FD-1a")
    return candidate


def main(argv=None):
    args = build_parser().parse_args(argv)
    out = Path(args.out) if args.out else Path(tempfile.mkdtemp(prefix="fd1a-"))
    scratch_path = (Path(args.scratch) if args.scratch
                    else Path(tempfile.gettempdir()) / "fd1a_scratch_ledger.jsonl")
    config = load_config(args.config)
    fixture_class = None
    if args.bars:
        _refuse_real_bars(args.bars, args.fixture_root)
        fixture_class = fixture_data_class(args.bars)
    data_class = _resolve_data_class(args.data_class, fixture_class)

    first = run_once(out_dir=out, scratch=ScratchLedger(scratch_path, root=ROOT),
                     config=config, data_class=data_class,
                     cache_dir=args.cache_dir)
    if not args.quiet:
        print(f"out            {out}")
        print(f"scratch        {scratch_path}")
        print(f"data class     {data_class.kind}")
        print(f"cache          {args.cache_dir or 'off'}")
        print(f"config         {config.config_id} "
              f"(floor={'unset' if not config.floor_is_set else config.sample_floor}, "
              f"n={'unset' if not config.n_is_set else config.n_definition})")
        print(f"stage1 digest  {first['stage1_digest']}")
        print(f"stage2 digest  {first['stage2_digest']}")
        print(f"cells {first['cells']}  pairs {first['pairs']}  "
              f"scratch rows {first['scratch_rows']}")
        print(stage1.render_table(
            stage1.score_windows(
                make_bars(), data_class=data_class, cost=stage1.CostModel(
                    round_trip_fraction=round_trip_cost(
                        entry_is_maker=True, exit_is_maker=False)),
                setup_fn=sweep_setup, dimensions=config.dimensions,
                atr_period=config.atr_period), limit=12))

    if args.check_determinism:
        second = run_once(out_dir=Path(str(out) + "-b"),
                          scratch=ScratchLedger(
                              Path(str(scratch_path) + ".b"), root=ROOT),
                          config=config, data_class=data_class,
                          cache_dir=args.cache_dir)
        same = (first["stage1_digest"] == second["stage1_digest"]
                and first["stage2_digest"] == second["stage2_digest"])
        if not args.quiet:
            print(f"determinism    {'IDENTICAL' if same else 'DIFFERENT'}")
            print(f"  run1 {first['stage1_digest'][:16]} {first['stage2_digest'][:16]}"
                  f"  cache {'hit' if first['stage1_hit'] else 'miss'}"
                  f"/{'hit' if first['stage2_hit'] else 'miss'}")
            print(f"  run2 {second['stage1_digest'][:16]} {second['stage2_digest'][:16]}"
                  f"  cache {'hit' if second['stage1_hit'] else 'miss'}"
                  f"/{'hit' if second['stage2_hit'] else 'miss'}")
        if not same:
            return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (DriverError, HoldoutRefusal, GuardError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        sys.exit(2)
