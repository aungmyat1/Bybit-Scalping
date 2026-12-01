# Check of T3-E FX and gold evidence (Checker report)

VERDICT: FAIL. Failed checks: C1 (minor, wording and attribution), C2 (closeness labels over-claim), C4 (spec contains an unsourced rule and an inaccurate transcription note). C3 PASS. C5 PASS with two notes. C6: 3 accepted, 3 accepted with conditions or disputed.

Role: temporary Checker under D10 ([DECISIONS.md](../01-charter/DECISIONS.md), [ROLES.md](../01-charter/ROLES.md)). I did not write the work. Verified against the source clones, not summaries. No file other than this one was edited. No git write, no .env, no orders, no network.

Subject: [THREE_METHODS_FX_GOLD_EVIDENCE.md](./THREE_METHODS_FX_GOLD_EVIDENCE.md), `specs/m2-asian-sweep-fx-v1.json` and `.sha256`.

## C1 Number trace: FAIL (minor; every number matches, two attributions are misleading)

Matched exactly (recomputed or read from the cited files):
- All cited sha256 values I recomputed match the doc: STV2 frozen yaml and the five economic-matrix artifacts, MTF final_report/dev_matrix/v2 report/v2 matrix/v3 report/V1 and V2 yaml, Gen-2 V2 four files, Gen-2 V1 two files, friction authority, VT capture, friction.py, C3 OOS report and metrics, pre-OOS gate report, bootstrap file, the three contracts, protocol v1.3, data_admission.csv, gate_status.json, collaboration log, screen-summary, LSMC-TD README, design file, three LSMC-TD `final.md`.
- STV2 branch A, ASIAN_LONDON, DEV and OOS tables (section 6.2): trades, gross, net, net PF, mean friction per trade and the bootstrap interval fields match `dev_result.json`, `oos_result.json` and `final_report.json` for all 8 cells. The same holds for the 8 LONDON_NEWYORK cells.
- OOS gate pooled row (120 trades = 34+25+28+33, net R -11.9036, net -0.0992, 90% interval [-0.4681, 0.2948], PF 0.8955, FAIL); BRANCH_A_VERDICT "REJECT (fails OOS)"; lifecycle FROZEN_FOR_OOS with OOS_PASS, WALK_FORWARD_PASS, EDGE_VERIFIED false; holdout 2017-12-01 to 2018-01-01 untouched; DEV window 2017-01-01 to 2017-09-01; OOS 2017-09-01 to 2017-12-01.
- MTF_CONTROL_SHIFT: all 8 cells 0 signals, 0 closed, INSUFFICIENT_SAMPLE; funnel 2,246 / 2,129 / 170 / 0; V2 18 shifts; V3 zero eligible; DEV 2017-03-01 to 2017-09-01, OOS NOT_RUN.
- Gen-2 V2: 26,814 opportunities, 1,934 trades, 63 symbol-years, 18 years, per-symbol means and counts (531/482/501/420; +0.088284/-0.045876/+0.006844/-0.08654), session and branch means, bootstrap [-0.061856, +0.054968] 95% 5,000 resamples seed 20251005, tail figures -0.011787 and -0.191458 (97 removed), failed axes list, OOS_OPENED and HOLDOUT_TOUCHED both NO. Gen-2 V1: 35 against 100, per-symbol 5/10/6/14 and -0.1149/-0.1982/-0.0070/-0.2318, pooled -0.1670.
- LSMC-TD: setups 152/152/164/468, CHOCH 54/58/53/165, closed 21/28/25/74, net expectancy, win rate, PF, avg win/loss all match the `final.md` files. n=21/28/25 matches the README line 17. Log lines: 3305 gives "3 positions ... vs count gate n >= 300"; 3388 gives N=1 6 events, N=6 25 events; 3525 gives about 3/month; 3526 gives LSMC-G1 A. "About 8 trades per month" is in the review row (line 3524). VAL and HOLD sealed dates come from decision A3-P1 and apply to the EURUSD unit only.
- Friction table and C3 context numbers (3,092 DEV trades = 716+854+715+807; OOS 838 trades, per-symbol means) match.

Defects found:
1. Section 3 (M2 rows) and 6.4 give "branch A verdict REJECT" as the verdict of each ASIAN_LONDON cell. That verdict is the OOS gate on the four frozen LONDON_NEWYORK survivors (120 trades). The four ASIAN_LONDON cells were DEV-rejected and were not in that gate. The doc says this in the prose of 6.2 but the cell map row for M2 x EURUSD attributes the REJECT to the Asian cell. Mis-attribution of a verdict across partitions and session pairs.
2. Section 6.2 last line: "Pooled DEV, all authoritative cells: 546 trades, -0.1480, [-0.3112, 0.0302], PF 0.8432" is the COMBINED figure over branches A, B and C and both session pairs (branch A alone is 542 trades, -0.1499, [-0.318, 0.0264], PF 0.8412). It sits in a branch A section without saying it includes branches B (3 trades) and C (1 trade).
3. Section 4 row for MT5 LSMC says "VAL and HOLD sealed, not loaded" for all three symbols. The recorded sealed partition (A3-P1) is for the EURUSD unit. For GBPUSD and USDJPY the TD-2 decision ran DEV descriptively; I found no VAL/HOLD dates recorded for them. Section 7.2 states it correctly ("for the EURUSD unit"); section 4 over-generalises.
4. Interval confidence level for per-cell STV2 intervals is flagged as not stated; I confirm the report only states "bootstrap 90% CI" for the pooled rows. The doc handles this honestly.

