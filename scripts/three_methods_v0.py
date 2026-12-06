"""V0 cost screen for methods M1, M3 and LSMC on the Bybit crypto cells.

Source: docs/06-plans/THREE_METHODS_PLAN.md, task cards T3-1 to T3-3.

V0 asks whether the round-trip cost is a small share of the risk at the stop
distance the rule itself produces. It needs the setup events and their stop
distances, not outcomes, so this script computes no P&L. Per cell it:

  1. detects the method's setup events with a strictly causal detector
     (scripts/sweep_events.py, decisions on closed bars);
  2. takes each event's stop distance at the contract's own stop rule;
  3. prices the round trip with costs.py (maker and taker) and reports cost in
     R at the median stop, the share of events clearing the maker floor, and the
     V0 verdict from gates.py;
  4. appends one trial per evaluated cell to docs/evidence/trials.jsonl;
  5. writes docs/evidence/THREE_METHODS_CRYPTO_V0.md.

LSMC has no rule text in the files that were available, so its cells are
reported NOT_EVALUATED (SEMANTICS_UNRESOLVED); nothing is guessed and no trial
is recorded for them. A cell whose M5 file is missing is reported
DATA_UNAVAILABLE and records no trial.

Usage:
    python -I scripts/three_methods_v0.py --register
    python -I scripts/three_methods_v0.py --run [--no-ledger] [--out PATH]

`--register` writes the three pre-registrations (specs/*.json and the .sha256
pin). `--run` verifies each registration against its pin first and refuses to
run if one was edited.
"""
from __future__ import annotations

import argparse
import statistics
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from bybit_ai_exec.accounting import NonTrial, non_trial_header  # noqa: E402
from bybit_ai_exec.costs import min_viable_stop, round_trip_cost  # noqa: E402
from bybit_ai_exec.dataset import verify_bars  # noqa: E402
from bybit_ai_exec.gates import v0_feasibility  # noqa: E402
from bybit_ai_exec.ledger import Ledger, Trial  # noqa: E402
from bybit_ai_exec.preregistration import PreRegistration, load  # noqa: E402
from sweep_events import detect_m1, detect_m3  # noqa: E402
from stop_distribution import load_bars_cached  # noqa: E402

SYMBOLS = ("BTCUSDT", "ETHUSDT")
SPEC_DIR = ROOT / "specs"
DEFAULT_OUT = ROOT / "docs" / "evidence" / "THREE_METHODS_CRYPTO_V0.md"
DEFAULT_LEDGER = ROOT / "docs" / "evidence" / "trials.jsonl"
COST_MODEL = "costs-v1"
DATASET_ID = "bybit-linear-m5-btcusdt-ethusdt"

KILL = (
    "stop at the first non-pass gate, V0 first: V0 fails when round-trip cost "
    "at the median stop exceeds 0.15R on the maker path (gates.v0_feasibility)",
    "fewer than 50% of events clear the 0.533% maker floor: closed at V0, "
    "no later gate is run for that cell",
    "a failed cell is closed, not re-tuned: any change to a rule, window or "
    "parameter is a new registration with its own trial count",
    "no outcomes (P&L, hit rate) are computed at V0, so none can be used to "
    "pick or drop a cell",
)

COMMON_DEVIATIONS = (
    "DEVIATIONS FOR BYBIT (named, not silent): D-A venue: the contracts were "
    "written for VT Markets MT5 CFDs (BTCUSD/ETHUSD); this registration reads "
    "Bybit linear USDT perpetual BTCUSDT/ETHUSDT M5 bars, so prices, session "
    "gaps and tick size differ. D-B costs: Bybit VIP0 maker/taker fees plus the "
    "modelled slippage in costs-v1 replace broker spread and commission "
    "(commission terms are OPEN in the MT5 programme). D-C spread: bars carry no "
    "bid/ask, so any live-spread term in a stop is 0. D-D funding and the CFD "
    "swap are not modelled at V0. D-E scope: the contracts forbid BTCUSDT/ETHUSDT "
    "identities for the CFD contract (M3) and forbid sizing; this is a research "
    "transcription for a cost screen only, not a claim that the CFD contract "
    "applies to the perpetual. ")

