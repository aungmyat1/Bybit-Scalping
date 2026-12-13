# Three methods on FX majors and gold: what already-recorded evidence says

Status: Maker output for task cards T3-E and the FX/gold part of T3-1. Checked: PASS after one rework by a separate Checker ([CHECK_T3E_FX_GOLD.md](./CHECK_T3E_FX_GOLD.md), [CHECK_T3E_FX_GOLD_R2.md](./CHECK_T3E_FX_GOLD_R2.md)).
Role: temporary Maker under decision D10 in [DECISIONS.md](../01-charter/DECISIONS.md); see [ROLES.md](../01-charter/ROLES.md).
Plan: [THREE_METHODS_PLAN.md](../06-plans/THREE_METHODS_PLAN.md). Gate definitions: [GATES.md](../03-methodology/GATES.md).
Demo only. This document states no profit and implies none. Risk sizing is owner-managed and plays no part here.

Everything below is copied from two read-only clones. Nothing was re-run. No data was downloaded. No number was computed
by the Maker except where the text says "computed here"; in this document nothing is computed. A statement that a thing
was not found means it was not found in those clones.

## 1. Sources and how they are cited

Two read-only clones were read. Paths below are relative to the clone root.

| Short name | Clone | Used for |
|---|---|---|
| EdgeLab | `ag-edgelab` | FX and gold campaigns on HistData M1 (2000-2017), friction authority |
| MT5 | `mt5-1144985` | Strategy contracts, VT Markets data admission, LSMC family results, gate status |

sha256 values are of the file bytes as read in the clone (computed with `sha256sum`). Where a campaign records its own hash
in its report, that hash is given as "recorded".

Method contracts used:

| Method | Contract file | sha256 | Contract status |
|---|---|---|---|
| M1 ST_LARGE_SMC_V1 v1.1.3 | `mt5-1144985/Strategies/ObjectiveB/ag-contracts/ST_LARGE_SMC_V1_1_1_3.yaml` | `e5f04912695967fdc95178e0f862d9c2af47f56529f8c97b1a8a104198f1aa7b` | CANDIDATE_PENDING_OWNER_CONFIRM, economic_status NOT_EVALUATED |
| M2 ST_ASIAN_SWEEP_5R_V1 v1.2.0 | `mt5-1144985/Strategies/ObjectiveB/ag-contracts/ST_ASIAN_SWEEP_5R_V1_2_0.yaml` | `c96221e69ad10bd016d072688c3cf791caaac9afe4bdb74be289cc50f5b34770` | LOGIC_FREEZE, edge_status NOT_VERIFIED, economic_status NOT_VERIFIED |
| LSMC | `mt5-1144985/claude/handoff/lsmc-family-refinement-protocol-v1_3.md` | `285ec833c461fde3d47fed00ae5f194ba1b38fa2f65443080d868a245ec2071c` | Family track, DEV only, no edge verified |

M2 is transcribed to [specs/m2-asian-sweep-fx-v1.json](../../specs/m2-asian-sweep-fx-v1.json) (TRANSCRIPTION, edge_status NOT_VERIFIED).

## 2. Closeness labels

| Label | Meaning used here |
|---|---|
| EXACT | The measured rule is the method's own rule on the same instrument |
| CLOSE | Same rule family, timeframe and instrument; named rule differences exist (listed per cell) |
| ANALOGUE | Same broad idea (liquidity sweep or smart-money structure) but a different rule family, timeframe stack or exit |
| NONE | No measurement of that kind exists |
| NOT RUN | Nothing was found that was run for the cell |

A label says how close the rule is. It does not say the number is good or bad.

## 3. Cell map

One row per method x instrument. "Headline" is the single most relevant recorded number; the full numbers are in sections 5 to 7.