## C2 Closeness labels: FAIL

The doc defines ANALOGUE as "different rule family, timeframe stack or exit" and CLOSE as "same rule family, timeframe and instrument; named rule differences exist".

- M1 cells, ANALOGUE: justified. LSMC-TD (H4 zone, M5 CHOCH, fixed 2R) and MTF_CONTROL_SHIFT (D1/H4/H1/M15 stack, TP1 2R on 50%, limit entry from the M15 order block) differ in timeframe stack, trigger and exit from the M1 contract. EXACT or CLOSE would be wrong. PASS.
- M2 cells, CLOSE: not supported by the doc's own definition. STV2 branch A differs from M2 v1.2.0 in reference window (22:00-06:00 vs 00:00-06:00), trade window (06:00-09:00 vs 07:00-11:00), first leg (75% at 4R vs opposite reference boundary) and spread gate (none vs 2.0 pip and 0.15 R). The first-leg difference is a different exit, which the doc's definition puts under ANALOGUE. Four material differences in which trades are taken and how they exit also mean the measured population is not the contract's. I would label this ANALOGUE (nearest campaign, same family, instruments and R definition). Dispute.
- LSMC cells, CLOSE (EURUSD, GBPUSD, USDJPY via LSMC-TD): over-claimed. The design file states LSMC-TD is a "new unit, not a child of v1.31", the sweep is a shadow flag only, the exit is a fixed 2R. The doc lists no rule comparison of LSMC-TD against v1.31 (unlike M2), so "named rule differences exist (listed per cell)" is not met. ANALOGUE (family successor, descriptive) is the defensible label. Dispute.
- LSMC x EURUSD "EXACT (v1.31, log line only)": acceptable as a label for a count (3 positions vs 300), provided it is read as a count with no expectancy, which the doc states in ambiguity 5. The planner row calls it a close of S3_LSMC_EURUSD v1.31 on DEV; I could not see the Tester report. Accept with the condition that the EXACT label is not carried into a combined EXACT/CLOSE cell without the split shown. The cell map does show the split.
- LSMC x XAUUSD NONE and M1 x XAUUSD ANALOGUE (zero signals): justified.

## C3 No profit claims: PASS

- No sentence implies profit or edge. Sections 5.4, 6.5 and 7.4 each say nothing supports a profit statement and that the contract itself is NOT RUN. Header states demo only, no profit implied.
- Negative and insufficient results are reported as plainly as positive ones. Positive cells (USDJPY LSMC-TD +0.4166 R; STV2 LONDON_NEWYORK USDJPY OOS +0.4713 R) appear with the same table treatment, the DESCRIPTIVE ONLY or INSUFFICIENT_SAMPLE status next to them, and the owner decision against selecting the positive symbol is cited.
- Nothing is pooled-only: per-cell tables sit beside every pooled figure. The pooled gate figure is explicitly separated.
- Minor: section 6.5 discusses only the Asian cells; the LONDON_NEWYORK survivors (positive DEV, mixed OOS) are covered by tables and the pooled FAIL line but not by a sentence in 6.5. Not a profit claim.

## C4 Spec fidelity: FAIL

Hash: `.venv\Scripts\python -I` with `bybit_ai_exec.spec.digest` (canonical JSON, sorted keys, compact separators) gives `c5bce37c9cfcb589ca1727e78605015ebb0fd67bcaab1e6e73c8f59d9378ba9b`. The `.sha256` file contains the same value. PASS. `spec.validate()` raises `SpecError: unsupported category: mt5_cfd_fx`, as the file states.

