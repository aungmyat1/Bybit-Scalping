# Three methods decision memo (T3-7)

Status: Maker output under role override D10 ([DECISIONS.md](../01-charter/DECISIONS.md)). Checked: PASS by a separate Checker ([CHECK_T3_DECISION.md](../evidence/CHECK_T3_DECISION.md)). Demo only; no orders. No profit is stated or implied. Risk sizing is owner-managed and plays no part here.

Scope: the method x instrument matrix of [THREE_METHODS_PLAN.md](../06-plans/THREE_METHODS_PLAN.md). This memo adds no analysis. Every number is copied from the checked evidence: [THREE_METHODS_CRYPTO_V0.md](../evidence/THREE_METHODS_CRYPTO_V0.md) (Checker report [CHECK_T3_CRYPTO_V0.md](../evidence/CHECK_T3_CRYPTO_V0.md), PASS) and [THREE_METHODS_FX_GOLD_EVIDENCE.md](../evidence/THREE_METHODS_FX_GOLD_EVIDENCE.md) (Checker report [CHECK_T3E_FX_GOLD_R2.md](../evidence/CHECK_T3E_FX_GOLD_R2.md), PASS). Gates: [GATES.md](../03-methodology/GATES.md). Earlier scorecard: [METHOD_DECISION.md](./METHOD_DECISION.md).

## 1. Vocabulary

| Verdict | Meaning here |
|---|---|
| EDGE_VERIFIED | Passed every gate on admitted evidence. Used for no cell. |
| NO_EDGE | The rule itself was measured and failed a gate that supports a refutation. |
| INSUFFICIENT_EVIDENCE | Measured or screened, but the sample cannot decide. Not a pass and not a refutation. |
| CLOSED_V0 | Failed the V0 cost screen. Closed, not to be re-tuned. |
| BLOCKED | Cannot run: a required admitted source or unit is missing. |
| SEMANTICS_UNRESOLVED | The rule text is not in the available files, so no detector was written. |
| NOT_RUN | The method's own rule was not measured on that cell. Where only an ANALOGUE exists it is named, and it is not the method. |

## 2. Per-cell verdicts