| Cell | Closest measurement | Closeness | Headline (as recorded) | Verdict as recorded |
|---|---|---|---|---|
| M1 x EURUSD | MT5 LSMC-TD v1, EURUSD-VIP DEV | ANALOGUE | 21 closed trades, net expectancy -0.16592601 R | DESCRIPTIVE ONLY (below 100-trade floor); family closed INSUFFICIENT_FEASIBILITY |
| M1 x GBPUSD | MT5 LSMC-TD v1, GBPUSD-VIP DEV | ANALOGUE | 28 closed trades, net expectancy -0.49345845 R | DESCRIPTIVE ONLY |
| M1 x USDJPY | MT5 LSMC-TD v1, USDJPY-VIP DEV | ANALOGUE | 25 closed trades, net expectancy +0.41663097 R | DESCRIPTIVE ONLY; no USDJPY-only selection (owner decision LSMC-G1 A) |
| M1 x XAUUSD | EdgeLab ST_MTF_CONTROL_SHIFT_V1 and V2, XAUUSD cells | ANALOGUE | 0 signals, 0 closed trades | INSUFFICIENT_SAMPLE |
| M2 x EURUSD | EdgeLab SESSION_TRADE_V2 branch A_SWEEP_REENTRY, ASIAN_LONDON | ANALOGUE | DEV 68 trades, net -0.3650 R (gross -0.1676); OOS 30 trades, net -0.0169 R | DEV FAILS_DEV_SCREEN; OOS FAILS_DEV_SCREEN (the branch A REJECT is the OOS gate on the four LONDON_NEWYORK survivors, section 6.2, not a verdict on this cell) |
| M2 x GBPUSD | same | ANALOGUE | DEV 62 trades, net -0.3950 R (gross -0.2272); OOS 19 trades, net -0.1765 R | DEV FAILS_DEV_SCREEN; OOS INSUFFICIENT_SAMPLE |
| M2 x USDJPY | same | ANALOGUE | DEV 80 trades, net -0.4188 R (gross -0.2766); OOS 24 trades, net -0.7841 R | DEV FAILS_DEV_SCREEN; OOS INSUFFICIENT_SAMPLE |
| M2 x XAUUSD | same | ANALOGUE | DEV 50 trades, net -0.3890 R (gross +0.0044); OOS 19 trades, net -0.5592 R | DEV FAILS_DEV_SCREEN; OOS INSUFFICIENT_SAMPLE |
| LSMC x EURUSD | MT5 S3_LSMC_EURUSD v1.31 Tester DEV (rule), plus LSMC-TD v1 | EXACT (v1.31, log line only); ANALOGUE (LSMC-TD) | v1.31: 3 positions vs count gate 300; LSMC-TD: 21 trades, net -0.16592601 R | v1.31 INSUFFICIENT; LSMC-TD DESCRIPTIVE ONLY |
| LSMC x GBPUSD | MT5 LSMC-TD v1, GBPUSD-VIP DEV | ANALOGUE | 28 closed trades, net -0.49345845 R | DESCRIPTIVE ONLY; v1.31 unit BLOCKED_D0 |
| LSMC x USDJPY | MT5 LSMC-TD v1, USDJPY-VIP DEV | ANALOGUE | 25 closed trades, net +0.41663097 R | DESCRIPTIVE ONLY; v1.31 unit BLOCKED_D0 |
| LSMC x XAUUSD | none | NONE | NOT RUN | NOT RUN |

M1 and LSMC share the "smart-money sweep and change of character" idea. The MT5 protocol states that the lineage between the
MT5 LSMC v1.31 rules and the ST_LARGE_SMC_V1 contract is not confirmed (protocol v1.3, "Repo resources" table). They are
therefore kept as separate methods here, and no LSMC number is presented as an M1 EXACT result.

## 4. Data, partition and friction by source

| Source | Instruments and window | Partition and what was opened | Friction |
|---|---|---|---|
| EdgeLab SESSION_TRADE_V2 (STV2) | HistData M1, 2017, four symbols | DEV 2017-01-01 to 2017-09-01. OOS 2017-09-01 to 2017-12-01 was opened, for frozen DEV survivors. Hold-out 2017-12-01 to 2018-01-01 not touched | Frozen assumed model, not measured at VT Markets (see section 8) |
| EdgeLab ALD V2 and V1 multi-year | HistData M1, EURUSD/GBPUSD/USDJPY 2000-2017, XAUUSD 2009-2017, 63 symbol-years | DEV only, each year `[Y-01-01, Y-09-01)`. OOS_OPENED NO, HOLDOUT_TOUCHED NO | None applied; ECONOMIC_EDGE NOT_ESTIMABLE |
| EdgeLab MTF_CONTROL_SHIFT V1/V2 | HistData M1, 2017, four symbols | DEV 2017-03-01 to 2017-09-01 (warm-up 2017-01-01 to 2017-03-01). OOS NOT_RUN (no survivor). Hold-out not touched | Model recorded as available, zero fills so zero cost applied |
| EdgeLab C3 (context only) | HistData M1, 2017, four symbols | DEV 2017 only; OOS opened once 2017-09-01 to 2017-12-01. Hold-out not touched | None; gross structural R only |
| MT5 LSMC v1.31 and LSMC-TD | VT Markets tick quotes, EURUSD-VIP, GBPUSD-VIP, USDJPY-VIP | DEV 2025-01-02 to 2025-09-29 23:57:59 server time. VAL and HOLD sealed, not loaded for the EURUSD unit (decision A3-P1); no VAL/HOLD dates are recorded for GBPUSD and USDJPY, where only DEV was run | Spread from real ticks; commission OPEN (observed 0 used); swap from terminal snapshot; slippage 0.3 pip (stress 1.0 pip) |

## 5. M1 (ST_LARGE_SMC_V1) cells

### 5.1 What exists

No measurement of the M1 contract (D1 context, H1 bias and point of interest, M5 sweep then change of character, RR >= 2 to external
liquidity) was found on FX or gold, in either clone. Two ANALOGUE families were found.

A. MT5 LSMC-TD v1 (Python harness, LSMC family, new unit, not a child of v1.31). Differences from M1: setup zone is the first touch
of an H4 zone, not an H1 point of interest; D1 and W1 are shadow flags, not gates; the sweep before the change of character is a
shadow flag; exit is a fixed 2.0R target with stop at the zone-tap swing, not a structural external-liquidity target.
Design file `claude/handoff/lsmc-td-design-v1.md`, sha256 `096dc5b1bdc9248d41b64e6fa3e3c58dc5dd7f5c63bcfde9c823f3dee6c15dfe`.
Results are in section 7 (they are the same numbers).

B. EdgeLab ST_MTF_CONTROL_SHIFT V1 and V2 (D1/H4 bias, H4 point of interest, H1 control shift, M15 refinement, limit entry,
TP1 2R on 50%). Different timeframe stack and an H1 control-shift trigger. This is the only EdgeLab SMC-style campaign on all four
symbols including XAUUSD.

