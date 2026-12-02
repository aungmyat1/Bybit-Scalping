# MT5 fast validation workflow and evidence limits

Status: publication for review, 2026-12-03. This guidance checks the owner's
proposed fast-validation procedure against MetaQuotes documentation and the
project's existing rules. It changes no gate, frozen strategy or authorization.

**Purpose:** shorten computation and reject weak candidates early while keeping
the distinction between promising historical results and evidence of an edge.
MT5 supplies simulations; the governed evaluation supplies the verdict.

Operational authority remains [MT5_BACKTEST_PROCEDURE.md](MT5_BACKTEST_PROCEDURE.md)
and [DECISIONS.md](../01-charter/DECISIONS.md), particularly D25. Agents do not
launch the Tester. The owner runs it or approves a named mission. Live trading
is outside this procedure. MT5 broker contracts and Bybit perpetuals are
separate claims. B1 remains blocked on MT5 until its EA exists and demonstrates
rule fidelity; see [MT5_STRATEGY_DATABASE.md](MT5_STRATEGY_DATABASE.md).

## Reviewed claims

| Proposed claim | Corrected interpretation |
|---|---|
| MT5 compresses the whole professional pipeline into one environment | It combines simulation and search tools. Experiment accounting, exposure controls, statistical evaluation and independent reproduction still need an explicit process. |
| Two or three variables and coarse steps prevent curve fitting | They limit search complexity but do not prevent it. Predeclare the search budget and retain every examined variant. |
| 150-300 trades and profit factor above 1.3 prove a plateau | Neither is a universal edge threshold. A plateau requires neighbouring results; sample adequacy depends on uncertainty and dependence. Do not replace existing project gates with these example numbers. |
| A similar forward equity-curve slope confirms the strategy | Use predefined net-performance, uncertainty, execution and drawdown criteria. Visual similarity alone is insufficient. |
| Testing correlated pairs proves structural edge | It is a transfer/sensitivity check. Correlated instruments are not independent replications; do not select only the positive results. |
| Shuffling trades validates the edge | For a fixed additive return list, shuffling changes order, not total return. It examines sequence sensitivity under its assumptions. |
| The same EA eliminates research-to-live differences | It reduces translation risk, but tester data, fills, costs and execution behaviour can differ from deployment. |
| Two to four weeks at 0.01 lots validates broker performance and justifies scaling | Neither duration nor lot size establishes sample adequacy or a universal safe size. This project instead uses separately authorized Demo observation with owner-managed limits. |

## Workflow

```mermaid
flowchart TD
    A[Exact strategy and declared search budget] --> B[Admitted broker history and implementation checks]
    B --> C{Fast mode suitable and separately authorized?}
    C -->|Yes| D[Development-only coarse screening]
    C -->|No| E[Detailed development tests]
    D --> E
    E --> F{Development requirements met?}
    F -->|No| G[Reject or record a new development experiment]
    F -->|Yes| H[Freeze candidate, costs and evaluation policy]
    H --> I[Authorize unused validation period]
    I --> J[Fixed-settings real-tick simulation and evidence collection]
    J --> K[Reconcile trades, stress assumptions and independently verify]
    K --> L[Supported scoped claim, negative result or insufficient evidence]
    L --> M[Separate owner decision on prospective Demo qualification]
```

## 1. Define the strategy and research population

Begin with one explicit strategy, broker instrument and timeframe. Record
completed-bar rules, entry timing, order expiry, stops, exits, partial closes,
session time conversion and end-of-test handling. Fix the development dates,
allowed parameter ranges, objective and total search budget before comparing
results. Two or three tunable variables can be a useful starting discipline,
not a scientific maximum. An ATR grid such as 1.5/2.0/2.5/3.0 is an example,
not permission to alter B1.

Use existing terminal history where suitable; separate manual collection is not
required merely because the data is historical. Verify its instrument,
coverage and provenance. Missing history must remain visible. An old period
does not become unused by moving it into MT5 or changing the date split.

## 2. Screen cheaply on development data