Field-by-field against `ST_ASIAN_SWEEP_5R_V1_2_0.yaml` (sha256 c96221e6... confirmed):
- Match: strategy_id, version 1.2.0, status LOGIC_FREEZE, authority, session_anchor, timeframe M15, instruments, excluded AUDUSD, Asian reference 00:00 to 06:00 HALF_OPEN closed bars MAX_HIGH/MIN_LOW immutable, trade session London_Open 07:00 to 11:00 max 1 entry, invalidation at session end, regime, setup_type, first_qualifying_candle_only, dual sweep REJECT, long and short sweep/reclaim/entry/stop/wick-clear strings, stop 25% of range, confirmation closed, no_future_data, legs 75% to OPPOSITE_REFERENCE_BOUNDARY then breakeven and 25% to 5.0R exit remainder, target order, expiry 15 min and interval, rejection reasons (7), spread gate max_pips 2.0, max_R 0.15, both_must_pass, pip sizes (0.0001, 0.0001, 0.01, 0.1), commission UNKNOWN non-blocking advisory, authority flags all false, edge and economic NOT_VERIFIED. Numbers stored as strings, values unchanged.
- Omitted, not listed in `omitted_from_transcription`: `strategy_name`, `strategy_family`, `stop_loss_mode`, `signal_generation_independent_of_risk_pct`, `confirmation.decision_time`, `boundary_at_expiry: EXPIRED`, `missing_sizing_metadata: RISK_METADATA_MISSING`, lifecycle fields (`reference_ready_session_active_no_trigger`, `watch_actionable`). Only owner_risk_pct and sizing_metadata_required are declared omitted. The omission of `boundary_at_expiry` and `decision_time` loses signal-rule content. Minor to moderate.
- Added, not in the contract: `kill_rule` and `kill_criteria` (a project gate summary; V0 to V5 text agrees with GATES.md constants), `cost.max_cost_r` (copy of the gate's 0.15 under a name the contract does not use), `symbol: MULTI`, `strategy: asian_sweep_reclaim_5r`, `category`, `windows`, `min_stop_frac: null`, `entry_is_maker/exit_is_maker: null`. Nulls and `_not_specified` notes are disclosed.
- Invented rule: the last kill criterion ("Any cell whose measured contract-rule result on exploratory data is negative before friction is not carried forward as a candidate without a new owner decision") is in neither the contract nor THREE_METHODS_PLAN.md nor GATES.md. It is a new decision rule written into a file whose `transcription_note` says "no value was chosen, tuned or completed by this project". That note is inaccurate for the kill fields.
- Required fix list (not applied by me): remove or mark as project-authored the kill fields and `max_cost_r`; either delete the unsourced last criterion or cite an owner decision; list the omitted contract fields.

## C5 Hygiene: PASS (with notes)

- `scripts/check_docs.py`: 0 broken links. Exit 0. It reports 2 orphan documents (`THREE_METHODS_CRYPTO_V0.md` and `THREE_METHODS_FX_GOLD_EVIDENCE.md` are not linked from the docs index or the plan); it only fails on orphans with `--orphans`. This will fail a strict run; the index needs a row.
- `.venv\Scripts\python -m pytest tests -q`: 1124 passed.
- Clones: `git -C ag-edgelab status --short` is empty (unmodified). `git -C mt5-1144985 status --short` shows 2797 staged deletions plus 10 untracked entries, i.e. the clone's index is empty relative to HEAD with files present in the working tree. That looks like how the clone was made, not an edit, but git cannot prove it. Content check: every MT5 file the doc cites, when re-hashed, matches the sha256 in the doc, so cited content is consistent with what the doc says. I did not modify either clone.

## C6 Ambiguities

1. XAUUSD admitted in data_admission (2026-11-06, DATA_PASS, ADMIT, "G2 counts and DEV research", commission OPEN) but no gate unit (gate_status.json has S3_LSMC_EURUSD/GBPUSD/USDJPY/BTC/ETH and S1/S2 units, none for XAUUSD): ACCEPT. Treating LSMC x XAUUSD as NOT RUN is correct. I add that gate_status also lists S1_FX_* units BLOCKED_D0, which the doc does not mention.
2. M1 and LSMC kept separate: ACCEPT. The protocol (v1.3 repo-resources table) says lineage is NOT confirmed. Consistency requires the same caution on the label for LSMC-TD (see C2).
3. v1.2.0 vs v1.1.3 windows: ACCEPT. v1.1.3 has two pairs (ASIAN_LONDON and LONDON_NEWYORK, confirmed by `pair_id` lines 44 and 55); v1.2.0 has one. Using v1.2.0 is right; the LONDON_NEWYORK STV2 rows are labelled ANALOGUE.
4. STV2 OOS Asian cells printed but not gated: ACCEPT, because the doc reports them as printed with the report's own status and separates the 120-trade gate figure. Condition: remove the "branch A verdict REJECT" attribution from the Asian-cell rows (C1 defect 1).
5. "EXACT" for LSMC x EURUSD from one log line: ACCEPT as stated (a count). The log row is the only evidence; Tester reports are absent from the clone.
6. Spec category `mt5_cfd_fx` not loadable by the Bybit runner: ACCEPT. Confirmed `validate()` rejects it, which is the intended guard against accidental execution.
7. `min_stop_frac: null`: ACCEPT. The contract states the stop as 25% of the reference range, not as a fraction of price; leaving it null with a note is correct and keeps V0 an open input. The V0 cell needs a measured median stop, not a guess.

Summary of required changes: (a) relabel M2 and LSMC-TD cells to ANALOGUE or add a per-cell rule-difference list and justify CLOSE; (b) fix the REJECT attribution and the "pooled DEV" scoping; (c) fix section 4's VAL/HOLD wording; (d) correct the spec's transcription note, mark project-authored fields, delete or source the unsourced kill criterion, list omitted contract fields; (e) link the doc from the index.