### 5.2 EdgeLab ST_MTF_CONTROL_SHIFT per cell

Source files (EdgeLab), sha256 of bytes:

| File | sha256 |
|---|---|
| `artifacts/mtf_control_shift_v1/final_report.md` | `1b11c4b4d5597141aeffe3901c68dcb43af8fdd39cd10368f2606414706a3460` |
| `artifacts/mtf_control_shift_v1/dev_matrix.csv` | `38c19cfbef105fc165406aff9b22d393b3a7d24efb3d5095b1cca2ca03f05ceb` |
| `artifacts/mtf_control_shift_v1/v2_dev_report.md` | `fd4c218b6ae514959b2cb1e016d129b7b1c04bc7bcde766470e460e24526b3b1` |
| `artifacts/mtf_control_shift_v1/v2_dev_matrix.csv` | `38c19cfbef105fc165406aff9b22d393b3a7d24efb3d5095b1cca2ca03f05ceb` |
| `strategies/ST_MTF_CONTROL_SHIFT_V1.yaml` | `41fdc4c142e6492c376c1dec1c5b9f4c7bfd6c3525543118598567ce6a48e215` |
| `strategies/ST_MTF_CONTROL_SHIFT_V2.yaml` | `f4910c4bf8a78b31a11b85956c471da77eed63e6530d7d841efb32273e93d768` |

Recorded funnel (V1, DEV): D1/H4 aligned 2,246; fresh H4 POI 2,129; H4 POI reached 170; true H1 control shifts 0; M15 refinements 0;
valid geometry 0; limit fills 0; closed trades 0. V2 (H1 freshness 4 to 24 bars): H1 shifts 18, M15 refinements 0, closed 0.
A later V3 preregistration records 0 structural triggers (`v3_hypothesis_report.md`, sha256 `b3c3ef6433d279a046e162dc4ca88c101f82ead3fa757accdb88176a6edba524`); no V3 economic replay was run.

Per symbol (V1 and V2 matrices are identical, every cell zero):

| Symbol | Session | Signals | Closed | Net R | Net expectancy | Verdict |
|---|---|---:|---:|---|---|---|
| EURUSD | ASIAN_LONDON | 0 | 0 | null | null | INSUFFICIENT_SAMPLE |
| EURUSD | LONDON_NEWYORK | 0 | 0 | null | null | INSUFFICIENT_SAMPLE |
| GBPUSD | ASIAN_LONDON | 0 | 0 | null | null | INSUFFICIENT_SAMPLE |
| GBPUSD | LONDON_NEWYORK | 0 | 0 | null | null | INSUFFICIENT_SAMPLE |
| USDJPY | ASIAN_LONDON | 0 | 0 | null | null | INSUFFICIENT_SAMPLE |
| USDJPY | LONDON_NEWYORK | 0 | 0 | null | null | INSUFFICIENT_SAMPLE |
| XAUUSD | ASIAN_LONDON | 0 | 0 | null | null | INSUFFICIENT_SAMPLE |
| XAUUSD | LONDON_NEWYORK | 0 | 0 | null | null | INSUFFICIENT_SAMPLE |

The report states these are "INSUFFICIENT_SAMPLE, not zero-profit trades". Mean R before and after friction: not available (no trades).
Bootstrap interval: not applicable. OOS: NOT_RUN, hold-out untouched. Window: one calendar year (2017), DEV from 2017-03-01 to 2017-09-01.

### 5.3 M1 per-symbol table (all recorded numbers)

| Symbol | EdgeLab MTF_CONTROL_SHIFT (ANALOGUE) | MT5 LSMC-TD v1 DEV (ANALOGUE), net after spread, swap, slippage, commission 0 | Contract-exact M1 |
|---|---|---|---|
| EURUSD | 0 trades, INSUFFICIENT_SAMPLE | 21 trades, net -0.16592601 R, PF 0.77556793 | NOT RUN |
| GBPUSD | 0 trades, INSUFFICIENT_SAMPLE | 28 trades, net -0.49345845 R, PF 0.41950544 | NOT RUN |
| USDJPY | 0 trades, INSUFFICIENT_SAMPLE | 25 trades, net +0.41663097 R, PF 1.77147877 | NOT RUN |
| XAUUSD | 0 trades, INSUFFICIENT_SAMPLE | NOT RUN | NOT RUN |

### 5.4 What this means for profit (M1)

Nothing recorded supports a profit statement for M1 on any of the four instruments. The EdgeLab SMC-style rule produced no trades,
so it yields no expectancy in either direction. The LSMC-TD figures are on a different rule, are below the harness's own
100-trade floor, and cover three symbols with opposite signs; the recorded text says they are descriptive and no edge claim follows.
Whether the M1 contract itself has any expectancy on these instruments is NOT RUN.

## 6. M2 (ST_ASIAN_SWEEP_5R_V1) cells

### 6.1 What exists

