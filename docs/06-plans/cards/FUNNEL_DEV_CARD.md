# FD-1 Funnel development: windows → pairs → rules (FD-1a authorized, D34)

Status: **FD-1a authorized (D34)**. FD-1b and FD-1c are not authorized. OD-b and OD-c are open. Original note: it needed an owner decision (next D-number)
before anyone starts work on it.

Sources:
- the ag-edgelab funnel model (external review, see P-2)
- "Strategy Edge Validation" (Gemini notes, owner-supplied PDF, 2026-12-03)

Both sources are inputs for the owner to weigh. Neither has authority in this
project.

## Why

B1 fails V2 deflation partly because blind parameter grids inflate
`trial_count`. This card does two things:
1. It replaces the grids with a staged funnel that tells us *where* to search
   before *what* to tune.
2. It splits the work into fast screening and slow verification.

Variables are allowed in development (stages 0 to 5). They are not allowed in
verification (stages 7 to 8).

## Adaptation of the PDF procedure to this project

| PDF step | This project | Change and reason |
|---|---|---|
| 1 Falsifiable hypothesis, lock rules | Stage 0 below: write the hypothesis per card | Rules lock at **freeze** (stage 6), not before development. Development varies them. |
| 2 Data audit, IS/OOS 70-80 / 20-30 | Existing dataset and holdout split (`edgelab/holdout.py`) | No usable protected population is established (OD-3 exposure audit). Do not create a new split here; OD-3 decides. |
| 3 Unoptimized baseline with costs, ≥100-200 trades | Stage 2: baseline per window/pair cell, `costs-v1` | Kill-first: if the unfiltered core is ≤ 0 net, mark it `DEV_REJECTED`. Do not add filters to rescue it. |
| 4 Sensitivity ±10-20 %, multi-market | Stage 5: plateau check + neighbour pairs | Wide steps, 2-3 variables per phase |
| 5 Walk-forward + Monte Carlo | Stage 7: existing `walkforward.py` / V-gates | WFE > 0.5 and Monte Carlo are **diagnostics only**. Gate thresholds stay as in GATES.md. Drawdown and sizing judgement is owner-managed. |
| 6 One-shot OOS | Stage 7: one holdout pass after freeze | Same. No retuning. `NO_EDGE` only with complete, valid verification evidence; otherwise `INSUFFICIENT_EVIDENCE`. |
| 7 Paper / micro-live 30-50 trades | Stage 8: **Demo** forward test | Demo only. There is no live micro-size test in this project. |
| 8 Scale under kill-switch | Out of scope | Owner-managed |
| PF > 1.3, DD < 20 % thresholds | Not adopted as gates | Report as diagnostics. Existing gates decide. |
| MT5 real-tick fidelity | Replaced by QuantConnect parity; see below | MT5 stays outside FD-1 (D29). |

## Stages

| # | Stage | Variables (development) | Output |
|---|---|---|---|
| 0 | Hypothesis | — | One-line mechanism per card (sweep, compression, session handoff, carry) |
| 1 | **Opportunity windows** | session, hour, weekday, ATR-percentile regime, funding proximity | Window table: setup density, `range_to_cost` (defined below), n |
| 2 | **Pair recommendation** | volume rank, spread, `range_to_cost >= 3`, ATR %, BTC correlation, funding | Top 3-5 pairs per top window. Unfiltered baseline net expectancy per cell. |
| 3 | Context / location | trend filter, HTF bias, levels | Per-rule `flow_pct`, selection effect, expectancy passed vs failed (`edgelab/funnel.py`) |
| 4 | Trigger / risk / exit | lookbacks, SL method, R:R gate, TP / BE / time exit | Same metrics. Keep only rules labelled `IMPROVING`. |
| 5 | Robustness (development) | neighbours ±10-20 %, adjacent pairs and timeframes | Plateau check (`edgelab/robustness.py`). Both halves of the development data must agree. |
| 6 | **Freeze** | none from here on | New spec in `specs/` + sha256. Existing specs are untouched. |
| 7 | Verification | none | Holdout once, walk-forward, V-gates incl. DSR over **all** ledger trials. Verdict: `EDGE_VERIFIED` / `NO_EDGE` / `INSUFFICIENT_EVIDENCE`. |
| 8 | Demo forward | none | Owner-confirmed tickets only. The AI never arms or confirms. |

## Speed rules

- **Screen fast, verify slow.** Stages 1-5 use vectorized or cached replay
  (`runcache.py`). Stage 7 uses the full engine.
- **Sample size before ranking.** A cell with fewer than the sample floor is
  `INSUFFICIENT_SAMPLE` and is never ranked as good. The floor value is
  proposed below and is owner-set.
- **Budget.** At most 2-3 variables per phase, wide steps, and a declared trial
  budget per card. Write the budget in the ledger before the run.