First eliminate incorrect rules, infeasible costs and inadequate event counts.
For a small search, a complete coarse grid makes the examined population easy
to audit. Genetic optimization may reduce computation for larger searches, but
its visited settings and selection history still matter. Neither an optimizer
objective nor a heatmap colour establishes significance. [Optimization types](https://www.metatrader5.com/en/terminal/help/algotrading/optimization_types).

If fast simulation is authorized, assess its suitability on a preselected
development sample before relying on it. M1 OHLC uses a simplified intraminute
path; it may misrepresent pending entries or stop/target ordering. Compare
signals, fills and individual outcomes against the detailed mode. On material
disagreement, investigate or use detailed simulation; do not choose the more
profitable mode. [Tick-generation rules](https://www.metatrader5.com/en/terminal/help/algotrading/tick_generation).

Disable visual playback for routine batches, reuse downloaded history and
indicator calculations, and reserve expensive tests for survivors. These are
computational savings; they do not create additional independent evidence.

## 3. Establish detailed execution fidelity before freezing

Re-evaluate survivors using the intended broker contract and real-tick mode.
Inspect the report and journal: MT5 can generate ticks for minutes lacking tick
history. Record the actual coverage rather than treating the mode selection
or one quality percentage as proof of complete data. [Real and generated ticks](https://www.metatrader5.com/en/terminal/help/algotrading/tick_generation).

Choose baseline delay and adverse scenarios before comparing them. A fixed
100-200 ms is an assumption unless supported by observation. MT5's Random Delay
uses a seconds-scale distribution, not a substitute for measured VPS latency.
Delay applies to an EA submitting a pending order, not to the server later
triggering it. Treat delay as one execution stress, not a liquidity or slippage
guarantee. [Execution-delay settings](https://www.metatrader5.com/en/terminal/help/algotrading/strategy_optimization).

Account for spread, commission, signed swap/financing, currency conversion and
partial exits. Do not subtract spread again if already embedded in bid/ask
fills. Current account specifications and tester assumptions are not proof of
historical broker execution costs. Keep modelled and measured costs separate.

## 4. Freeze and evaluate authorized unused evidence

Freeze EA source/build identity, settings, data identity, cost scenarios,
selection rule and evaluation policy. Choose dates before opening their
results. MT5's built-in Forward option separates later historical data from
optimization data; it is not prospective trading. If its results help choose
between candidates, that period is validation/model-selection evidence and
cannot also serve as the final untouched holdout. [Forward testing](https://www.metatrader5.com/en/terminal/help/algotrading/strategy_optimization).

Use the project's authorization and exposure records for separate VAL/HOLD
runs. No retuning against a failed validation period. Rolling walk-forward
evaluation requires explicit train/test windows and a frozen selection policy;
a single built-in split does not replace it.

Recompute net returns and uncertainty from canonical records. Account for the
search that selected the winner, using correctly specified methods such as
[Deflated Sharpe](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf) and
[Probability of Backtest Overfitting](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf)
where applicable. Neither test detects every implementation or data-leakage
error, nor provides a guarantee of future profit.

## 5. Stress, reconcile and decide

Predeclare transfer checks on other instruments/timeframes and retain all
results. Keep their claims separate. Evaluate cost sensitivity, market
conditions and dependence-aware resampling under fixed definitions.

Trade-order shuffling is an optional sequence-risk diagnostic. Define sizing,
open-position valuation and drawdown conventions; preserve relevant time
dependence through an appropriate block-resampling analysis where needed.
A simulated 95th-percentile drawdown is conditional on the model, not a
guaranteed capital limit. Owner risk settings are not derived here.
[Professional backtesting and simulation framework](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/backtesting-and-simulation).

Reconstruct trades from fills and reconcile net amounts to the Tester report.
Use independent implementation comparisons on matching data and execution
assumptions. Classify coherent negative evidence separately from inadequate
or invalid evidence. A scoped historical edge claim remains distinct from
prospective execution qualification.

Any subsequent broker check is Demo-only, owner-authorized and judged on
predeclared observations and costs. No automatic live-cent-account deployment,
VPS purchase, lot-size scaling or time-based promotion is included.

## Current implementation boundary

| Capability | Current project position |
|---|---|
| Frozen fixed-settings runs | Existing package generates `Optimization=0` and requires model `4`. |
| Fast OHLC/genetic DEV screening | Guidance only; not accepted by the current evidence package. Requires a separate approved extension and distinct records. Do not edit frozen inputs to bypass validation. |
| VAL/HOLD | Existing phase, authorization, exposure and evidence-collection requirements remain in force. |
| Reconciliation | Existing collector parses supported reports and reconstructs trades within its documented scope; unsupported account/order semantics need an explicit extension. |
| Walk-forward/Monte Carlo | Separate analysis and evidence contracts are needed; this page does not claim a complete native orchestration tool. |
| Live trading | Not authorized. Publication of this guidance authorizes no terminal launch or trade. |

## MT5 advantages and limits

| Useful capability | Limit to retain in the procedure |
|---|---|
| One MQL5 implementation for simulation and terminal operation | Same code reduces translation work; it does not guarantee matching fills. |
| Local parallel optimization and reusable history | Speed depends on workload and hardware; tick downloads and detailed simulation still take time. |
| Genetic search and parameter plots | Faster search can still fit noise; inspect neighbouring settings and retain search history. |
| Built-in historical forward partition | A selection period can be consumed by repeated inspection. |
| Tick simulation and execution-delay controls | Broker coverage and modelling assumptions require review. |
| Optional distributed agents | Cloud agents are paid; availability and scaling depend on mode. No fixed completion time is promised. [Cloud constraints](https://www.metatrader5.com/en/terminal/help/algotrading/strategy_optimization). |
| Multi-currency simulation | Portfolio accounting and advanced validation still need auditable analysis. |

## Expected deliverable for each named run

Retain the run authorization, phase and exposure status; EA/build and settings
hashes; broker instrument and UTC conversion; data coverage; tester mode and
delay; all examined settings; orders/deals and reconstructed trades; signed
costs and net-profit reconciliation; per-period and per-side metrics; fixed
uncertainty/stress methods; report and journal copies; manifests; and the
reviewer's verdict. Follow the existing package's supported inputs rather than
claiming fields have been collected when they have not.