No EXACT measurement was found. The MT5 programme preregistered an in-sample Tester run of the ASW EA on EURUSD and GBPUSD
(`claude/asw-is-preregistration__P.md`, written for contract version 1.1.3, EA v0.11, sha256 recorded in that file for the EA source, not for results).
No result file for it (the named `baselines/ASW_IS_*.html`) is in the clone. The collaboration log shows only contract-reconciliation
and fixture work for ASW (`claude/AI_COLLABORATION_LOG.md`, sha256 `69f449ebcd91d93adc0f1c23a4e1f38cb0d0466920ecedb6ee72286688d70d1a`).
So the MT5 side of M2 is NOT RUN as far as recorded.

Closest EdgeLab measurement: SESSION_TRADE_V2 (STV2) branch A_SWEEP_REENTRY, session pair ASIAN_LONDON, M15, all four M2 instruments.
Frozen STV2 contract: `src/ag_edgelab/campaigns/session_trade_v2/frozen/SESSION_TRADE_V2.yaml`, sha256 `7ab875be61b099fce8f6380c9c3be3d7b69629494f466111f03cbe6ece7f466b`.

Rule comparison, STV2 branch A against M2 v1.2.0 (from the two contract files):

| Item | M2 v1.2.0 | STV2 branch A | Same? |
|---|---|---|---|
| Timeframe | M15 | M15 | yes |
| Instruments | EURUSD, GBPUSD, USDJPY, XAUUSD | same four | yes |
| Sweep rule | candle beyond reference extreme and close back inside | boundary breach and same-candle M15 close back inside | yes in substance |
| Dual-side sweep | reject (AMBIGUOUS_DUAL_SWEEP) | NO_TRADE (ambiguous) | yes |
| Stop | entry -/+ 25% of reference range; must clear the sweep wick | R = 25% of range; stop must protect the swept extreme | yes in substance |
| Reference window (UTC) | 00:00 to 06:00 | 22:00 to 06:00 | no |
| Trade window (UTC) | 07:00 to 11:00 | 06:00 to 09:00 | no |
| First leg | 75% to the opposite reference boundary, then stop to breakeven | 75% at 4R, then runner breakeven | no |
| Second leg | 25% to 5R | 25% to 5R cap | yes |
| Spread gate | max 2.0 pips and max 0.15 R, both must pass | none in the rule; cost modelled after the fact | no |
| Entry | confirmation candle close | not stated in the frozen file for branch A | not determined |
| Other session pair | none in v1.2.0 | also LONDON_NEWYORK | extra |

Because of the window, first-leg (a different exit) and gate differences, the label is ANALOGUE under the section 2 definition: STV2 is the nearest campaign (same family, instruments and R definition), not the M2 rule. Neither EXACT nor CLOSE applies.

### 6.2 STV2 branch A, ASIAN_LONDON, per symbol

Sources (EdgeLab), sha256 of bytes:

| File | sha256 |
|---|---|
| `artifacts/session_trade_v2_economic_matrix/final_report.md` | `754518079d81f57c489da019737967f26a41b069617ca0aa4ec8a683f1584095` |
| `artifacts/session_trade_v2_economic_matrix/final_report.json` | `8ac4eebcc5497830ec4f95f84973e575e64e5706ec854f2a7108d8ff9b56f781` |
| `artifacts/session_trade_v2_economic_matrix/dev_result.json` | `12153d6a964dad308d5683427035723e752595dbacf90c15f759cd6469283e95` |
| `artifacts/session_trade_v2_economic_matrix/oos_result.json` | `4345b6961be662918c9aa19cf3bc4d012e19530b109e3328c19b72f18c61491f` |
| `artifacts/session_trade_v2_economic_matrix/ledger.jsonl` | `5bb720aed1a8a39b26101af2ef81c9e80e349087131a450472c4edc96294cf75` |

Recorded in R per closed trade. "Interval" is the per-cell bootstrap interval stored in `final_report.json` as
`net_expectancy_ci_low` and `net_expectancy_ci_high` (the report's headline text calls its bootstrap a 90% interval; the confidence level
of the per-cell fields is not stated separately).

DEV, 2017-01-01 to 2017-09-01:

| Symbol | Closed trades | Mean R before friction | Mean R after friction | Interval on net mean | Net PF | Mean friction per trade (R) | Status |
|---|---:|---:|---:|---|---:|---:|---|
| EURUSD | 68 | -0.1676 | -0.3650 | [-0.797, +0.0994] | 0.6346 | 0.1974 | FAILS_DEV_SCREEN |
| GBPUSD | 62 | -0.2272 | -0.3950 | [-0.8162, +0.0792] | 0.5971 | 0.1678 | FAILS_DEV_SCREEN |
| USDJPY | 80 | -0.2766 | -0.4188 | [-0.7752, -0.0126] | 0.5702 | 0.1422 | FAILS_DEV_SCREEN |
| XAUUSD | 50 | +0.0044 | -0.3890 | [-0.9127, +0.2137] | 0.6538 | 0.3933 | FAILS_DEV_SCREEN |

OOS, 2017-09-01 to 2017-12-01 (OOS was opened; the four ASIAN_LONDON cells were DEV-rejected, so they were not part of the OOS promotion gate, but the report prints them):