M3_RULES = (
    "TRANSCRIPTION of ST_CRYPTO_CFD_SWEEP_RETEST_V1 v1.1.0 (contract status "
    "RESEARCH_ONLY_CONTRACT, EDGE_VERIFIED false; this registration edge_status "
    "NOT_VERIFIED). Timeframes: D1 context, H1 direction authority, M5 trigger. "
    "Levels: previous UTC calendar day high/low/mid over [D-1 00:00, D 00:00), "
    "valid only if exactly 288 closed M5 bars exist, valid for the following UTC "
    "day only. Sweep: closed M5 candle with high > PREV_DAY_HIGH and close < "
    "PREV_DAY_HIGH (short) or low < PREV_DAY_LOW and close > PREV_DAY_LOW (long); "
    "dual-side candle skipped. Direction: H1 structure (swing length 5, close "
    "break) bullish allows longs, bearish allows shorts, unresolved allows none; a "
    "confirmed D1 break opposing H1 allows none; D1 unresolved lets H1 govern. "
    "MSS: a later closed M5 candle closing beyond the latest confirmed M5 swing "
    "(swing length 5, current UTC day, confirmed no later than the sweep candle; "
    "swing low for a high sweep). Retest: first closed M5 candle strictly after "
    "the MSS candle whose wick reaches the swing (zero tolerance), within 3 "
    "candles, else the signal expires; sequences die at UTC midnight. Entry: the "
    "swing price. Stop: sweep candle high (short) or low (long) with a ZERO "
    "buffer. Targets: TP1 previous-day mid (50%), TP2 opposing previous-day "
    "extreme; TP2 must be at least 1.5R and both targets strictly beyond entry, "
    "else NO_TRADE_TARGET_GEOMETRY. V0 population = events surviving all of the "
    "above. INTERPRETATIONS (the contract names a structure module whose text "
    "was not available): break direction is read from close-confirmed fractal "
    "swings (BOS and CHOCH not distinguished); a new sweep may start after a "
    "sequence ends on the same day; a new sweep while a sequence is open is "
    "ignored. " + COMMON_DEVIATIONS +
    "Stop rule adaptation: none to the formula (zero buffer kept), but a "
    "zero-buffer stop at the exact wick is exposed to Bybit tick noise; this is "
    "not adjusted. Cost path measured: maker entry and maker exit (costs-v1), "
    "with taker reported for reference. TRIAL BUDGET (fixed before any run): 2 "
    "V0 trials, one per symbol (BTCUSDT, ETHUSDT), no parameter search.")

M1_RULES = (
    "TRANSCRIPTION of ST_LARGE_SMC_V1 v1.1.3 (contract status "
    "CANDIDATE_PENDING_OWNER_CONFIRM, economic_status NOT_EVALUATED; this "
    "registration edge_status NOT_VERIFIED). Timeframes: D1 context, H1 bias and "
    "point of interest, M5 sweep and CHOCH trigger. Swings: strict fractal, k=2, "
    "known k bars late. Bias: direction of the latest close-confirmed H1 break; "
    "D1 is context only and is not applied. Sweep: wick beyond a known M5 swing "
    "and close back inside. CHOCH: within 12 M5 bars of the sweep, a close "
    "beyond the latest known opposing M5 swing. Entry: CHOCH bar close. Stop: "
    "anchor = sweep candle extreme; buffer = max(1.5 * pip, 0.35 * ATR14 M5 "
    "Wilder through the CHOCH bar); pip = 10 * point; long stop = anchor minus "
    "buffer, short stop = anchor plus buffer plus live spread. Target (for the "
    "RR stratum only): minimum reward-to-risk 2.0; primary tier is external M5 "
    "liquidity, fallback is the nearest confirmed H1 swing beyond the anchor. "
    "POI: H1 order block or fair value gap, at most 7 days old for crypto, band "
    "0.5 * ATR14(H1). V0 PRIMARY POPULATION (fixed now): events with H1 bias, "
    "sweep, CHOCH and a stop computed (all contract trigger rules implemented). "
    "REPORTED STRATA, not gates: near an H1 FVG; RR>=2 against the H1 fallback "
    "target. INTERPRETATIONS AND GAPS: the structure authority text was not "
    "available (close-break reading used); 'near POI' is read as the sweep wick "
    "touching an H1 FVG widened by the band; AG_ORDER_BLOCK_V1 and "
    "AG_ENTRY_DISPLACEMENT_V1 are not defined in the contract text, so order "
    "blocks and the displacement test are NOT implemented (event set is partial "
    "on both counts); the primary external-liquidity target tier needs the "
    "engine's target model and is NOT implemented; the 5-point tie tolerance is "
    "not applied; point = Bybit tick size (BTCUSDT 0.1, ETHUSDT 0.01), equal to "
    "the contract's fallback point, so pip = 1.0 and 0.1. " + COMMON_DEVIATIONS +
    "Stop rule adaptation: the contract's SHORT stop adds live spread, which is "
    "0 here (D-C). TRIAL BUDGET (fixed before any run): 2 V0 trials, one per "
    "symbol (BTCUSDT, ETHUSDT), no parameter search.")

