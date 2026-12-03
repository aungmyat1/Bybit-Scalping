# B1 MT5 funnel (engineering only)

Authority: [D29](../01-charter/DECISIONS.md) (amends D28). EA card:
[T-X7](./cards/T-X7_B1_EA_DEEPSEEK.md). Run sheet for stage F0:
[B1_MT5_ENG_RUN_SHEET.md](./B1_MT5_ENG_RUN_SHEET.md).

**Every output is `ENGINEERING_ONLY`.** VT BTCUSD failed D0, so nothing here
feeds a V-gate, `trials.jsonl` or B1's status. The funnel tests the method and
the pipeline so that it can be re-run unchanged on D0-clean data later.

## 1. Locked logic (hard-coded, never an input)

Closed bars only; long when close > prior-N high and close > EMA, short mirror;
entry at signal-bar close (Tester: next-bar first tick, signal close logged);
stop = opposite entry channel, fixed; exit = stop first, else close beyond the
exit channel; one position; EMA seed and warm-up as in
`specs/b1-btcusdt-h4-v1.json`. Lot size is an input the owner sets and is
never optimised (D1).

## 2. Optimised inputs (3, orthogonal, coarse)

| Input | Role | Start | Step | Stop | Values |
|---|---|---:|---:|---:|---|
| `InpEntry` | breakout channel | 40 | 15 | 70 | 40, 55, 70 |
| `InpExit` | trailing exit channel | 10 | 10 | 30 | 10, 20, 30 |
| `InpEma` | trend filter | 150 | 50 | 250 | 150, 200, 250 |

3 × 3 × 3 = **27 passes**, the same grid as `scripts/b1_grid.py`, so MT5 and
Python surfaces can be compared cell for cell. Defaults are the frozen cell
55/20/200. Do not add inputs or refine steps: either makes a new search.

## 3. Funnel stages

```mermaid
flowchart TD
    F0["F0 Parity<br/>default cell only; EA vs Python trade for trade"] -->|match| F1
    F0 -->|mismatch| X["Stop: fix EA (Maker), re-check (Codex)"]
    F1["F1 Cost<br/>median stop vs round-trip cost (V0 rule, report only)"] --> F2
    F2["F2 Full grid<br/>27 passes, slow complete algorithm, real ticks"] --> F3
    F3["F3 Plateau<br/>share of 26 neighbours with net profit > 0 (V3 rule)"] --> F4
    F4["F4 Tester forward<br/>Forward = 1/3; IS winner vs OOS result"] --> F5
    F5["F5 Stress<br/>default cell with random delay and wider spread"] --> F6
    F6["F6 Concentration<br/>remove top 3 trades; long vs short (V5 rule)"] --> F7
    F7["F7 Monte Carlo<br/>1000+ trade-order shuffles + slippage noise; p95 drawdown"] --> F8
    F8["F8 Multi-symbol<br/>same .set, no re-optimisation, other VT symbols"] --> R["Report: ENGINEERING_ONLY<br/>compare MT5 surface with B1_GRID.md"]
```

| Stage | Tester setting | Record | Pass reading (report only) |
|---|---|---|---|
| F0 | optimisation off, zero latency | `b1_mt5_parity.py` output | 0 differences |
| F1 | none (from F0 trades) | median stop %, spread+commission % | cost / stop ≤ 0.15 |
| F2 | optimisation: slow complete, criterion: balance; modelling **1 minute OHLC** for speed (**HELD**: D29 records real ticks; see [EDGE_DEV_WORKFLOW.md](./EDGE_DEV_WORKFLOW.md) §9, OD-2) | all 27 rows exported (XML) | none: it is input to F3 |
| F3 | none | neighbour share; 2D/3D optimisation graph saved | ≥ 0.70 positive |
| F4 | modelling **every tick based on real ticks**, delay **random**, Forward: 1/3 | IS and OOS of every pass; walk-forward efficiency = OOS / IS profit rate | OOS of IS winner > 0; WFE reported, no threshold |
| F5 | real ticks, random delay, owner-chosen wider spread | net profit change | default cell stays > 0 |
| F6 | none (from F0 trades) | trimmed mean, side totals | both > 0 |
| F7 | none: exported deals → Python script, 1000+ shuffles, seed fixed | p95 max drawdown in R | reported against the owner's V6 tolerance if set; otherwise reported only |
| F8 (**HELD**: D29 is VT BTCUSD only; OD-2) | default cell `.set` file, optimisation off, identical dates/modelling/delay; symbols e.g. VT ETHUSD, XAUUSD | per symbol: trades, net R, PF, max DD | most symbols ≥ 0; one-symbol profit = fragile |

Rules: do not pick a "best" cell from F2 for use anywhere; a lone positive
cell with losing neighbours is fragile by definition. A failed stage is
reported, and the funnel continues only to complete the report.

### What was taken from "Strategy Edge Validation" (owner's PDF, 2026-12-03) and what was not