| Symbol | Closed trades | Mean R before friction | Mean R after friction | Interval on net mean | Net PF | Status as printed |
|---|---:|---:|---:|---|---:|---|
| EURUSD | 30 | +0.1823 | -0.0169 | [-0.7019, +0.7836] | 0.9813 | FAILS_DEV_SCREEN |
| GBPUSD | 19 | -0.0047 | -0.1765 | [-0.96, +0.7644] | 0.809 | INSUFFICIENT_SAMPLE |
| USDJPY | 24 | -0.6207 | -0.7841 | [-1.1724, -0.1977] | 0.2646 | INSUFFICIENT_SAMPLE |
| XAUUSD | 19 | -0.1606 | -0.5592 | [-1.3921, +0.3193] | 0.5259 | INSUFFICIENT_SAMPLE |

For completeness, the other session pair of the same branch (LONDON_NEWYORK, which M2 v1.2.0 does not contain; labelled ANALOGUE for M2).
These four cells were the DEV survivors frozen for OOS:

| Symbol | DEV trades | DEV gross | DEV net | DEV interval | OOS trades | OOS gross | OOS net | OOS interval | OOS status |
|---|---:|---:|---:|---|---:|---:|---:|---|---|
| EURUSD | 72 | +0.2156 | +0.0867 | [-0.3779, +0.6016] | 34 | -0.0716 | -0.2032 | [-0.8235, +0.5609] | FAILS_DEV_SCREEN |
| GBPUSD | 61 | +0.1057 | +0.0042 | [-0.5041, +0.5373] | 25 | -0.1536 | -0.2579 | [-0.8985, +0.5906] | INSUFFICIENT_SAMPLE |
| USDJPY | 87 | +0.2576 | +0.1081 | [-0.3366, +0.5948] | 28 | +0.6461 | +0.4713 | [-0.4162, +1.4058] | INSUFFICIENT_SAMPLE |
| XAUUSD | 62 | +0.5097 | +0.0828 | [-0.4675, +0.6687] | 33 | +0.0829 | -0.3558 | [-1.0115, +0.411] | FAILS_DEV_SCREEN |

Pooled over the four frozen survivors, OOS gate: 120 closed trades, net R -11.9036, net expectancy -0.0992, bootstrap 90% interval
[-0.4681, 0.2948], net PF 0.8955; GATE RESULT FAIL. Branch verdict as recorded: "BRANCH_A_VERDICT (A_SWEEP_REENTRY): REJECT (fails OOS)".
Lifecycle: stage reached FROZEN_FOR_OOS; OOS_PASS FAIL, WALK_FORWARD_PASS FAIL, EDGE_VERIFIED FAIL. Hold-out untouched.
Combined figure, not a branch A number: pooled DEV over branches A, B and C and both session pairs (all authoritative cells): 546 trades (branch A 542, branch B 3, branch C 1; branch A alone: net expectancy -0.1499, PF 0.8412, final_report.md by_branch row), net expectancy -0.1480, 90% interval [-0.3112, 0.0302], net PF 0.8432.

The mean friction per trade in the table is the EdgeLab model's cost divided by the trade's own R. It is shown for orientation next to the V0
threshold of 0.15 R in [GATES.md](../03-methodology/GATES.md). It is not a V0 verdict: V0 uses the median stop and measured round-trip cost, and the cost here is assumed (section 8).

### 6.3 Other EdgeLab measurements on the same four symbols (ANALOGUE for M2)

Gen-2 Asian liquidity displacement, V2 (research rule: Asian or London-New York reference session boundary interaction, branch A sweep-reclaim reversal
and branch B breakout-retest, M5 market-structure confirmation, mechanical targets; 5R is diagnostic only). Different rule family from M2.

| File | sha256 |
|---|---|
| `data/artifacts/gen2_asian_liquidity_displacement_v2/final_report.json` | `8e5659d7d5a67c9dc2f6d3e27cdcf0ed0dba03402f76aa8dd59aba85c9aaaa0b` |
| `data/artifacts/gen2_asian_liquidity_displacement_v2/pre_oos_gate_result.json` | `d229cfa6c6a85d472b8c752164fbc511d62e40ab32b107cde94626b29ae78e7d` |
| `data/artifacts/gen2_asian_liquidity_displacement_v2/symbol_session_matrix.csv` | `dd833f307acfd80a1ec92f81ff9a3c8e01016fcb605935ad8fe55067ca1be444` |
| `docs/research/GEN2_ALD_V2_DEV_REPORT.md` | `a57aab11253480533d1dc7b03687a3a5533eef9290ba1a54ead4611aad122b53` |
| preregistration (recorded in the report) | `c914c657097bb262c67ca119204ee6182cf7938b9176950643ee947d80349b9f` |

Recorded: 26,814 opportunities; 1,934 completed trades; DEV only, 18 years, 63 symbol-years; OOS_OPENED NO; HOLDOUT_TOUCHED NO; no friction applied
(ECONOMIC_EDGE NOT_ESTIMABLE). Pooled structural expectancy -0.0042 R, 95% bootstrap interval [-0.061856, +0.054968] (5,000 resamples, seed 20251005).
PRE_OOS_RESULT FAIL. Failed axes: BOOTSTRAP, BRANCH_STABILITY, CONCENTRATION, REGIME_STABILITY, SESSION_STABILITY, STRUCTURAL_CAPABILITY, SYMBOL_STABILITY, TAIL_DEPENDENCE, YEAR_STABILITY.
Without the best trade -0.011787 R; without the best 5% (97 trades) -0.191458 R. Next step recorded: no OOS; any revision needs a new preregistration.

Per symbol (before friction, all branches and sessions of V2 pooled within the symbol):