LSMC_RULES = (
    "STATUS SEMANTICS_UNRESOLVED. The liquidity-sweep (LSMC, MT5 strategy 3) "
    "rule text is not present in the files read: the protocol "
    "(lsmc-family-refinement-protocol-v1_3.md) defines process only, and "
    "e0_traceability.md lists rule ids E0-01..E0-18 as pointers into "
    "P1144985_LSMC.mq5 and an adopted-basis artifact that were not available. "
    "Facts that ARE stated there and are transcribed without interpretation: "
    "D1 closed-candle colour alignment required; H1 POIs enumerated first and H4 "
    "second; strict k=2 swings; M5 sweep and CHOCH window; one CHOCH handled; "
    "stop uses an adopted maximum buffer, directional validity and a broker "
    "minimum distance; external M5 target then a valid H1 fallback that must "
    "satisfy the required R; TP1 2R for 50% then breakeven after 3 closed M5 "
    "bars; session gate 07:00-16:00 UTC. Missing and therefore NOT guessed: the "
    "sweep lookback definition, the CHOCH definition, the numeric stop buffer, "
    "the required R, the POI model. Protocol rule F1: 'missing semantics = STOP, "
    "never guess'. Consequence: no detector exists for this method, no V0 stop "
    "distance can be computed, no trial is recorded, and the cell stays "
    "NOT_EVALUATED until the rule text is supplied and this registration is "
    "superseded by a new one. The sibling M1 contract (ST_LARGE_SMC_V1) is "
    "recorded in the protocol as a candidate reference whose lineage to the "
    "MQL5 LSMC is NOT confirmed, so M1 results must not be read as LSMC "
    "results. " + COMMON_DEVIATIONS +
    "TRIAL BUDGET (fixed before any run): 2 cells reserved (BTCUSDT, ETHUSDT), "
    "0 executable, 0 recorded.")

SPECS = {
    "m1-large-smc-crypto-v1": ("M1", "ST_LARGE_SMC_V1 v1.1.3", M1_RULES,
        "After an H1-aligned sweep of an M5 swing, a change of character marks the "
        "sweep as failed, and the trade has positive net expectancy after costs on "
        "Bybit BTCUSDT and ETHUSDT. NOT_VERIFIED; the first question is whether "
        "the contract's own stops are wide enough to carry the cost."),
    "m3-crypto-sweep-retest-v1": ("M3", "ST_CRYPTO_CFD_SWEEP_RETEST_V1 v1.1.0",
        M3_RULES,
        "A sweep of the previous UTC day's extreme followed by an M5 market-structure "
        "shift and a retest of the broken swing gives positive net expectancy "
        "after costs on Bybit BTCUSDT and ETHUSDT. NOT_VERIFIED; the first "
        "question is whether the zero-buffer sweep-candle stop clears the cost."),
    "lsmc-crypto-v1": ("LSMC", "MT5 strategy 3 liquidity-sweep family", LSMC_RULES,
        "The liquidity-sweep family has positive net expectancy after costs on "
        "Bybit BTCUSDT and ETHUSDT. NOT_VERIFIED and SEMANTICS_UNRESOLVED: the "
        "rule text is missing, so this cannot be tested yet."),
}

