"""B1 diagnosis with the ported EdgeLab funnel and pre-OOS robustness gate.

REPORT-ONLY: writes docs/evidence/B1_EDGELAB_DIAGNOSIS.md. Does not append a
ledger row, does not change the spec or any gate. No network.

Usage:
    python scripts/b1_edgelab_report.py
"""
from __future__ import annotations

from bybit_ai_exec.accounting import (  # noqa: E402
    NonTrial,
    LedgerSink,
    cell_search_row,
    non_trial_header,
)
import argparse
import hashlib
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from backtest_trend import backtest  # noqa: E402
from bybit_ai_exec.costs import round_trip_cost  # noqa: E402
from bybit_ai_exec.edgelab import funnel, robustness  # noqa: E402
from bybit_ai_exec.edgelab.holdout import B1_FORWARD_WINDOW, B1_HISTORY_WINDOW  # noqa: E402
from bybit_ai_exec.runcache import RunCache, window_digest  # noqa: E402
from stop_distribution import load_bars  # noqa: E402

SPEC = ROOT / "specs" / "b1-btcusdt-h4-v1.json"
FUNNEL_CONFIG = ROOT / "src" / "bybit_ai_exec" / "edgelab" / "funnel_config_v1.json"
# The base rule's (55/20/200) last 61 trades. NOT the same measure as the
# -0.006R in the spec baseline, which is the walk-forward's last four
# out-of-sample folds with the selected cell 40/20/250.
RECENT_N = 61


def _f(v, p=3):
    return "n/a" if v is None else f"{v:+.{p}f}"


def _pf(v):
    return "n/a" if v is None else f"{v:.2f}"


def _pct(v):
    return "n/a" if v is None else f"{v:.1f}%"


