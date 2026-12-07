"""B1 diagnosis with the ported EdgeLab funnel and pre-OOS robustness gate.

REPORT-ONLY: writes docs/evidence/B1_EDGELAB_DIAGNOSIS.md and (unless
--no-ledger) appends one row per searched cell to the ledger named by --ledger.
It does not change the spec or any gate. No network.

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
from bybit_ai_exec.ledger import Ledger  # noqa: E402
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
                      window_sha256=None, on_evaluation=None):
    """The base cell's trades, from the shared cache when it is available.

    The report used to call `backtest_trend.backtest` directly and ignore the
    cache it was handed (Checker check 8: "0 hits, 0 misses, 45.35 seconds;
    supplied cache is ignored"). It now goes through the same canonical-record
    path as the grid and the walk-forward, so a run after a grid run is served
    from the cache and the two cannot disagree about the base cell.

    `on_evaluation` is forwarded to `_simulate`, whose accounting boundary
    refuses a hookless call. The report therefore cannot reach the shared
    simulator without naming an accounting owner, and this wrapper does not
    weaken that check: it only passes the owner through.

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
        cache=cache, data_sha256=data_sha256, window_sha256=window_sha256,
        on_evaluation=on_evaluation)
    return [{"side": row["side"], "r": row["r"],
             "stop_frac": row["stop_frac"], "bars_held": row["bars_held"],
             "entry_utc": row["entry_utc"]} for row in records]