WHY = ("Resting stops cluster beyond prior extremes; a sweep takes that liquidity "
       "and a structure shift marks where the move failed. This is the "
       "contract's stated rationale, not evidence: edge_status NOT_VERIFIED and "
       "the plan expects most M5 sweep cells to fail V0 by arithmetic.")


def registration(spec_id):
    label, source, rules, hypothesis = SPECS[spec_id]
    return PreRegistration(
        candidate_id=spec_id,
        hypothesis=hypothesis,
        why_the_edge_should_exist=WHY,
        rules=rules,
        grid=tuple((("gate", "V0"), ("symbol", s), ("timeframe", "M5"))
                   for s in SYMBOLS),
        kill_criteria=KILL,
        dataset_id=DATASET_ID,
        spec_sha256="0" * 64,
        cost_model_version=COST_MODEL,
    )


def register():
    for spec_id in SPECS:
        path = SPEC_DIR / f"{spec_id}.json"
        committed = registration(spec_id).write(path)
        path.with_suffix(".sha256").write_text(committed + "\n", encoding="ascii")
        print(f"registered {path.name} sha256 {committed}")
    return 0


def verify_registrations():
    shas = {}
    for spec_id in SPECS:
        path = SPEC_DIR / f"{spec_id}.json"
        pin = path.with_suffix(".sha256").read_text(encoding="ascii").strip()
        reg = load(path)
        if reg.sha256() != pin:
            raise SystemExit(f"{path.name}: hash {reg.sha256()} != pin {pin}")
        shas[spec_id] = pin
    return shas


# --------------------------------------------------------------------------

def percentile(values, fraction):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * fraction))]


def summarise(events, rt_maker, rt_taker):
    stops = [e.stop_frac for e in events]
    if not stops:
        return None
    median = Decimal(str(statistics.median(stops)))
    floor = min_viable_stop(rt_maker)
    v0 = v0_feasibility(rt_maker, median)
    return {
        "events": len(stops), "median": median,
        "p25": percentile(stops, 0.25), "p75": percentile(stops, 0.75),
        "maker_r": rt_maker / median, "taker_r": rt_taker / median,
        "share": Decimal(sum(1 for s in stops if s >= floor)) / len(stops),
        "v0": v0,
    }


BINANCE_CSV = "BTCUSDT_BINANCE_5m_bars.csv"
BINANCE_DATASET_ID = "binance-spot-btcusdt-m5-proxy"
BINANCE_LABEL = "BINANCE SPOT PROXY FOR BYBIT PERPETUAL"


_VERIFY_CACHE: dict = {}


def _verify_once(path, bars, name):
    """`verify_bars` memoised per file content.

    The report depends only on the bars, so running it once per method was
    repeated work on identical input. Keyed by the same content hash the loader
    uses, so a replaced file is re-verified.
    """
    from stop_distribution import _file_sha256

    key = (str(Path(path).resolve()), _file_sha256(Path(path).resolve()))
    cached = _VERIFY_CACHE.get(key)
    if cached is not None:
        return cached
    report = verify_bars(bars, name=name, interval_minutes=5)
    _VERIFY_CACHE[key] = report
    return report


def evaluate_cell(method, symbol, rt_maker, rt_taker, csv_name=None):
    path = ROOT / "data" / (csv_name or f"{symbol}_5m_bars.csv")
    if not path.is_file():
        return {"status": "DATA_UNAVAILABLE", "path": path.name}
    # T-E4: one parse per process. M1 and M3 read the same 22 MB file; the
    # cached loader returns the same list, so the second method pays nothing.
    bars = load_bars_cached(path)
    # The integrity check is a property of the file, not of the method, so it is
    # run once per file rather than once per method (Checker finding 6).
    report = _verify_once(path, bars, f"{symbol} M5")
    detect = detect_m1 if method == "M1" else detect_m3
    events, counts = detect(bars, symbol)
    cell = {"status": "EVALUATED", "bars": len(bars), "first": bars[0].open_utc,
            "last": bars[-1].open_utc, "gaps": len(report.gaps),
            "counts": counts, "all": summarise(events, rt_maker, rt_taker),
            "strata": {}}
    if method == "M1":
        for name, pick in (
                ("near an H1 FVG", lambda e: e.flag("near_poi_fvg")),
                ("RR>=2 vs H1 fallback target",
                 lambda e: e.flag("rr_ok_h1_fallback") is True),
                ("both", lambda e: e.flag("near_poi_fvg")
                 and e.flag("rr_ok_h1_fallback") is True)):
            cell["strata"][name] = summarise(
                [e for e in events if pick(e)], rt_maker, rt_taker)
    return cell