- **Kill early.** If a stage 2 baseline is ≤ 0 net or no rule in a phase is
  `IMPROVING`, stop the card and record `DEV_REJECTED`. A development
  rejection is never `NO_EDGE`; that needs complete, valid verification
  evidence.
- **Ratio.** `range_to_cost = median(high - low per bar in the cell) / round-trip cost`, both in quote-currency price units (round-trip cost from `costs-v1`: fees both sides + spread + slippage, at the cell's reference price). Dimensionless. Eligible when `range_to_cost >= 3`.
- **n.** Not yet defined. Trades, setups and bars are different counts; the
  owner fixes which one before OD-b is set.
- **Run in parallel.** Each candidate (B1, funding carry, B2) goes through the
  stages independently. P7 R1 sessions run alongside.

## Ledger

Every window, pair and parameter evaluation is one row in
`docs/evidence/trials.jsonl`, appended only:

- `note: "funnel_dev"`
- `params` includes `["stage","<n>"]`

These rows count toward DSR `trials` at stage 7.

## Scope (for the implementer)

- **Add:** stage 1-2 scoring (windows, pair ranking) under
  `src/bybit_ai_exec/edgelab/`, a driver script in `scripts/`, and tests in
  `tests/`.
- **Reuse:** `funnel.py`, `robustness.py`, `holdout.py`, `costs.py`,
  `windows.py`, `scan.py`.
- **Do not touch:** `specs/` (existing), gate thresholds, existing ledger rows,
  `.env`, order path.

## Acceptance

1. Tests pass: `python -m pytest tests -q`. `python scripts/check_docs.py`
   passes.
2. The window and pair tables are reproducible from the cache, and two runs
   produce byte-identical output.
3. In FD-1a, each synthetic evaluation appends exactly one row to a **scratch
   ledger** (temp path from config/fixture). A test proves `docs/evidence/trials.jsonl`
   is untouched. Real-ledger rows start in FD-1b. Each row is tagged with its
   stage.
4. No stage 1-5 code path reads holdout data (test enforced).
5. A cell below the sample floor is labelled `INSUFFICIENT_SAMPLE` (test).
6. The floor is unset by default: with no owner value, ranking refuses to
   label any cell as good (test). Tests use synthetic floor values only.
7. Deferred to FD-1b (not FD-1a): the first real run on B1 and funding carry,
   reporting `DEV_QUALIFIED` or `DEV_REJECTED` per card,
   including negative results.

## MT5 role (revalidated 2026-12-03 against D0, D29, D30 and workflow section 9)

MT5 cannot produce verified-edge evidence in this project. These facts apply:

- **D29.** MT5 runs are `ENGINEERING_ONLY` on VT BTCUSD, and D0 rejected that
  symbol as a data source. MT5 results feed no gate, no trial ledger and no
  strategy status.
- **Workflow section 9.** MT5 Forward tests later history from the same
  period already seen. It is not out-of-sample and not the protected
  population.
- **Real ticks only.** There is no OHLC mode (D29, OD-2).
- **Other-symbol runs (F8) stay held.** The PDF's "multi-symbol sanity" step
  therefore does not apply to MT5.

How the PDF's MT5 steps apply here:

| PDF MT5 step | Status here | Where it fits instead |
|---|---|---|
| Fast genetic optimisation on 1-min OHLC | **Rejected.** D29 requires the complete algorithm, a coarse grid and real ticks. | Python cached replay (FD-1 stages 1-5), with every trial in the ledger |
| 2D/3D plateau graph | Allowed as an engineering view | The decision comes from `robustness.py` on development data |
| Real ticks + random delay + Forward split | Allowed as an engineering execution-fidelity check | It is never counted as OOS. Verification uses T-X9 on the protected population. |
| Run on adjacent pairs without re-optimising | **Held** (F8) | Python stage 5, on development data only |
| Monte Carlo on the Tester export | Allowed as a descriptive check (T-X8) | Not a gate. OD-c is open. |
| Micro-live 2-4 weeks | **Not allowed.** The project is Demo only. | Stage 8 Demo forward test, owner-confirmed |

MT5 is no longer part of FD-1. The existing D28/D29 engineering mission
stays as recorded and separate from this card.

## Independent engine: QuantConnect LEAN cloud (proposed, needs owner authority)

QuantConnect replaces MT5 as FD-1's independent engine. Owner direction is
recorded below; a decision entry is still needed before any run.

- **Why this engine.** Its market data is hosted in the cloud, so nothing is
  downloaded. It is a separate engine with separate data, which is what the
  independent recompute (T-V2, T-V4) needs.
- **Check first.** Confirm that QuantConnect's dataset covers the Bybit
  perpetual being tested, and its date range, before relying on it. If it
  covers neither, the parity result is `ENGINEERING_ONLY`.
- **Parity (stage 5b).** Port the *frozen* rule to a LEAN algorithm and run it
  on the same period. Compare trade by trade with the Python engine: signal
  times, sides and exits. State any tolerance before the run.
- **Costs.** Report QuantConnect's fees and fills next to `costs-v1`; they do
  not replace it. Compare gross R first, then net.
- **What it cannot do.** QuantConnect runs are not development trials: no
  tuning there. They are not the protected population either. Each run needs
  owner authority and a recorded identity (workflow section 9).
- **Outside service.** Strategy code is uploaded to an external service.
  Never upload keys, `.env` or account data.
- **Who runs it.** FD-1a authorizes no QuantConnect run. The Maker writes the
  LEAN port only once the owner authorizes it, and the owner or an authorized
  operator runs it.

Optional: use the TradingView strategy tester for a quick visual screen of
ideas. It is never evidence and creates no ledger rows.

## Revalidated procedure (summary)

| Step | Engine | Data | Variables | Output status |
|---|---|---|---|---|
| 1-2 windows, pairs | Python cached | development | yes | ledger trials |
| 3-5 rules, robustness | Python cached | development | yes, within budget | `RETAIN` / `REJECT` → `DEV_QUALIFIED` / `DEV_REJECTED` |
| 5b independent parity | QuantConnect LEAN cloud (with authority) | QuantConnect hosted data, same period | none (frozen candidate) | parity record; `ENGINEERING_ONLY` if data coverage does not match |
| 6 freeze | — | — | none | `FROZEN` manifest |
| 7 verification | Python + independent recompute (T-X9, T-V2, T-V4) | protected population, one pass | none | `EDGE_VERIFIED` / `NO_EDGE` / `INSUFFICIENT_EVIDENCE` |
| 8 Demo forward | live Demo feed | prospective | none | separate claim (D16) |

Open gaps that block a verified edge from this route:

1. The OD-3 protected population is not yet named.
2. OD-5 (development contract: budget, stop rule, promotion policy) is
   deferred.
3. QuantConnect coverage of the Bybit contract is unconfirmed, and no
   QuantConnect run is authorized yet (proposed OD-d).

## Dependencies on existing decisions

- **D31 / D32:** no research campaign is authorized. Running stages 1-5 on
  real data *is* a development campaign, so FD-1 needs its own explicit
  authority (OD-a).
- **D30 OD-3:** a protected verification population must be named before any
  new child is developed. FD-1 stages 1-5 therefore start only after the OD-3
  exposure audit names that population. Stage 7 stays BLOCKED until OD-3 is met.
- **D33 item 3:** the funnel view waits for C-1 to pass. FD-1 has the same
  precondition.
- **The SMC sweep family stays closed (D33).** Stage 0 may not reopen it.

## Phasing

| Part | Content | Data | Can start |
|---|---|---|---|
| FD-1a | Tooling: stage 1-2 scoring, ledger tagging, holdout-read guard, tests | synthetic fixtures | after approval and after C-1 passes (both met: D34, D36) |
| FD-1b | Campaign: stages 1-5 on B1 and funding carry | development population only | after FD-1a passes Checker and the OD-3 population is named |
| FD-1c | Freeze + verification | protected population, once | after OD-3 is met; separate owner authority |

## Owner decisions (answer with one line)

- **OD-a:** Authorize which parts?
  - (1) FD-1a only
  - (2) FD-1a + FD-1b
  - (3) none

  Recommended: (1) now and (2) after FD-1a passes. Assignment: DeepSeek is
  Maker, Codex runs one Checker round.
- **OD-b:** Sample floor per window/pair cell. Open: first define n (trades,
  setups or bars).
- **OD-d:** Authorize QuantConnect LEAN cloud as the stage 5b independent
  engine: coverage check, LEAN port of the frozen rule, then parity runs.
  Recommended: yes, once a candidate is frozen.
- **OD-c:** Report PF, WFE and Monte Carlo drawdown as descriptive diagnostics,
  never read by `gates.py`. Recommended: yes.

Example reply: `n=setups, OD-b=100`.

## Draft decision entry (filled in only after the owner replies)

> | D34 | 2026-12-03 | **FD-1 accepted: OD-a=__, OD-b=__, OD-c=__.**
> FD-1a tooling (synthetic fixtures) is assigned to DeepSeek, with one Codex
> Checker round. It starts after C-1 passes. FD-1b
> [is / is not] authorized; if authorized, it starts only after FD-1a passes
> and the OD-3 population is named. Stage 7 stays BLOCKED until OD-3 is met.
> No gate threshold changes. PF, WFE and Monte Carlo are descriptive only. No
> trade, commit or push. | Owner: "<quote>". |
> FUNNEL_DEV_CARD.md (link added when recorded) |

Maker prompt, ready to paste once approved:
[DEEPSEEK_FD1_PROMPT.md](DEEPSEEK_FD1_PROMPT.md).


Open decisions OD-b, OD-c and OD-3: planner proposal in [OD_B_C_3_PROPOSAL.md](../OD_B_C_3_PROPOSAL.md).