Evidence links: crypto cells go to [Result per cell](../evidence/THREE_METHODS_CRYPTO_V0.md#result-per-cell); FX and gold cells go to the section named in each row of [THREE_METHODS_FX_GOLD_EVIDENCE.md](../evidence/THREE_METHODS_FX_GOLD_EVIDENCE.md).

| Cell | Verdict | Deciding fact | Evidence |
|---|---|---|---|
| M1 x EURUSD | NOT_RUN | The M1 contract was never measured on FX. The only analogue (LSMC-TD, a different rule) has 21 trades, net -0.166 R, below the 100-trade floor | [5.3](../evidence/THREE_METHODS_FX_GOLD_EVIDENCE.md#53-m1-per-symbol-table-all-recorded-numbers) |
| M1 x GBPUSD | NOT_RUN | Not measured. Analogue: 28 trades, net -0.493 R, below floor | [5.3](../evidence/THREE_METHODS_FX_GOLD_EVIDENCE.md#53-m1-per-symbol-table-all-recorded-numbers) |
| M1 x USDJPY | NOT_RUN | Not measured. Analogue: 25 trades, net +0.417 R, below floor; owner decision LSMC-G1 A forbids selecting the single positive symbol | [5.3](../evidence/THREE_METHODS_FX_GOLD_EVIDENCE.md#53-m1-per-symbol-table-all-recorded-numbers) |
| M1 x XAUUSD | NOT_RUN | Not measured. Analogue (EdgeLab MTF_CONTROL_SHIFT) produced 0 signals, INSUFFICIENT_SAMPLE | [5.2](../evidence/THREE_METHODS_FX_GOLD_EVIDENCE.md#52-edgelab-st_mtf_control_shift-per-cell) |
| M1 x BTC | CLOSED_V0 | Median stop 0.375% costs 0.21R maker (0.83R taker) against the 0.15R cap; 27.6% of 4065 events clear the floor; the RR>=2 stratum also fails | [Result per cell](../evidence/THREE_METHODS_CRYPTO_V0.md#result-per-cell) |
| M1 x ETH | BLOCKED | No admitted ETH data source; Bybit is geo-blocked | [Result per cell](../evidence/THREE_METHODS_CRYPTO_V0.md#result-per-cell) |
| M2 x EURUSD | NOT_RUN | The M2 contract was never measured. Closest analogue (STV2 branch A, Asian-London): DEV 68 trades net -0.365 R, later window 30 trades net -0.017 R, both FAILS_DEV_SCREEN | [6.2](../evidence/THREE_METHODS_FX_GOLD_EVIDENCE.md#62-stv2-branch-a-asian_london-per-symbol) |
| M2 x GBPUSD | NOT_RUN | Not measured. Analogue: DEV 62 trades net -0.395 R; later window 19 trades net -0.177 R | [6.2](../evidence/THREE_METHODS_FX_GOLD_EVIDENCE.md#62-stv2-branch-a-asian_london-per-symbol) |
| M2 x USDJPY | NOT_RUN | Not measured. Analogue: DEV 80 trades net -0.419 R; later window 24 trades net -0.784 R | [6.2](../evidence/THREE_METHODS_FX_GOLD_EVIDENCE.md#62-stv2-branch-a-asian_london-per-symbol) |
| M2 x XAUUSD | NOT_RUN | Not measured. Analogue: DEV 50 trades net -0.389 R (gross +0.0044 R); later window 19 trades net -0.559 R | [6.2](../evidence/THREE_METHODS_FX_GOLD_EVIDENCE.md#62-stv2-branch-a-asian_london-per-symbol) |
| M2 x BTC | NOT_RUN | Not in the M2 contract (matrix cell is n/a) | [THREE_METHODS_PLAN.md](../06-plans/THREE_METHODS_PLAN.md) |
| M2 x ETH | NOT_RUN | Not in the M2 contract (matrix cell is n/a) | [THREE_METHODS_PLAN.md](../06-plans/THREE_METHODS_PLAN.md) |
| M3 x EURUSD, GBPUSD, USDJPY, XAUUSD | NOT_RUN | Not in the M3 contract (BTC and ETH only; matrix cells are n/a) | [THREE_METHODS_PLAN.md](../06-plans/THREE_METHODS_PLAN.md) |
| M3 x BTC | INSUFFICIENT_EVIDENCE | V0 passes (median stop 0.567%, 0.14R maker) on only 21 events over 2.25 years; the V1 gate needs at least 100 trades and 3 years, so the cell is undetermined at V1. See section 3 | [Result per cell](../evidence/THREE_METHODS_CRYPTO_V0.md#result-per-cell) |
| M3 x ETH | BLOCKED | No admitted ETH data source | [Result per cell](../evidence/THREE_METHODS_CRYPTO_V0.md#result-per-cell) |
| LSMC x EURUSD | INSUFFICIENT_EVIDENCE | Unit v1.31 produced 3 positions on DEV against a count gate of 300; no expectancy exists. Generation closed INSUFFICIENT_FEASIBILITY | [7.1](../evidence/THREE_METHODS_FX_GOLD_EVIDENCE.md#71-what-exists) |
| LSMC x GBPUSD | BLOCKED | Unit S3_LSMC_GBPUSD is BLOCKED_D0; only the analogue LSMC-TD exists (28 trades, net -0.493 R, below floor) | [7.3](../evidence/THREE_METHODS_FX_GOLD_EVIDENCE.md#73-lsmc-per-symbol-table) |
| LSMC x USDJPY | BLOCKED | Unit S3_LSMC_USDJPY is BLOCKED_D0; only the analogue exists (25 trades, net +0.417 R, below floor, not to be selected) | [7.3](../evidence/THREE_METHODS_FX_GOLD_EVIDENCE.md#73-lsmc-per-symbol-table) |
| LSMC x XAUUSD | NOT_RUN | No LSMC unit or run exists for gold; XAUUSD needs a new unit | [7.3](../evidence/THREE_METHODS_FX_GOLD_EVIDENCE.md#73-lsmc-per-symbol-table) |
| LSMC x BTC | SEMANTICS_UNRESOLVED | The LSMC rule text is not in the available files; no detector was written and M1 is not a stand-in | [Result per cell](../evidence/THREE_METHODS_CRYPTO_V0.md#result-per-cell) |
| LSMC x ETH | SEMANTICS_UNRESOLVED | Same, and ETH also has no admitted source | [Result per cell](../evidence/THREE_METHODS_CRYPTO_V0.md#result-per-cell) |

Count of verdicts across the 24 matrix cells (the four M3 FX and gold cells are grouped in one row above): EDGE_VERIFIED 0, NO_EDGE 0, INSUFFICIENT_EVIDENCE 2, CLOSED_V0 1, BLOCKED 4, SEMANTICS_UNRESOLVED 2, NOT_RUN 15 (of which 6 are cells outside a contract).

## 3. M3 BTC: why the V0 PASS is not a pass

- The V0 PASS is a cost screen only. It assumes a maker entry and a maker exit. With a maker entry and a taker exit the M3 median cost is about 0.34R, which fails the 0.15R cap (Checker observation 1 in [CHECK_T3_CRYPTO_V0.md](../evidence/CHECK_T3_CRYPTO_V0.md)). The caveat is now in the generated text of [THREE_METHODS_CRYPTO_V0.md](../evidence/THREE_METHODS_CRYPTO_V0.md).
- The median stop (0.567%) sits close to the 0.533% floor.
- 21 events over 2.25 years (2024-01 to 2026-03) cannot meet the V1 sample gate of at least 100 trades and at least 3 years ([GATES.md](../03-methodology/GATES.md)). V1 returns undetermined for an underpowered sample, never a pass and never a refutation. M3 on this data is therefore UNDETERMINED at V1.
- No outcome (win rate or expectancy) was computed for M3, so nothing shows an edge.

## 4. What survives

Nothing is EDGE_VERIFIED. No cell passed the evidence gates. The only cell still alive is M3 x BTC, and it is alive only in the sense that it was not refuted: it is undetermined, rests on 21 events and a maker-exit assumption, and has no outcome measurement. The other cells are closed, blocked, unresolved or never measured.

## 5. Closed, and not to be re-tuned

- **M1 x BTC (CLOSED_V0).** Failed on cost arithmetic (0.21R against 0.15R, and also in the RR>=2, FVG and combined strata). A different reading of M1 is a new registration, not a re-run, and no stop, buffer or target tuning is to be applied to this cell. A fee-tier change would not alter the finding that the stop distribution is too narrow for the venue cost; see the same reasoning in [METHOD_DECISION.md](./METHOD_DECISION.md).
- **M2 FX and gold analogue results.** The closest measurement is negative after assumed costs on all four instruments, and the nearest rule family (Gen-2 V2) failed its robustness gate. Do not re-run M2 unless a rule difference stated in the contract justifies a new registration (plan section 5).
- The per-symbol positive numbers (USDJPY LSMC-TD, and the LONDON_NEWYORK survivors) are not to be selected; the owner already ruled out picking a single positive symbol.

## 6. What would reopen each blocked or undetermined cell

| Cell | What would reopen it |
|---|---|
| M1, M3, LSMC x ETH | An owner-admitted ETH data source (none exists; Bybit is geo-blocked). A new registration is then needed; V0 runs first. |
| LSMC x BTC and ETH | The LSMC rule source (the MT5 strategy 3 rule text) supplied to this repository, then a registration and a detector. Until then nothing is guessed. |
| LSMC x GBPUSD, USDJPY | The MT5 units moving out of BLOCKED_D0 under the owner's data decisions, and a sample that reaches the count gate. |
| LSMC x XAUUSD | A new LSMC unit for gold (protocol guardrail), then a run. |
| FX and gold cells with cost-dependent results (M1, M2 XAUUSD, EURUSD and others) | A measured VT Markets commission, spread and slippage. The commission is OPEN for all four instruments and EdgeLab friction capture is BLOCKED. Until then FX and gold net figures are provisional stress ranges. |
| M1 FX and gold, M2 | A measurement of the contract's own rule (not an analogue), which requires a registration and admitted data. |
| M3 x BTC | More history (a longer window than 2.25 years) and more events, so that the V1 gate (at least 100 trades and 3 years) can return a verdict; a measured cost for the exit order type. If the sample cannot be extended, the cell stays undetermined. |

## 7. What this means for the profit aim

This evidence does not support a profit statement for any method on any instrument. No cell reached an outcome measurement that passed a gate; the one cost-screen pass is a maker-exit assumption on 21 events. The plan's own expectation, that most M5 to M15 sweep cells would fail on cost arithmetic, held for M1 on BTC. The FX and gold cells remain unmeasured at the method level and depend on VT commission terms that are still open. The remaining candidates are the ones already in [PROFIT_FIRST_PLAN.md](../06-plans/PROFIT_FIRST_PLAN.md): B1 H4 trend following (Track A forward clock, still unproven and not approved) and delta-neutral funding carry (Track C). Either may also end as unproven. Nothing here authorises live trading.

## 8. Limits of this evidence

- BTC cells use a Binance spot proxy for the Bybit perpetual (Bybit is geo-blocked); spot has no funding and slightly different prices and wicks. Named deviation D-F in the evidence.
- The DEV cut-off (before 2026-04-01 UTC) is an agent choice; the owner has not selected MT5 DEV/VAL/HOLD dates. Results are exploratory and are not gate evidence for the MT5 programme.
- EdgeLab FX and gold costs are assumed (frozen from public sources) and EdgeLab data is 2017 or earlier retail history; the closest measurements are ANALOGUE, not the contracts.
- VT Markets commission is OPEN, and no spread, slippage or swap was measured for the 2000-2017 corpus. Crypto costs are the project `costs-v1` maker and taker fees only; spread, funding and swap are not modelled.
- V0 is a cost screen on the stop distribution; it says nothing about edge.
- The Checker verified implementation fidelity of the crypto detectors, not that the close-break fractal reading of structure is the contract's own.