| Symbol | Completed trades | Mean structural R (no friction) | Data years |
|---|---:|---:|---|
| EURUSD | 531 | +0.088284 | 2000-2017 |
| GBPUSD | 482 | -0.045876 | 2000-2017 |
| USDJPY | 501 | +0.006844 | 2000-2017 |
| XAUUSD | 420 | -0.08654 | 2009-2017 |

By session (pooled over symbols): ASIAN_LONDON 1,123 trades +0.030588 R; LONDON_NEWYORK 811 trades -0.052407 R. By branch: A 1,306 trades +0.035819 R; B 628 trades -0.087469 R.
The campaign report states the spread between symbols and branches is well inside the bootstrap noise band of the pooled estimate and that choosing the better half would be post-hoc selection.
A per-symbol bootstrap interval is not recorded; only the pooled interval is.

Gen-2 V1 (strict multi-year replay of the earlier rule), same corpus: pooled 35 entries against a floor of 100, `MULTIYEAR_DEV_INSUFFICIENT_SAMPLE`.
`data/artifacts/gen2_asian_liquidity_displacement_v1_multiyear/final_report.md` sha256 `7386355376b1da04b9895acd8d06f2cd9dae7217a7641bad3b6edc2bdaaee624`;
`symbol_session_matrix.csv` sha256 `2865f5adf0b54e45aac0beb5d0cdcd34dcf8d2f6c87d204098720229d5f59bf6`.
Per symbol entries and the file's `management_expectancy_R` column (friction treatment not stated in that file): EURUSD 5 trades -0.1149; GBPUSD 10 trades -0.1982; USDJPY 6 trades -0.0070; XAUUSD 14 trades -0.2318; pooled 35 trades -0.1670.
Every symbol is flagged starved. These sample sizes are too small for any reading.

### 6.4 M2 per-symbol summary

| Symbol | Closeness | Closest measurement | Net R after assumed friction (DEV, OOS) | Verdict |
|---|---|---|---|---|
| EURUSD | ANALOGUE | STV2 A, ASIAN_LONDON | -0.3650 (68), -0.0169 (30) | DEV fail; OOS fail (not gated; the REJECT belongs to the LONDON_NEWYORK gate) |
| GBPUSD | ANALOGUE | STV2 A, ASIAN_LONDON | -0.3950 (62), -0.1765 (19) | DEV fail; OOS insufficient sample |
| USDJPY | ANALOGUE | STV2 A, ASIAN_LONDON | -0.4188 (80), -0.7841 (24) | DEV fail; OOS insufficient sample |
| XAUUSD | ANALOGUE | STV2 A, ASIAN_LONDON | -0.3890 (50), -0.5592 (19) | DEV fail; OOS insufficient sample |

### 6.5 What this means for profit (M2)

The closest recorded measurement of the M2 rule family, on 2017 data, is negative after the assumed costs in all four Asian-London cells on DEV, and negative again on the later window in all four.
Before costs it is negative in three of four DEV cells and about zero in the fourth (XAUUSD +0.0044 R). Most per-cell intervals include zero, because the samples are small; two cells (USDJPY on DEV and on the later window) have intervals wholly below zero.
The more different rule family (Gen-2 V2) measured about zero before costs on a large sample and failed its robustness gate. Neither supports a profit statement. Neither is the M2 contract: windows, first-leg target and spread gate differ,
the data is 2000-2017 retail-feed history rather than VT Markets quotes, and the costs were assumed from public web sources. The M2 contract itself is NOT RUN on any instrument.

## 7. LSMC cells

### 7.1 What exists

All from the MT5 programme, VT Markets tick data, DEV window 2025-01-02 to 2025-09-29 (server time). No EdgeLab measurement of LSMC was found (a search of the clone for LSMC and LARGE_SMC found nothing).
Admission: `claude/data_admission/data_admission.csv`, sha256 `22028cfa372176e63f422705531e9a11c01b641ca69bf685670d64488ac3bf54`. Gate status: `engineering/backtest_package/gate_status.json`,
sha256 `00d0f7954d8ff714e2e74ce75f0374b6e828027fe514a0c7755b9e7d3f387014`.

| Item | Recorded | Source |
|---|---|---|
| S3_LSMC_EURUSD v1.31, Tester DEV, 4 runs authorised 2026-11-15 | Closed 2026-11-15: "3 positions on DEV 2025-01-02..2025-09-29 vs count gate n >= 300; no P&L verdict; v1.31 frozen" | log line 3305 of the collaboration log (sha256 above). The Tester report files are not in the clone |
| Event screen, EURUSD-VIP DEV | N=1: 6 events; N=6: 25 events; INSUFFICIENT_SAMPLE against a floor of 100; economics not run; about 3 core events per month | log lines 3388 and 3525; `claude/handoff/evidence/M-20261116-01/screen-summary.md` sha256 `990cdde121db77c727bcd56758bf524bffe77a5ec7aab79c458ac94a145e7e9a` |
| LSMC-TD v1, three symbols | descriptive, below the 100-trade floor; see table | `claude/handoff/evidence/M-20261116-05/*/final.md` |
| Generation closed | "LSMC-G1 A: close LSMC generation 1 as INSUFFICIENT_FEASIBILITY (v1.31, LSMC_F2_CHOCH_N, LSMC-TD v1 frozen descriptive; no USDJPY-only selection)" | log line 3526 |
| Unit status | S3_LSMC_EURUSD D0_ADMITTED_DEV; S3_LSMC_GBPUSD and S3_LSMC_USDJPY BLOCKED_D0; no XAUUSD unit; mt5_launch_allowed false, edge_evidence_allowed false | gate_status.json |
| XAUUSD-VIP data | admitted by the owner 2026-11-06 for counts and DEV research (row XAUUSD-VIP: DATA_PASS, ADMIT), but no LSMC unit or run exists for it | data_admission.csv; protocol v1.3 guardrail 5 ("XAUUSD needs a new unit") |