| PDF step | Applied as | Not applied, and why |
|---|---|---|
| Lock rules, 2–3 inputs, wide steps | §1, §2 | - |
| Fast screen (1-min OHLC) then real ticks + random delay + Forward 1/3 | F2, F4, F5 | **Genetic algorithm:** 27 passes are small enough to test completely |
| Plateau / neighbour check | F3 | - |
| Walk-forward efficiency > 0.5 | F4, reported | New threshold: gate thresholds are frozen (AGENTS.md); Python V4 stays the walk-forward gate |
| Monte Carlo 1000+ shuffles, p95 drawdown | F7 | Drawdown limit is owner-managed (D1, V6) |
| Multi-symbol check with one `.set`, no re-optimising | F8 | - |
| PF > 1.3, DD < 20% acceptance | - | Not project gates; V0–V7 and D15 are the fixed rules |
| One-shot untouched OOS (20–30%) | - | No unseen history exists (D23); MT5 Forward 1/3 is not unseen for B1. The forward Demo study (D16) is the only unseen test |
| Micro-live 2–4 weeks, real money / cent account; capital ramp | - | Demo only; agents never place orders; live is not authorised. The forward Demo study replaces it |
| Cross-symbol sync (`SymbolSelect`, `SERIES_SYNCHRONIZED`, align by time, check `CopyRates` count) | T-X7 rework: check `CopyRates` return count and series sync; never read bar 0 | B1 reads one symbol, so no multi-symbol EA mode |

### Corrections to the PDF's claims (Codex review, 2026-12-03)

1. PF > 1.3 and 150–300 trades are examples, not proof of an edge. The project's
   own gates (V0–V7, D15) decide.
2. MT5 Forward is **later historical testing**, not prospective trading. Choosing
   or ranking cells by Forward results uses up that evidence; F4 only reports the
   IS winner's Forward result, it never selects on it.
3. Two to four weeks of trading and a Monte Carlo p95 drawdown do not justify
   scaling. Scaling and live are outside this project.
4. Implementation fidelity comes first: no MT5 result supports any strategy
   conclusion until F0 parity passes.

### Decision-funnel alignment (ag-edgelab FUNNEL_MODEL)

"Funnel" here has two layers. The **decision funnel** (CONTEXT → LOCATION →
TRIGGER → RISK → EXECUTION → OUTCOME, one first-reject per candidate) is already
ported for B1 in Python: [EDGELAB_PORT.md](../03-methodology/EDGELAB_PORT.md)
§1 and §6. The MT5 stages F0–F8 above are the **validation funnel**. They connect
as follows:

| FUNNEL_MODEL rule | Applied in MT5 |
|---|---|
| Every scanned bar is a candidate, logged once with phase + reason code | EA also exports `B1_funnel_<symbol>.csv`: bar time, phase reached, first-reject rule id (`FLAT_V1`, `HISTORY_READY_V1`, `DONCHIAN55_BREAKOUT_V1`, `EMA200_ALIGNED_V1`, `STOP_POSITIVE_V1`, `FILL_AT_SIGNAL_CLOSE_V1`). F0 parity then compares per-phase counts with the Python funnel, not only trades |
| Rank by expectancy in R, not win rate | F2/F3 read net R and PF per pass; win rate is shown second |
| Never edit a rule in place; a change is a child funnel | Each F2 cell other than 55/20/200 is a parameter child of `DONCHIAN55_BREAKOUT_V1` / `EXIT_STOP_OR_TRAIL20_V1` / `EMA200_ALIGNED_V1`. On VT data they stay engineering only; on D0-clean data each would be a ledger trial |
| Selection effect, parent delta, V0.2 economics, diagnostic labels | Computed by the Python funnel report from the MT5 funnel export (gap card in EDGELAB_PORT §6); thresholds and sample floors in versioned config before the report is read |
| Freeze boundary → `FrozenStrategyManifest` | MT5 run manifest records EA `.ex5` sha256, `.set`, Tester settings, symbol spec, dates and history quality, so an MT5 result can be bound to the same manifest as the Python spec |
| Negative verification + change = new DEV candidate | No F-stage result is used to change the B1 spec |

### References

| Reference | Use here |
|---|---|
| López de Prado, *Advances in Financial Machine Learning* (Wiley 2018), ch. 11 (backtest dangers), 12 (CPCV), 14 (backtest statistics, DSR); ch. 7 if purging/embargo is needed | Evidence rules: record every variant, separate development from validation, deflate for selection, report uncertainty. Already reflected in the trial ledger, V2 DSR and PBO ([GATES.md](../03-methodology/GATES.md)) |
| MetaQuotes, [Strategy optimization](https://www.metatrader5.com/en/terminal/help/algotrading/strategy_optimization) and [Real and generated ticks](https://www.metatrader5.com/en/terminal/help/algotrading/tick_generation) | Simulation settings: record EA build and hash, Tester settings, broker symbol spec, dates, tick coverage / history quality, costs, delay, report and trade exports for every run |

Sequence: specify rules and search budget → audit data (D0) → develop and
compare candidates → verify execution (F0 parity) → freeze → evaluate unused data
(for B1: only the forward Demo study, D23) → stress-test and independent Checker
review → owner-authorised Demo observation.

## 4. Order of work and minimum time (estimates, not from a source)

| Step | Who | Minimum |
|---|---|---|
| T-X7 rework: fix failing parity test; turn the three constants into inputs with defaults 55/20/200 | DeepSeek | < 1 day |
| Codex check of EA against spec and this sheet | Codex | < 1 day |
| F0 compile + parity run (owner go-ahead, computer use) | Claude | 1–3 h |
| F2 27 passes, real ticks | Claude | about 1 day of Tester time, depends on history length |
| F1, F3–F6 and report | Claude / Codex check | < 1 day |
| F7 Monte Carlo script (Python, reads Tester XML) | DeepSeek | < 1 day, in parallel with F0–F2 |
| F8 multi-symbol runs | Claude | < 1 day |

Total minimum: about 4–5 working days if each check passes first time.

## 5. Not allowed

EA on a chart, Algo Trading on a chart, genetic optimisation, inputs beyond the
three above, steps finer than the table, optimising lot size, writing to
`trials.jsonl`, or using any result to change `specs/`.
