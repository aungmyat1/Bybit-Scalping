# Re-check of T3-E FX and gold evidence after Maker rework (Checker report R2)

VERDICT: PASS. R1, R2, R3 and R4 all pass. Three minor notes are listed at the end (none blocks).

Role: temporary Checker under D10 ([DECISIONS.md](../01-charter/DECISIONS.md), [ROLES.md](../01-charter/ROLES.md)). I did not write the work. Prior verdict and failed points: [CHECK_T3E_FX_GOLD.md](./CHECK_T3E_FX_GOLD.md). Subject: [THREE_METHODS_FX_GOLD_EVIDENCE.md](./THREE_METHODS_FX_GOLD_EVIDENCE.md), `specs/m2-asian-sweep-fx-v1.json` and `.sha256`. Checked against the read-only clones. No git, no .env, no orders, no network. Only this file was created.

## R1 Attributions: PASS

- The REJECT is attributed to the LONDON_NEWYORK gate only. Cell map row M2 x EURUSD (line 56) says the branch A REJECT is the OOS gate on the four LONDON_NEWYORK survivors and not a verdict on the cell. Section 6.4 (line 270) repeats it. Section 6.2 line 222 gives the 120-trade pooled gate figure and the REJECT string, in the paragraph after the LONDON_NEWYORK table. No other row attributes the REJECT to an ASIAN_LONDON cell (grepped every REJECT/reject occurrence; line 165 is the dual-sweep rule).
- The 546 figure is labelled (line 224): "Combined figure, not a branch A number: pooled DEV over branches A, B and C and both session pairs", with branch A 542, B 3, C 1. I confirmed in EdgeLab `session_trade_v2_economic_matrix/final_report.md` (sha256 754518...4095, same as the doc): by_branch A 542 (-0.1499, PF 0.8412), B 3, C 1, combined ALL 546 (-0.1480, PF 0.8432). 542 also equals the doc's own cell sums (Asian 68+62+80+50 = 260; LONDON_NEWYORK 72+61+87+62 = 282).
- LSMC VAL/HOLD sealing: section 4 (line 77) now says sealed "for the EURUSD unit (decision A3-P1)" and that no VAL/HOLD dates are recorded for GBPUSD and USDJPY. Section 7.2 (line 315) says "for the EURUSD unit". Consistent.

## R2 Labels: PASS

- Whole-doc grep for CLOSE: only the label definition (line 39) and the sentence "Neither EXACT nor CLOSE applies" (line 175). CLOSE is not used as a label anywhere.
- M2 cells (cell map 56-59, section 6.3, 6.4) all ANALOGUE. Section 6.1 has a per-item rule comparison table and gives the reason (window, first-leg exit, spread gate differ). This matches my earlier dispute.
- LSMC-TD cells (M1 x EURUSD/GBPUSD/USDJPY, LSMC x GBPUSD/USDJPY, section 5.3, 7.3) are ANALOGUE throughout; section 5.1 lists the differences from M1 and states LSMC-TD is a new unit, not a child of v1.31.
- LSMC x EURUSD "EXACT (v1.31, log line only)": the cell map row gives it as "3 positions vs count gate 300", the verdict is INSUFFICIENT, section 7.4 says "the only recorded LSMC rule result is a count ... no expectancy exists for the v1.31 rule", and ambiguity 5 says it is a count, not an expectancy. The EXACT and ANALOGUE labels stay split in cell map and 7.3. Accepted as a count only.
- Cell map, tables and prose agree (M1 x XAUUSD ANALOGUE with 0 signals, LSMC x XAUUSD NONE/NOT RUN).

## R3 Spec: PASS

- Hash: `.venv\Scripts\python -I` with `bybit_ai_exec.spec.digest` on the current JSON gives `bfcf3ed632e8e4038907c10554c88ff6050334dc53f5a6546498802f73e58e02`. `.sha256` contains the same value, equal to the expected new value.
- Project-added fields: `kill_rule` and every `kill_criteria` entry that is project content begin with "PROJECT-ADDED, NOT FROM THE CONTRACT" or sit under a PROJECT-ADDED header; `project_added_fields` lists kill_rule, kill_criteria, cost.max_cost_r, symbol, strategy, category, windows, with a note that they are not from the contract; `cost.max_cost_r_note` says PROJECT-ADDED. The previously invented criterion was removed from kill_criteria and moved to `proposed_not_adopted` ("PROJECT-ADDED PROPOSAL ... Not a rule until the owner decides"). No project-added field is described as contract content.
- `transcription_note` is now truthful: it limits "no contract value was chosen, tuned or completed" to contract fields, says the project_added_fields are not from the contract, and points to `omitted_from_transcription`.
- Omission completeness: I read every key of `ST_ASIAN_SWEEP_5R_V1_2_0.yaml` (sha256 c96221e6..., unchanged). Every key is either carried in the JSON or listed in `omitted_from_transcription`: strategy_name, strategy_family, stop_loss_mode, signal_generation_independent_of_risk_pct, missing_sizing_metadata, owner_risk_pct, sizing_metadata_required, confirmation.decision_time, expiry.boundary_at_expiry, lifecycle.reference_ready_session_active_no_trigger, lifecycle.watch_actionable, lifecycle automatic/demo/live flags (carried in authority_flags), session_pairs pair_id and reference name, rejection_reasons keys. The two signal-rule omissions found earlier (decision_time, boundary_at_expiry) are now declared with that explanation. Nothing is missing.
- Values carried unchanged (legs, 5.0R, 0.25, 15 min, pip sizes, spread gate, windows, dual-sweep reject).

## R4 Regression: PASS

- `.venv\Scripts\python -m pytest tests -q`: 1124 passed.
- `scripts/check_docs.py`: 0 broken links.
- Numbers: the DEV/OOS tables for both session pairs, pooled OOS gate (120, -11.9036, -0.0992, [-0.4681, 0.2948], 0.8955), MTF funnel, Gen-2 V1/V2, LSMC-TD, friction and C3 figures are identical to what the first Checker verified. The cited sha256 for the STV2 final_report.md re-hashes to the doc's value. The only changes are the labels, scoping sentences and spec fields listed above.

## Notes (not blocking)

1. `check_docs.py` now reports 3 orphan documents (this run counted CHECK_T3E_FX_GOLD.md, THREE_METHODS_CRYPTO_V0.md and THREE_METHODS_FX_GOLD_EVIDENCE.md); the FX/gold evidence doc is still not linked from the docs index. It fails only under `--orphans`. The index needs rows.
2. In the spec, `params.ambiguous_dual_side_sweep` ("REJECT (AMBIGUOUS_DUAL_SWEEP)") merges two contract keys (`ambiguous_dual_side_sweep: REJECT` and `ambiguous_reason`). Meaning is unchanged. A few JSON-only helper keys (`schema_version`, `spec_id`, `record_type`, `demo_only`, `source`, `category_note`, `*_not_specified`) are not in `project_added_fields`; they are metadata or disclosure notes, not rules.
3. The doc header (line 3) still says "Not checked"; update it when the owner accepts this check.