def build(bars, spec_sha, *, cache=None, data_sha256=None, window_sha256=None,
          on_evaluation=None, non_trial=None):
    """Run the diagnosis and account for every evaluation event it performs.

    `on_evaluation` receives one event per computation that actually ran:

        on_evaluation(unit, setups=..., values=..., mode=None,
                      treatment=..., relationship=..., note=...)

    `treatment` is one of:

    - ``"trial"`` - a searched parameter cell. Only these may become ledger
      rows: the reference cell and the EMA-gate-off counterfactual.
    - ``"non_trial"`` - an evaluation that is not a distinct searched variant.
      It is reported (labelled, reasoned) but must not change N.

    The classification and its justification are in
    `docs/03-methodology/EDGELAB_ACCOUNTING_MAPPING.md`: distinct evaluation
    events are not distinct trials, a same-data replay of a cell is the same
    trial, and the EMA-gate-off counterfactual is a distinct evaluated variant.

    | unit | treatment | why |
    |---|---|---|
    | `reference` | trial | the searched cell: rule, params, data, costs |
    | `counterfactual` | trial | the same cell with `EMA200_ALIGNED_V1` off, over the rejected setups - a distinct evaluated variant |
    | `funnel` | non_trial / replay | identical cell, compared trade for trade |
    | `robustness` x2 | non_trial / rescore | the same R series under two floors |
    | `causality` | non_trial / diagnostic | signal-path attacks, no cell |
    | `diagnosis` | non_trial / diagnostic | labels derived from trades |

    A hookless caller is refused before the first bar is scored.
    """
    from bybit_ai_exec.accounting import require_accounting

    require_accounting("b1_edgelab_report.build", on_evaluation,
                       non_trial=non_trial)

    def report(unit, *, treatment, relationship, setups, values=(),
               mode=None, note="", extra=None):
        if on_evaluation is None:
            return
        on_evaluation(unit, setups=setups, values=tuple(values), mode=mode,
                      treatment=treatment, relationship=relationship,
                      note=note, extra=dict(extra or {}))

    rt = round_trip_cost(entry_is_maker=True, exit_is_maker=True)
    # T-E3/Checker check 8: the report's reference simulation is the same
    # computation the grid and the walk-forward perform for the base cell, so it
    # reads the shared canonical per-trade records instead of re-simulating. The
    # cache is a memo: a hit appends nothing and changes no number.
    #
    # `_simulate` demands an accounting owner, so a no-op collector is passed
    # down and the reference cell is reported once, below, rather than once per
    # simulator call inside the wrapper.
    ref = _reference_trades(bars, rt, cache=cache, data_sha256=data_sha256,
                            window_sha256=window_sha256,
                            on_evaluation=lambda *_args: None)
    report("reference", treatment="trial", relationship="new candidate",
           setups=len(ref), values=[t["r"] for t in ref],
           note="base cell 55/20/200 per-trade R from the shared simulator")
    cands, trades = funnel.run_funnel(
        bars, rt_cost=rt, on_evaluation=lambda *_args: None)
    report("funnel", treatment="non_trial", relationship="replay",
           setups=len(trades), values=[t["r"] for t in trades],
           note="same cell as `reference`, replayed trade for trade; the "
                "candidate identity is unchanged, so it is the same trial")
    # The EMA gate's FAIL side: the rejected breakouts scored with the gate off.
    # A distinct *evaluated variant* - the same cell with the alignment filter
    # removed, restricted to the setups the filter rejected - not a rescore of
    # the taken population and not a second run of the same candidate.
    counterfactual = [c for c in cands
                      if c.reason == funnel.AGAINST_EMA
                      and c.hypothetical_r is not None]
    report("counterfactual", treatment="trial",
           relationship="new candidate",
           setups=len(counterfactual),
           values=[c.hypothetical_r for c in counterfactual],
           note="EMA200_ALIGNED_V1 removed: the rejected breakouts scored with "
                "the same entry, stop and 20-bar trail, over their own "
                "population. A distinct evaluated variant, kept separate from "
                "the taken trades and never pooled with them",
           extra={"rule_difference": "EMA200_ALIGNED_V1=off",
                  "population": "rejected_setups",
                  "taken_n": len(trades),
                  "setup_ids": tuple(c.index for c in counterfactual),
                  "taken_setup_ids": tuple(t["setup_id"] for t in trades)})
    # `cache` and `data_sha256` are accepted for interface symmetry with the
    # other workloads. The two simulations here are 0.1 s each on the full H4
    # series, so caching them would cost more than it saves; the expensive part
    # of this report is the causality attacks, which cannot be cached.
    same = [(t["side"], t["r"], t["entry_utc"]) for t in trades] == \
        [(t["side"], t["r"], t["entry_utc"]) for t in ref]
    attacks = robustness.causality_attacks(bars, funnel.signal_series)
    passed = sum(1 for _name, ok, _detail in attacks if ok)
    report("causality", treatment="non_trial", relationship="diagnostic",
           setups=len(attacks),
           note=f"{passed}/{len(attacks)} lookahead attacks passed on perturbed "
                f"signal paths; the attack sample and seed are part of the "
                f"event, not a parameter cell")
    res = robustness.evaluate(ref, causality=attacks, recent_n=RECENT_N)
    report("robustness", treatment="non_trial", relationship="rescore",
           setups=res.pooled.n or 0, values=[t["r"] for t in ref],
           mode=robustness.EDGELAB,
           note=f"EdgeLab contract gate over the reference trade series: "
                f"{res.decision}; the same trial re-scored, not a new one")
    relaxed = robustness.evaluate(ref, causality=attacks, recent_n=RECENT_N,
                                  mode=robustness.RELAXED)
    report("robustness", treatment="non_trial", relationship="rescore",
           setups=relaxed.pooled.n or 0, values=[t["r"] for t in ref],
           mode=robustness.RELAXED,
           note=f"repo V1 floor over the same reference trades: "
                f"{relaxed.decision}; the same trial re-scored")
    # T-E5: funnel metrics. REPORT-ONLY; the config is versioned and its
    # thresholds are PROPOSED until the owner approves them.
    selection = funnel.selection_effect(cands, trades)
    economics = funnel.phase_rule_economics(cands, trades)
    outcome = funnel.outcome_metrics(cands, trades)
    config = funnel.load_config(FUNNEL_CONFIG)
    labels = funnel.diagnose(selection, config=config,
                             on_evaluation=lambda *_args: None)
    report("diagnosis", treatment="non_trial", relationship="diagnostic",
           setups=len(labels),
           note="per-rule labels from the PROPOSED funnel config; derived from "
                "the same trades, never a searched cell")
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
      "enabled, the run appends one row per **searched cell**: the 55/20/200 "
      "reference cell, and the EMA-gate-off counterfactual as a distinct "
      "evaluated variant over the rejected setups. The counterfactual outcomes "
      "are kept separate from the taken trades and never pooled; the exact "
      "counts for this run are in section 0, derived from the evaluation rather "
      "than stated here. "
      "The funnel replay, both robustness passes, the causality attacks and the "
      "per-rule diagnosis labels are evaluation events, not distinct searched "
      "variants, so each is labelled `NON_TRIAL: not counted` with its "
      "relationship and none raises N. Section 0 reconciles every evaluated "
      "population and measures how many identities were actually new, because a "
      "cell whose identity already reconciles - including through provenance "
      "aliasing - adds nothing. No spec, threshold or gate constant was "
      "changed, and B1 stays `INSUFFICIENT_EVIDENCE` / `DEV_SCREENED`. Every "
      "number below is from history already read many times (SEEN), so it is "
      "not out-of-sample evidence.")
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

    from bybit_ai_exec.report import trade_moments

    emitted = []
    excluded = []
    populations = []
    appended = []
    known = set()
    ledger = Ledger(args.ledger) if sink is not None else None
    if ledger is not None:
        known = set(ledger.identities())

    def on_unit(unit, *, setups, values=(), mode=None, treatment,
                relationship, note="", extra=None):
        """Record a searched cell; label every other evaluation (B-2).

        Trial treatments are handed to the ledger; the rest are printed as an
        explicit `NON_TRIAL: not counted` line naming their relationship, so the
        evaluation is visible without inflating N.
        """
        label = unit + (f" ({mode})" if mode else "")
        populations.append({
            "event": label, "treatment": treatment,
            "relationship": relationship, "n": int(setups),
            "note": note, **(extra or {}),
        })
        if treatment != "trial":
            excluded.append((label, relationship, int(setups), note))
            return
        if sink is None:
            return
        moments = trade_moments(list(values)) if values else None
        # The identity fields are the ESTABLISHED ones: `b1_grid.py` and
        # `backtest_trend.py` both record the base cell as
        # `spec_sha256="b1-trend-following-v1"` with only entry/exit/EMA in
        # params. Inventing a spec hash and adding `recent_n` here produced a
        # *different* identity for the same evaluation, which is the defect the
        # Checker found: an identical evaluation must reuse the established
        # identity, not manufacture a new trial.
        params = [("entry_lookback", str(funnel.ENTRY_LOOKBACK)),
                  ("exit_lookback", str(funnel.EXIT_LOOKBACK)),
                  ("ema_period", str(funnel.EMA_PERIOD))]
        if extra and extra.get("rule_difference"):
            # A distinct evaluated variant differs by its rule, so the rule
            # difference and the population are in its identity. Without them
            # the counterfactual would collide with the reference cell.
            params.append(("ema_alignment", "off"))
            params.append(("population", str(extra["population"])))
        row = cell_search_row(
            dataset_id=Path(args.data).stem,
            params=tuple(params),
            setups=setups,
            expectancy_r=((sum(values, Decimal("0")) / Decimal(len(values)))
                          if values else Decimal("0")),
            sharpe_r=(None if moments is None else moments["sharpe"]),
            data_sha256=data_sha,
            note=(f"B1 edgelab {relationship}: {note}. "
                  f"Report-only, not a gate result"),
            spec_sha256="b1-trend-following-v1", rule="trend_following",
            sink=sink)
        sink.append(row)
        # `append()` always writes; the ledger deduplicates on identity. Record
        # whether this identity was new, so the N impact can be measured rather
        # than asserted.
        identity = ledger.identity_of(row)
        appended.append((label, identity, identity not in known))
        known.add(identity)
        emitted.append(row)

    built = build(bars, spec_sha, cache=cache, data_sha256=data_sha,
                  window_sha256=window_sha, on_evaluation=on_unit,
                  non_trial=None if sink is not None else NonTrial(
                      "--no-ledger: this report re-runs the reference "
                      "simulation, funnel.run_funnel, causality attacks and "
                      "both robustness modes, so it evaluates; the run passed "
                      "--no-ledger and no row was written"))
    text = render(bars, spec_sha, *built)

    # The reconciliation block: every evaluated population, its size and its
    # trial treatment. It is what makes completeness and the absence of
    # duplicate counting checkable from the artifact.
    recon = ["## 0. Accounting reconciliation", "",
             "| evaluation event | n | treatment | relationship |",
             "|---|---:|---|---|"]
    for item in populations:
        recon.append(f"| `{item['event']}` | {item['n']} | "
                     f"{item['treatment']} | {item['relationship']} |")
    recon.append("")
    trials = [p for p in populations if p["treatment"] == "trial"]
    recon.append(
        f"- Searched trial events: **{len(trials)}** "
        f"({', '.join('`' + p['event'] + '`' for p in trials)}).")
    if sink is not None:
        new_ids = [a for a in appended if a[2]]
        recon.append(
            f"- Distinct identities newly added to this ledger: "
            f"**{len(new_ids)}** (measured by `Ledger.identity_of()`, before "
            f"append: N was {len(known) - len(new_ids)} in the supplied ledger).")
        recon.append(
            "- A trial event whose identity already reconciles to an existing "
            "row - including an aliased pre-T-E1 row through provenance - adds "
            "nothing to N.")
    recon.append(f"- Non-trial evaluations labelled and excluded: "
                 f"**{len(excluded)}**.")
    counter = [p for p in populations if p["relationship"] == "new candidate"
               and p["event"] == "counterfactual"]
    if counter:
        c = counter[0]
        shared = set(c["setup_ids"]) & set(c["taken_setup_ids"])
        recon.append(
            f"- EMA counterfactual: rule difference `{c['rule_difference']}`, "
            f"population `{c['population']}`, n={c['n']}, kept separate from "
            f"the {c['taken_n']} taken trades and never pooled with them. "
            f"Membership checked by stable setup ids (bar index): "
            f"{len(c['setup_ids'])} counterfactual, "
            f"{len(c['taken_setup_ids'])} taken, "
            f"**{len(shared)} shared** - a shared id would be a setup that was "
            f"both taken and rejected, which is impossible; 0 is the check.")
    recon.append("")
    text = "\n".join(recon) + "\n" + text

    if sink is None:
        # `build` printed the exact header through `require_accounting` before
        # it scored a bar; reuse the same sentence in the saved artifact.
        header = non_trial_header(NonTrial(
            "--no-ledger: this report re-runs the reference simulation, "
            "funnel.run_funnel, causality attacks and both robustness modes, "
            "so it evaluates; the run passed --no-ledger and no row was written"))
        written = 0
    else:
        written = len(emitted)
        new_ids = sum(1 for a in appended if a[2])
        header = (f"RECORDED: {written} searched cell(s) appended to "
                  f"{args.ledger}; {new_ids} new distinct identity(ies), "
                  f"{len(excluded)} non-trial evaluation(s) labelled and not "
                  f"counted")

    # The header goes into the saved report as well as the console, so a reader
    # of the artifact cannot mistake it for an unrecorded or non-trial run.
    Path(args.out).write_text(header + "\n\n" + text, encoding="utf-8")
    if sink is not None:
        # Under `--no-ledger` the header was already printed by
        # `require_accounting` inside `build`, before the first bar was scored,
        # so printing it here as well would duplicate it on the console.
        print(header)
    for label, relationship, n, _note in excluded:
        print(f"NON_TRIAL: not counted - {label} ({relationship}), n={n}: "
              f"not a distinct searched variant, so N is unchanged")
    print()
    print(text)
    # T-E3/Checker check 8: report the cache usage per consumer, so "the report
    # ignores the cache" is visible rather than inferred from a stopwatch.
    for name, stats in cache.consumer_stats().items():
        print(f"cache[{name}]: {stats['hits']} hit(s), "
              f"{stats['misses']} miss(es) on {stats['accesses']} access(es)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