### 7.2 LSMC-TD v1 per symbol (DESCRIPTIVE ONLY)

Source files (MT5), sha256 of bytes: EURUSD `final.md` `29c694cd5da7aab7c575101f255f787c6c5bf4eca63946f6d55ff310b9199a59`; GBPUSD `6666e035db1d2f5fdb01092b433367af97ce8c6b476d1a8ee8768087ea92b9b3`;
USDJPY `7a155b75d02ad1551dde2fabfa8fc51413099101ac2d73676f8fb72398e92304`; pooled `2d014364745275afd05e80b1a015108ab48b9b95234ce4f2485dfaa7c62ba974`;
`M-20261116-05/README.md` `933d90b5041ce6777c0ff793df0cc7fd9148400d12959741a3daf64f2371946f`. Raw data identities recorded: EURUSD `e99faef600862e363bc08ddef0469bf4d07001871bb640b48dddca09b2248a80`, GBPUSD `196af73fb4219830fe2f7b11d8a9ada6df5adc96b6b1197dc2b0f5d8aefeaf23`, USDJPY `1799053fbc29ea607d2c0526ce4a51e0a768a024ef6b5d0e4b6b22423bb17ed5`.

| Symbol | Setups | CHOCH | Closed trades | Net expectancy (R) | Win rate | Net PF | Avg win / avg loss (R) |
|---|---:|---:|---:|---:|---:|---:|---|
| EURUSD | 152 | 54 | 21 | -0.16592601 | 0.28571429 | 0.77556793 | +2.00686173 / -1.03504111 |
| GBPUSD | 152 | 58 | 28 | -0.49345845 | 0.17857143 | 0.41950544 | +1.997 / -1.03486246 |
| USDJPY | 164 | 53 | 25 | +0.41663097 | 0.48 | 1.77147877 | +1.99306878 / -1.03854239 |
| Pooled | 468 | 165 | 74 | -0.09304741 | 0.31081081 | 0.86966301 | +1.99752155 / -1.03585302 |

Net means after spread from ticks, swap from a terminal snapshot, 0.3 pip slippage, and commission 0 (commission terms OPEN). Mean R before friction: not given in the `final.md` files; the per-trade rows are in `setups.csv`, which was not summarised here.
Bootstrap interval: not recorded. The harness labels every number "DESCRIPTIVE ONLY - not edge evidence" because each is below its own 100-trade floor. The owner decision recorded with the review (log line 3526) is that the single positive symbol is not to be selected.
The planner review notes about 8 trades per month, so the count gate is not reachable in the DEV window, MAE median -1.03 R, and clustering of USD pairs within 60 minutes.
OOS or hold-out: neither opened (VAL 2025-10-01 to 2026-02-28 and HOLD 2026-03-01 to 2026-09-01 are recorded as sealed for the EURUSD unit).

### 7.3 LSMC per-symbol table

| Symbol | Closeness | Closest measurement | Recorded | Verdict |
|---|---|---|---|---|
| EURUSD | EXACT (v1.31, log line only) and ANALOGUE (LSMC-TD) | v1.31 Tester DEV; LSMC-TD | 3 positions; 21 trades net -0.16592601 R | INSUFFICIENT; DESCRIPTIVE ONLY |
| GBPUSD | ANALOGUE | LSMC-TD | 28 trades net -0.49345845 R | DESCRIPTIVE ONLY; v1.31 BLOCKED_D0 |
| USDJPY | ANALOGUE | LSMC-TD | 25 trades net +0.41663097 R | DESCRIPTIVE ONLY; v1.31 BLOCKED_D0 |
| XAUUSD | NONE | none | NOT RUN | NOT RUN |

### 7.4 What this means for profit (LSMC)

The only recorded LSMC rule result is a count: 3 positions on EURUSD DEV against a gate of 300, so no expectancy exists for the v1.31 rule. The family harness reports one negative, one strongly negative and one positive
symbol on 21 to 28 trades each, all below the harness floor, with commission unset. That cannot support a profit statement and the owner already ruled out picking the positive symbol. Gold is NOT RUN.

## 8. Friction and VT Markets commission status