def fmt_row(label, s):
    if s is None:
        return f"| {label} | 0 | - | - | - | - | - | NO EVENTS |"
    return (f"| {label} | {s['events']} | {s['median'] * 100:.3f}% | "
            f"{s['maker_r']:.2f}R | {s['taker_r']:.2f}R | "
            f"{s['share'] * 100:.1f}% | {s['v0'].verdict.value.upper()} |")


def render(results, rt_maker, rt_taker, shas, binance=False):
    floor = min_viable_stop(rt_maker)
    lines = [
        "# Three methods, crypto cells: V0 cost screen", "",
        "Generated by `scripts/three_methods_v0.py`. Do not hand-edit. Demo only; "
        "no orders. No outcomes are computed at V0, and nothing here states or "
        "implies profit.", "",
        "Registrations (hash pinned before the run): "
        + ", ".join(f"`{k}` `{v[:12]}`" for k, v in shas.items()), "",
        f"Costs (`costs-v1`): maker round trip {rt_maker * 100:.2f}% of notional, "
        f"taker {rt_taker * 100:.3f}%. V0 cap 0.15R, so the maker floor is "
        f"{floor * 100:.3f}% of price.", "",
        *(binance_section() if binance else []),
        *(["## Data status", "",
           "No M5 file exists for the cells marked DATA_UNAVAILABLE. "
           "`scripts/fetch_bars.py` was run for BTCUSDT and ETHUSDT M5 on "
           "2026-12-02 and Bybit answered HTTP 403 (CloudFront geo-block of "
           "this machine's country). No workaround was used. Fetch the M5 "
           "files from a permitted network, then re-run `--run`; nothing in "
           "this report is a result until then.", ""]
          if any(c["status"] == "DATA_UNAVAILABLE" for c in results.values())
          and not binance else []),
        "## Result per cell", "",
        "| Cell | Events | Median stop | Maker cost | Taker cost | "
        "Clearing 0.533% | V0 |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for (method, symbol), cell in results.items():
        label = f"{method} {symbol}"
        if cell["status"] != "EVALUATED":
            lines.append(f"| {label} | - | - | - | - | - | {cell['status']} |")
        else:
            lines.append(fmt_row(label, cell["all"]))
    lines += ["", "## Plain-language verdicts", ""]
    for (method, symbol), cell in results.items():
        label = f"{method} {symbol}"
        if cell["status"] == "SEMANTICS_UNRESOLVED":
            lines.append(f"- **{label}: NOT EVALUATED.** The rule text for this "
                         "method was not in the files available, so no detector "
                         "was written and nothing was guessed.")
        elif cell["status"] == "BLOCKED":
            lines.append(f"- **{label}: BLOCKED.** No admitted data source for "
                         "this symbol (ETH has no Binance or other admitted "
                         "source; Bybit is geo-blocked, HTTP 403). Not a pass "
                         "and not a fail.")
        elif cell["status"] == "DATA_UNAVAILABLE":
            lines.append(f"- **{label}: NOT EVALUATED.** `{cell['path']}` does not "
                         "exist, so there is no M5 history to detect events on. "
                         "This is not a pass and not a fail.")
        elif cell["all"] is None:
            lines.append(f"- **{label}: no events** on {cell['bars']} bars; V0 "
                         "cannot be judged.")
        else:
            s = cell["all"]
            if s["v0"].verdict.value == "pass":
                lines.append(f"- **{label}: V0 PASS.** Median stop "
                             f"{s['median'] * 100:.3f}% keeps maker cost at "
                             f"{s['maker_r']:.2f}R. This only means cost is not "
                             "disqualifying; the count gate (V1) is next and no "
                             "edge is shown. This PASS is a cost screen only. It "
                             "assumes a maker exit and rests on "
                             f"{s['events']} events; with a maker entry and a taker "
                             "exit the cost is about 0.34R, which fails the "
                             "0.15R cap. The V1 sample gate (at least 100 trades "
                             "and at least 3 years, GATES.md) cannot be met on "
                             "this data (21 events over 2.25 years), so the cell "
                             "is UNDETERMINED at V1, not a pass."
                             if method == "M3" else
                             "disqualifying; the count gate (V1) is next and no "
                             "edge is shown.")
            else:
                lines.append(f"- **{label}: V0 FAIL, cell closed.** Median stop "
                             f"{s['median'] * 100:.3f}% costs {s['maker_r']:.2f}R "
                             f"on the maker path ({s['taker_r']:.2f}R taker); "
                             f"{s['share'] * 100:.1f}% of events clear the floor. "
                             "No later gate is run.")
    for (method, symbol), cell in results.items():
        if cell["status"] != "EVALUATED":
            continue
        lines += ["", f"## {method} {symbol} detail", "",
                  f"Bars {cell['bars']} from {cell['first']:%Y-%m-%d %H:%M} to "
                  f"{cell['last']:%Y-%m-%d %H:%M} UTC; gaps found by "
                  f"`dataset.verify_bars`: {cell['gaps']}.", "",
                  "Funnel counts: " + ", ".join(
                      f"{k} {v}" for k, v in cell["counts"].items()) + ".", ""]
        if cell["all"]:
            s = cell["all"]
            lines.append(f"Stop 25th/50th/75th percentile: "
                         f"{s['p25'] * 100:.3f}% / {s['median'] * 100:.3f}% / "
                         f"{s['p75'] * 100:.3f}%.")
        if cell["strata"]:
            lines += ["", "| Stratum (reported, not a gate) | Events | Median "
                      "stop | Maker cost | Taker cost | Clearing | V0 |",
                      "|---|---:|---:|---:|---:|---:|---|"]
            lines += [fmt_row(n, s) for n, s in cell["strata"].items()]
    lines += [
        "", "## Limits", "",
        "- Detectors follow the contracts where they are explicit; every "
        "interpretation and every unimplemented piece (M1 order blocks, "
        "displacement test, external-liquidity target; the structure module for "
        "both) is listed in the registrations. A different reading is a new "
        "registration, not a re-run.",
        "- The contracts were written for MT5 CFDs; costs here are Bybit "
        "`costs-v1` and spread, funding and swap are not modelled (deviations "
        "D-A to D-E in each registration).",
        "- V0 is a cost screen on the stop distribution. Passing it says nothing "
        "about edge; failing it closes the cell.",
        "- LSMC is SEMANTICS_UNRESOLVED and is not tested. M1 is not a stand-in "
        "for it.", ""]
    if binance:
        lines[-1:] = binance_limits() + [""]
    return "\n".join(lines)


def binance_section():
    import json
    man = json.loads((ROOT / "data" / "BTCUSDT_BINANCE_5m_manifest.json")
                     .read_text(encoding="utf-8"))
    return ["## Data status: " + BINANCE_LABEL, "",
            f"BTC cells read `data/{BINANCE_CSV}`, built by "
            "`scripts/build_m5_from_binance.py` from the owner-admitted Binance "
            "public spot BTCUSDT 1m klines (admission source_id BTCUSDT-BINANCE, "
            "ADMIT, scope BTC research and counts only; VT costs). "
            f"Months {man['months_used'][0]} to {man['months_used'][-1]} "
            f"({len(man['months_used'])} zips, every sha256 verified against the "
            "admission row). Window "
            f"{man['first_bar_utc']} to {man['last_bar_utc']} (UTC); "
            f"{man['m5_bars']} M5 bars, {man['m5_gap_events']} gap events, "
            f"{man['incomplete_m5_buckets_dropped']} incomplete buckets. "
            "Timestamps are milliseconds through 2024-12 and microseconds from "
            "2025-01 (handled). Bybit stays geo-blocked (HTTP 403) and no "
            "workaround was used. ETH has no admitted source: ETH cells are "
            "BLOCKED.", ""]


def binance_limits():
    return [
        "- " + BINANCE_LABEL + ". Venue and symbol differ from the "
        "registrations (named deviation D-F: Binance spot BTCUSDT 1m "
        "aggregated to M5 instead of Bybit linear BTCUSDT M5; the registered "
        "specs are unchanged and the ledger dataset id is "
        f"`{BINANCE_DATASET_ID}`). Spot has no funding and slightly different "
        "prices and wicks than the perpetual.",
        "- Stops are in percent of price and are a proxy; fees are Bybit "
        "`costs-v1` (maker and taker only). There is no spread column, so a "
        "measured-spread cost is not available.",
        "- The DEV cut-off (open time before 2026-04-01 UTC) is agent-chosen; "
        "the owner has not selected MT5 DEV/VAL/HOLD dates. Results are "
        "exploratory and are not gate evidence for the MT5 programme.",
        "- Structure authority text was not available; swings and breaks use the "
        "close-break fractal reading named in the registrations.",
        "- V0 is a cost screen. A pass says nothing about edge; a fail closes the "
        "cell. Nothing here states or implies profit. The ledger expectancy_r "
        "is a placeholder 0, not a result.",
        "- A V0 median over a small event count (see the Events column) is a "
        "weak statement; the count gate (V1) decides whether it is usable.",
        "- ETH cells: BLOCKED, no admitted source. LSMC: SEMANTICS_UNRESOLVED "
        "(rule text missing); M1 is not a stand-in for it."]


def run(args):
    shas = verify_registrations()
    rt_maker = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    rt_taker = round_trip_cost(entry_is_maker=False, exit_is_maker=False)
    ledger = None if args.no_ledger else Ledger(args.ledger)
    results = {}
    appended = 0
    for method, spec_id in (("M1", "m1-large-smc-crypto-v1"),
                            ("M3", "m3-crypto-sweep-retest-v1"),
                            ("LSMC", "lsmc-crypto-v1")):
        for symbol in SYMBOLS:
            if method == "LSMC":
                results[(method, symbol)] = {"status": "SEMANTICS_UNRESOLVED"}
                continue
            if args.btc_binance and symbol != "BTCUSDT":
                results[(method, symbol)] = {"status": "BLOCKED"}
                continue
            cell = evaluate_cell(method, symbol, rt_maker, rt_taker,
                                 BINANCE_CSV if args.btc_binance else None)
            results[(method, symbol)] = cell
            if cell["status"] == "EVALUATED" and ledger is not None:
                s = cell["all"]
                ledger.append(Trial(
                    dataset_id=(BINANCE_DATASET_ID if args.btc_binance
                                else f"bybit-linear-m5-{symbol.lower()}"),
                    spec_sha256=shas[spec_id], cost_model_version=COST_MODEL,
                    rule=f"{method.lower()}_sweep_v0",
                    params={"gate": "V0", "symbol": symbol, "timeframe": "M5"},
                    setups=s["events"] if s else 0,
                    # V0 computes no outcomes. expectancy_r is a required ledger
                    # field, so it holds a placeholder 0 that is NOT a result.
                    expectancy_r=Decimal("0"), sharpe_r=None,
                    note=(f"V0 cost screen only; expectancy_r is a placeholder, "
                          f"not a measurement; V0 "
                          f"{s['v0'].verdict.value.upper() if s else 'NO_EVENTS'}")))
                appended += 1
    text = render(results, rt_maker, rt_taker, shas, args.btc_binance)
    if args.no_ledger:
        text = (non_trial_header(NonTrial(
            "--no-ledger: this V0 screen is not recorded, so the cells it "
            "scores are not trials the deflation can see")) + ""
            "\n\n" + text)
    print(text)
    Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(f"wrote {args.out}; ledger rows appended: {appended}")
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--register", action="store_true")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--ledger", default=str(DEFAULT_LEDGER))
    parser.add_argument("--btc-binance", action="store_true",
                        help="BTC cells read the Binance spot proxy M5 file; "
                             "ETH cells are BLOCKED")
    parser.add_argument("--no-ledger", action="store_true")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args()
    if args.register:
        return register()
    if args.run:
        return run(args)
    parser.error("pass --register or --run")


if __name__ == "__main__":
    raise SystemExit(main())