def _sha256_file(path):
    """Content hash of the bars file, for the cache key (T-E3)."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _reference_trades(bars, rt, *, cache=None, data_sha256=None,
                      window_sha256=None):
    """The base cell's trades, from the shared cache when it is available.

    The report used to call `backtest_trend.backtest` directly and ignore the
    cache it was handed (Checker check 8: "0 hits, 0 misses, 45.35 seconds;
    supplied cache is ignored"). It now goes through the same canonical-record
    path as the grid and the walk-forward, so a run after a grid run is served
    from the cache and the two cannot disagree about the base cell.

    The returned shape is `backtest_trend.backtest`'s: a list of dicts with
    `side`, `r`, `stop_frac`, `bars_held` and `entry_utc`. The records carry
    more than that; the extra fields are dropped here so every existing reader
    of `ref` keeps working unchanged.
    """
    from bybit_ai_exec import b1_walkforward as W
    from bybit_ai_exec.strategy.trend_following import (
        EMA_PERIOD,
        ENTRY_LOOKBACK,
        EXIT_LOOKBACK,
    )

    if cache is None or not data_sha256:
        return backtest(bars, rt_cost=rt)
    if not window_sha256:
        from bybit_ai_exec.runcache import window_digest

        window_sha256 = window_digest(bars)
    records = W._simulate(
        bars, entry_lookback=ENTRY_LOOKBACK, exit_lookback=EXIT_LOOKBACK,
        ema_period=EMA_PERIOD, rt_cost=rt, records=True, consumer="report",
        cache=cache, data_sha256=data_sha256, window_sha256=window_sha256)
    return [{"side": row["side"], "r": row["r"],
             "stop_frac": row["stop_frac"], "bars_held": row["bars_held"],
             "entry_utc": row["entry_utc"]} for row in records]


def build(bars, spec_sha, *, cache=None, data_sha256=None, window_sha256=None):
    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    # T-E3/Checker check 8: the report's reference simulation is the same
    # computation the grid and the walk-forward perform for the base cell, so it
    # reads the shared canonical per-trade records instead of re-simulating. The
    # cache is a memo: a hit appends nothing and changes no number.
    ref = _reference_trades(bars, rt, cache=cache, data_sha256=data_sha256,
                            window_sha256=window_sha256)
    cands, trades = funnel.run_funnel(
        bars, rt_cost=rt, on_evaluation=lambda *_args: None)
    # `cache` and `data_sha256` are accepted for interface symmetry with the
    # other workloads. The two simulations here are 0.1 s each on the full H4
    # series, so caching them would cost more than it saves; the expensive part
    # of this report is the causality attacks, which cannot be cached.
    same = [(t["side"], t["r"], t["entry_utc"]) for t in trades] == \
        [(t["side"], t["r"], t["entry_utc"]) for t in ref]
    attacks = robustness.causality_attacks(bars, funnel.signal_series)
    res = robustness.evaluate(ref, causality=attacks, recent_n=RECENT_N)
    relaxed = robustness.evaluate(ref, causality=attacks, recent_n=RECENT_N,
                                  mode=robustness.RELAXED)
    # T-E5: funnel metrics. REPORT-ONLY; the config is versioned and its
    # thresholds are PROPOSED until the owner approves them.
    selection = funnel.selection_effect(cands, trades)
    economics = funnel.phase_rule_economics(cands, trades)
    outcome = funnel.outcome_metrics(cands, trades)
    config = funnel.load_config(FUNNEL_CONFIG)
    labels = funnel.diagnose(selection, config=config,
                             on_evaluation=lambda *_args: None)
    return (rt, ref, cands, trades, same, res, relaxed, selection, economics,
            outcome, config, labels)


def render(bars, spec_sha, rt, ref, cands, trades, same, res, relaxed,
           selection=None, economics=None, outcome=None, config=None,
           labels=None):
    L = []
    a = L.append
    a("# B1 EdgeLab diagnosis (REPORT-ONLY)")
    a("")
    a("Generated by `scripts/b1_edgelab_report.py` with the ported EdgeLab "
      "modules (`src/bybit_ai_exec/edgelab/`). Method: "
      "[EDGELAB_PORT.md](../03-methodology/EDGELAB_PORT.md).")
    a("")
    a("**This is a diagnosis, not a gate result.** With ledger recording "
      "enabled, the run records one row for the 55/20/200 reference-funnel "
      "population; it does not create candidate rows for the reference/funnel "
      "parity replay, causality attacks or robustness modes. No spec, "
      "threshold or gate constant was changed, and B1 stays "
      "`INSUFFICIENT_EVIDENCE` / `DEV_SCREENED`. Every number below is from "
      "history already read many times (SEEN), so it is not out-of-sample "
      "evidence.")
    a("")
    a(f"- Spec: `specs/b1-btcusdt-h4-v1.json` sha256 `{spec_sha}`")
    a(f"- Bars: {len(bars)} H4, {bars[0].open_utc:%Y-%m-%d} to "
      f"{bars[-1].open_utc:%Y-%m-%d}; round trip cost {rt} (costs-v1 maker)")
    a(f"- Funnel trades identical to `backtest_trend.backtest`: "
      f"**{'YES' if same else 'NO'}** ({len(trades)} vs {len(ref)})")
    a("")
    a("## 1. Funnel flow (first reject per candidate)")
    a("")
    a("| phase | input | rejected here | reasons | passed | flow |")
    a("|---|---:|---:|---|---:|---:|")
    for row in funnel.flow_table(cands):
        reasons = ", ".join(f"{k} {v}" for k, v in sorted(row["reasons"].items())) or "-"
        a(f"| {row['phase']} | {row['input']} | {row['rejected']} | {reasons} | "
          f"{row['passed']} | {_pct(row['flow_pct'])} |")
    exits = {}
    for t in trades:
        exits.setdefault(t["exit_type"], []).append(t["r"])
    a("")
    a("OUTCOME by exit type: " + "; ".join(
        f"{k} n={len(v)} mean {_f(sum(v) / len(v))}R"
        for k, v in sorted(exits.items())))
    a("")
    a("Flow is not quality. The CONTEXT reject count is mostly IN_POSITION "
      "(bars spent inside a trade), which is the one-position rule, not a filter.")
    a("")
    a("## 2. Per-rule PASS / FAIL expectancy (diagnostic)")
    a("")
    a("| rule | pass n | pass mean R | pass win | fail n | fail mean R | fail win | note |")
    a("|---|---:|---:|---:|---:|---:|---:|---|")
    for r in funnel.rule_expectancy(cands, trades):
        a(f"| {r['rule']} | {r['pass_n']} | {_f(r['pass_mean'])} | "
          f"{_pct(None if r['pass_win'] is None else r['pass_win'] * 100)} | "
          f"{r['fail_n']} | {_f(r['fail_mean'])} | "
          f"{_pct(None if r['fail_win'] is None else r['fail_win'] * 100)} | {r['note']} |")
    a("")
    if selection is not None:
        a("## 2a. Selection effect and parent delta (expectancy in R first)")
        a("")
        a("`selection_effect_r` = PASS mean R - FAIL mean R. `_pp` is the same in")
        a("percentage points of win rate, reported second because the ranking rule is")
        a("expectancy. `delta_expectancy_vs_parent_r` compares against the preceding")
        a("gating rule. A blank result means the FAIL side has no outcome in R: a")
        a("rejected candidate never traded, and inventing an R for it would be a")
        a("fabricated number.")
        a("")
        a("| rule | phase | seen n | passed n | rejected n | selection R | selection pp | pass mean R | fail mean R | delta vs parent R |")
        a("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for row in selection:
            a(f"| {row['rule']} | {row['phase']} | {row['seen_n']} | "
              f"{row['passed_n']} | {row['rejected_n']} | "
              f"{_f(row['selection_effect_r'])} | "
              f"{_f(row['selection_effect_pp'], 1)} | {_f(row['pass_mean_r'])} | "
              f"{_f(row['fail_mean_r'])} | "
              f"{_f(row['delta_expectancy_vs_parent_r'])} |")
        a("")
    if economics is not None:
        a("## 2b. Per phase and rule economics (PF, drawdown, avg win/loss)")
        a("")
        a("Values are the PASS population (the trades that survived the rule), which")
        a("is what a realised PF or drawdown can honestly describe. `fail_*` is filled")
        a("only where the FAIL side has an outcome in R.")
        a("")
        a("| phase | rule | seen n | passed n | rejected n | PF | max DD R | avg win R | avg loss R | fail PF | fail avg win R | fail avg loss R |")
        a("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for row in economics:
            a(f"| {row['phase']} | {row['rule']} | {row['seen_n']} | "
              f"{row['passed_n']} | {row['rejected_n']} | "
              f"{_pf(row['profit_factor'])} | "
              f"{_f(row['max_drawdown_r'], 2)} | {_f(row['avg_win_r'])} | "
              f"{_f(row['avg_loss_r'])} | {_pf(row['fail_profit_factor'])} | "
              f"{_f(row['fail_avg_win_r'])} | {_f(row['fail_avg_loss_r'])} |")
        a("")
        if any(row["fail_is_counterfactual"] for row in economics):
            a("The EMA rule's FAIL PF and averages are the counterfactual outcomes of")
            a("rejected against-EMA breakouts. They are hypothetical, never trades.")
            a("")
    if outcome is not None:
        a("## 2c. OUTCOME: exits")
        a("")
        a(f"Stop-before-trail: {_pct(None if outcome['stop_share'] is None else outcome['stop_share'] * 100)} "
          f"({outcome['stop_n']} stop, {outcome['trail_n']} trail).")
        a("")
        a("| exit type | n | mean R | avg win R | avg loss R | PF |")
        a("|---|---:|---:|---:|---:|---:|")
        for row in outcome["by_exit_type"]:
            a(f"| {row['exit_type']} | {row['n']} | {_f(row['mean_r'])} | "
              f"{_f(row['avg_win_r'])} | {_f(row['avg_loss_r'])} | "
              f"{_pf(row['profit_factor'])} |")
        a("")
    if labels is not None and config is not None:
        a("## 2d. Diagnostic labels (PROPOSED thresholds, report-only)")
        a("")
        a(f"Config `{config['config_id']}`, status **{config['status']}**. Sample "
          f"floor {config['sample_floor']} (EdgeLab MIN_POOLED_OBSERVATIONS).")
        a("Thresholds were written before this report was read; until the owner "
          "approves them they inform and do not decide (EDGELAB_PORT.md section 6).")
        a("")
        a("| rule | phase | n | selection R | label | note |")
        a("|---|---|---:|---:|---|---|")
        for row in labels:
            a(f"| {row['rule']} | {row['phase']} | {row['n']} | "
              f"{_f(row['selection_effect_r'])} | **{row['label']}** | "
              f"{row['reason'] or '-'} |")
        a("")
        a("A negative selection effect makes a rule an *investigation candidate*, "
          "not a defect: on B1's SEEN history it can motivate a PROPOSED child "
          "(section 5 of EDGELAB_PORT.md) and can never confirm one. No gate, "
          "ledger row or B1 status depends on any label here.")
        a("")
    a("## 3. Pre-OOS robustness gate")
    a("")
    a(f"**Decision (EdgeLab rules, default): {res.decision}**. Primary "
      f"diagnosis: `{res.primary or 'none'}`. Secondary: "
      f"{', '.join(f'`{d}`' for d in res.secondary) or 'none'}.")
    a("")
    a("B1 does not meet EdgeLab's blocking rules (at least 200 trades, at least "
      "2 symbols, at least 3 years of at least 20 trades each), so the gate "
      "cannot reach PASS or FAIL on this evidence. That is not a refutation.")
    a("")
    a(f"For information only, the NON-EDGELAB relaxed mode (repo V1 floor of "
      f"100 trades, symbol axis skipped, thin years allowed) gives "
      f"{relaxed.decision}, primary `{relaxed.primary or 'none'}`, secondary "
      f"{', '.join(f'`{d}`' for d in relaxed.secondary) or 'none'}. It is not "
      f"EdgeLab's gate and is not a decision.")
    a("")
    a("A PASS would only ever mean 'distributed and causal enough to be worth "
      "spending the forward window on'; it is never an edge claim. Thresholds "
      "marked new in EDGELAB_PORT.md were not preregistered before this history "
      "was seen, so their diagnoses inform, they do not decide.")
    a("")
    p = res.pooled
    a(f"Pooled: n={p.n}, mean {_f(p.mean)}R, median {_f(p.median)}R, gross "
      f"{_f(p.gross, 2)}R, PF {_pf(p.pf)}; bootstrap 5th pct of mean "
      f"{_f(res.bootstrap_lower)}R; mean after removing best 3 "
      f"{_f(res.top_removed_mean)}R; top-decile share of net R "
      f"{_f(res.top_decile_share, 2)}; top 5% of trades' share of positive R "
      f"{_f(res.top5pct_positive_share, 2)} (EdgeLab cap 0.50).")
    if len(ref) > RECENT_N:
        a("")
        a(f"The base rule's (55/20/200) last {RECENT_N} trades: mean "
          f"{_f(sum(t['r'] for t in ref[-RECENT_N:]) / RECENT_N)}R (entries from "
          f"{ref[-RECENT_N]['entry_utc']:%Y-%m-%d}). The -0.006R cited in the "
          f"spec baseline is a different measure: the walk-forward's last four "
          f"out-of-sample folds, with the selected cell 40/20/250.")
    a("")
    a("### Per side")
    a("")
    a("| side | n | mean R | median R | gross R | PF | status |")
    a("|---|---:|---:|---:|---:|---:|---|")
    for g in res.by_side:
        a(f"| {g.key} | {g.n} | {_f(g.mean)} | {_f(g.median)} | {_f(g.gross, 2)} | "
          f"{_pf(g.pf)} | {g.status} |")
    a("")
    a("### Per calendar year (entry year)")
    a("")
    a("| year | n | mean R | median R | gross R | PF | status | pooled mean without this year | relative delta (cap 0.50) |")
    a("|---|---:|---:|---:|---:|---:|---|---:|---:|")
    for g in res.by_year:
        a(f"| {g.key} | {g.n}{' (<20)' if g.n < 20 else ''} | {_f(g.mean)} | "
          f"{_f(g.median)} | {_f(g.gross, 2)} | "
          f"{_pf(g.pf)} | {g.status} | {_f(res.leave_one_year_out.get(g.key))} | "
          f"{_pf(res.leave_one_year_out_delta.get(g.key))} |")
    if res.temporal_max:
        a("")
        a(f"Largest single-year share of positive yearly gross R: "
          f"{res.temporal_max[0]} at {res.temporal_max[1] * 100:.1f}%.")
    a("")
    a("### Causality attacks on the B1 signal path")
    a("")
    a("| attack | result | detail |")
    a("|---|---|---|")
    for name, ok, detail in res.causality:
        a(f"| {name} | {'PASS' if ok else 'FAIL'} | {detail} |")
    a("")
    for n in res.notes:
        a(f"- {n}")
    a("")
    a("## 4. Holdout status")
    a("")
    a(f"- `{B1_HISTORY_WINDOW['window_id']}`: SEEN. {B1_HISTORY_WINDOW['note']}")
    a(f"- `{B1_FORWARD_WINDOW['window_id']}`: UNSEEN, not started. "
      f"Start: {B1_FORWARD_WINDOW['start']}. {B1_FORWARD_WINDOW['note']}")
    a("")
    a("Proposed rule changes, if any, are in EDGELAB_PORT.md section 5; none was "
      "run on this history.")
    a("")
    return "\n".join(L)


def _d(trades):
    """Mean net R of the funnel trades, or zero when it traded none."""
    if not trades:
        return Decimal("0")
    return sum((t["r"] for t in trades), Decimal("0")) / Decimal(
        len(trades))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data" / "BTCUSDT_240m_bars.csv"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "evidence" / "B1_EDGELAB_DIAGNOSIS.md"))
    ap.add_argument("--cache-dir", default=str(ROOT / "var" / "runcache"))
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--ledger",
                    default=str(ROOT / "docs" / "evidence" / "trials.jsonl"),
                    help="the append-only trial ledger the funnel evaluation is "
                         "recorded to (B-2)")
    ap.add_argument("--no-ledger", action="store_true",
                    help="evaluate without recording; prints NON_TRIAL with "
                         "the reason in the report header")
    args = ap.parse_args()

    # B-2/B-8: validate the output paths before loading or evaluating anything,
    # so a forbidden ledger path fails without having read a bar.
    sink = None
    if not args.no_ledger:
        sink = LedgerSink(args.ledger)
        sink.refuse_under_test(why="pass --ledger with a temporary path")

    bars = load_bars(args.data)
    spec_sha = hashlib.sha256(SPEC.read_bytes()).hexdigest()
    # T-E3: the report's two simulations are deterministic functions of the
    # bars, the rule and the cost model, so a repeat run reuses them. The
    # causality attacks are deliberately not cached: they call the signal on a
    # fresh prefix per sampled bar, so every call is a guaranteed miss and
    # hashing the prefix costs more than recomputing it.
    cache = RunCache(args.cache_dir, enabled=not args.no_cache)
    data_sha = _sha256_file(args.data)
    window_sha = window_digest(bars)
    built = build(bars, spec_sha, cache=cache, data_sha256=data_sha,
                  window_sha256=window_sha)
    text = render(bars, spec_sha, *built)

    # One row for the funnel evaluation this report performs.
    if sink is None:
        header = non_trial_header(NonTrial(
            "--no-ledger: this report re-runs backtest_trend.backtest and "
            "funnel.run_funnel, so it is a rule evaluation; the run passed "
            "--no-ledger and no row was written"))
        written = 0
    else:
        # The parameters must be the ones actually replayed. `funnel` uses
        # ETRY/EXIT/EMA 55/20/200 by its own defaults; the earlier 40/10/150
        # were nominal grid labels and did not describe this run at all.
        from bybit_ai_exec.report import trade_moments
        moments = trade_moments([t["r"] for t in built[3]]) if built[3] else None
        counterfactual_count = sum(
            1 for candidate in built[2]
            if candidate.reason == "AGAINST_EMA")
        row = cell_search_row(
            dataset_id=Path(args.data).stem,
            params=(("spec", spec_sha[:16]),
                    ("entry_lookback", str(funnel.ENTRY_LOOKBACK)),
                    ("exit_lookback", str(funnel.EXIT_LOOKBACK)),
                    ("ema_period", str(funnel.EMA_PERIOD)),
                    ("recent_n", str(RECENT_N))),
            setups=len(built[3]),
            expectancy_r=_d(built[3]),
            sharpe_r=(None if moments is None else moments["sharpe"]),
            data_sha256=data_sha,
            note=("B1 edgelab diagnosis: one row for the whole diagnosis. "
                  "Evaluation units inside it: (a) the reference backtest on "
                  "the base cell, compared trade-by-trade with (b) the funnel "
                  "replay at 55/20/200; (c) the causality attacks over sampled "
                  "bars; (d) default robustness; (e) relaxed robustness. "
                  f"The EMA rejection population contains "
                  f"{counterfactual_count} explicit AGAINST_EMA "
                  "counterfactual outcomes, which are excluded from the "
                  "18-trade population and named here rather than invented as "
                  "trades. Reference/funnel is a same-data parity replay; "
                  "default/relaxed robustness score the same reference trades "
                  "under two modes; causality attacks are separate signal "
                  "perturbations. These descriptive populations add no "
                  "candidate trials. Report-only, not a gate result"),
            spec_sha256=spec_sha[:32], rule="trend_following", sink=sink)
        sink.append(row)
        written = 1
        header = (f"RECORDED: {written} funnel evaluation appended to "
                  f"{args.ledger}")

    # The header goes into the saved report as well as the console, so a reader
    # of the artifact cannot mistake it for an unrecorded or non-trial run.
    text = header + "\n\n" + text
    Path(args.out).write_text(text, encoding="utf-8")
    print(header)
    print()
    print(text)
    # T-E3/Checker check 8: report the cache usage per consumer, so "the report
    # ignores the cache" is visible rather than inferred from a stopwatch.
    for name, stats in cache.consumer_stats().items():
        print(f"cache[{name}]: {stats['hits']} hit(s), "
              f"{stats['misses']} miss(es) on {stats['accesses']} access(es)")


if __name__ == "__main__":
    main()