| Question | Status | Source |
|---|---|---|
| VT Markets commission terms | OPEN. "no written account-specific terms" for EURUSD-VIP, GBPUSD-VIP, USDJPY-VIP, XAUUSD-VIP | MT5 `data_admission.csv` column `commission` |
| VT Markets spread, slippage, swap in EdgeLab | MISSING, not measured. Status BLOCKED_BROKER_AUTHORITY; spread observations N=0 for all four symbols; account class UNKNOWN | EdgeLab `artifacts/friction_authority_r1/final_report.md` sha256 `0d354119aea3850eaddedda90c481b31ae0df07bdcf195a50069f6dd53f79b7a`; authority hash recorded `66d803c797fa3d801b9b5ad4a542587224ca16c2f9547233e4dd1d10ba5a9c8e` |
| Capture of VT Markets friction | BLOCKED: no terminal in that environment; nothing reported as measured | EdgeLab `artifacts/vt_markets_friction_evidence_r1/final_report.md` sha256 `bc03af3cffc423e3ee2ca0f14a697c9320fe1a4123bf93cd3e67b99c48108ac1` |
| Applicability of 2026 friction to 2000-2017 data | Stated as not evidence about those years; historical friction is UNAVAILABLE | friction_authority_r1 final report, "Historical applicability" |
| Costs used in EdgeLab STV2 | Assumed, frozen 2026-10-03 from public web sources: EURUSD spread 0.3 pip, GBPUSD 0.4 pip, USDJPY 0.4 pip (no VT figure published), XAUUSD $0.30/oz (from Dukascopy 2017 bid/ask, median $0.237); commission $7 per lot round turn; slippage 0.1 pip per side (gold $0.05/oz per side) | EdgeLab `src/ag_edgelab/campaigns/session_trade_v2/friction.py` sha256 `0c8a7f01baca4c7639a5ee2f7da4d3fef5f9c0a199cca49bd355f40fe650a358` |
| Costs used in MT5 LSMC-TD | Spread from VT real ticks (measured on the 2025 feed); commission 0 as an observed value with stress (rule "COST-A"); swap from a current terminal snapshot; slippage 0.3 pip (stress 1.0 pip) | MT5 `M-20261116-05/README.md`; `CURRENT-STATE.md` row "DEV costs" |

Consequence stated by the sources themselves: net figures that rest on assumed or open costs are provisional. The MT5 admission rows say "no final cost or net-R claim".

## 9. Context only: EdgeLab C3 (not a rule match for any cell)

TARGET_POLICY_C3_V1 is a structural target-policy test on a direction-hypothesis funnel (M15) on the same four symbols. It is not M1, M2 or LSMC and is listed only because it gives a per-symbol sign check and shows an OOS result.
`data/artifacts/target_policy_c3_v1_oos/final_report.md` sha256 `c0800aa3c0c87d249c721de5ce1be6074ef9f53f7b0524c4fe057abc338e69e9`; `oos_metrics.json` sha256 `012d6b67f2667bf0617af1e988065302fd0f8730038a712e75995390a1ee9572`.
Gross structural R only (no friction). DEV 2017: 3,092 traded, mean +0.0603 R, interval [0.0207, 0.1010] (pre-OOS gate bootstrap file sha256 `3df18ef95777f3b9777c394760343de745c275442929d15dcd1b355488c2bd15`).
The pre-OOS gate report (`artifacts/pre_oos_robustness_gate_v1/final_report.md`, sha256 `fd86c10ccc72b5b1f4754fef30bf3c2d7b667a084fc6f7865ea6415e6909d7ae`) refused it as INSUFFICIENT_EVIDENCE and records per-symbol DEV means EURUSD -0.0891, GBPUSD +0.0247, USDJPY +0.0209, XAUUSD +0.2655.
OOS (opened once, 2017-09-01 to 2017-12-01): 838 traded, mean -0.1057 R; per symbol EURUSD 239 trades -0.0755, GBPUSD 218 trades -0.2437, USDJPY 196 trades -0.0673, XAUUSD 185 trades -0.0226; verdict STRUCTURAL_GENERALIZATION_FAILS for all four. Next step recorded: STOP_CANDIDATE.

## 10. Not found, and ambiguities resolved

Not found in the two clones:

- Any measurement of the M1 contract itself on any FX or gold symbol.
- Any result of the M2 contract itself (the MT5 ASW in-sample preregistration exists; its Tester outputs do not).
- The Tester report files for LSMC v1.31 on EURUSD (only the log line and the engineering state exist).
- LSMC or LSMC-TD on XAUUSD (data is admitted, no unit or run).
- Per-symbol bootstrap intervals for Gen-2 V2 and for LSMC-TD; mean R before friction for LSMC-TD.
- A measured VT Markets spread, commission, slippage or swap for the 2000-2017 corpus (not obtainable) or in EdgeLab for 2026 (capture blocked).

Ambiguities and how they were handled:

1. The plan text says XAUUSD has no admitted data in the MT5 programme. `data_admission.csv` shows XAUUSD-VIP admitted on 2026-11-06 for counts and DEV research, but `gate_status.json` has no XAUUSD unit. Recorded both; XAUUSD LSMC is NOT RUN because no run exists.
2. LSMC and M1 may be one lineage. The protocol says that lineage is not confirmed, so they are not merged.
3. M2 versions: v1.2.0 has the single ASIAN_LONDON pair; v1.1.3 (used for the EA preregistration) had two session pairs. The M2 cells use v1.2.0; the LONDON_NEWYORK STV2 numbers are shown but labelled ANALOGUE.
4. STV2 OOS table prints ASIAN_LONDON cells although only LONDON_NEWYORK cells were frozen for OOS. They are reported as printed, with the status the report gives, and the promotion gate figure (120 trades) is reported separately.
5. "EXACT" for LSMC x EURUSD rests on a single log line; it is a count, not an expectancy.
