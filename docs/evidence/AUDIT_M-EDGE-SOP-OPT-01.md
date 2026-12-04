# Audit M-EDGE-SOP-OPT-01: summary record

- **Auditor:** Codex, independent, read-only. One run on 2026-12-03.
- **Baseline:** `master`, HEAD `54a1ac3`. `8ef8957` is an ancestor.
- **Prompt:** [AUDIT_M-EDGE-SOP-OPT-01_PROMPT.md](../06-plans/cards/AUDIT_M-EDGE-SOP-OPT-01_PROMPT.md).
- **Scope of the run:** no files written, no tests or strategy evaluations run.

This page is a planner summary of the auditor's report. It is not a Checker
verdict on any card, and it authorizes nothing.

## Verdict

The research and Demo plumbing is capable, but integration is incomplete and
the validation tooling has not been accepted. **No strategy is approved.**

The critical next step is the independent C-1 round 3 on the existing Rework 3
repair. It is not further strategy search.

## Key findings

| Area | Finding |
|---|---|
| C-1 | Latest independent verdict is still **FAIL** (criterion 9). The repair exists (`9276d2d`, [REWORK3_GRID_PARITY.md](REWORK3_GRID_PARITY.md)), but its parity is NOT VERIFIED. |
| C-2, C-3 | Both **BLOCKED**; no completed DS-1 or DS-2 handoff found. |
| Protected evidence | None is established, so verification is **BLOCKED** (OD-3). |
| Trial accounting | **Bypasses exist.** `_choose_cell()` evaluates 27 cells per train window without writing ledger rows. The walk-forward CLI has no accounting hook. Baseline and scalping scripts accept `--no-ledger`. This shows a bypass is possible, not that past results were hidden. |
| Cache | Keys include the data hash, window digest, source hashes, parameters, cost, origin and final-bar flag; no wrong-data or wrong-cost reuse was found. Limits: source hashes are memoized per process; volume and funding are not in the window hash; `campaign_search_size()` can return a constant 27. |
| V2 caller | `backtest_trend.py` does not apply the 1.5× cost stress. The gate validates the stress but does not apply it. |
| B1 evidence limits | Results use maker/maker 0.080% with no funding; the bull/bear flags are hard-coded; the quoted result is on 13,999 bars while the manifest now has 14,008; 2025 shows −2.02R. |
| Runner | The B1 tuple defect is confirmed in source (T-I1). |
| Order path | Gaps confirmed in source: the journal is checked too late, the duplicate lookup is not atomic, and crash recovery is not automatic (T-T1c/d/e). D24 still blocks strategy `confirm --submit`. |
| Naming | `exposure.py` is portfolio exposure, not research-data exposure. Do not reuse it for the OD-3 registry. |

## SOP stage status

| Stage | Status |
|---|---|
| S0 thesis | PARTIAL |
| S1 data admission | PARTIAL |
| S2 cost feasibility | PARTIAL |
| S3 frozen spec | PARTIAL |
| S4 deterministic simulation | **FAIL** (C-1) |
| S5 funnel diagnostics | PARTIAL |
| S6 controlled experiments | BLOCKED |
| S7 independent verification | BLOCKED |
| S8 Demo execution validation | PARTIAL |
| S9 monitoring and retirement | PARTIAL |

## Corrections applied (2026-12-03, by the planner)

| Document | Correction |
|---|---|
| [PROFESSIONAL_SOP_MAPPING.md](../03-methodology/PROFESSIONAL_SOP_MAPPING.md) | C-1 repair exists and awaits round 3. G7 includes Demo and research monitoring. M-TFC-0 only reviews. |
| [INTEGRATION_BATCHES.md](../06-plans/cards/INTEGRATION_BATCHES.md) | Latest failure named as actual-grid parity. "No" in ROADMAP is not authority. New cards T-I7 (accounting inventory), T-I8 (V2 caller stress, funding), T-I9 (dataset identity). |
| [DEEPSEEK_SOP_IMPLEMENT_PROMPT.md](../06-plans/cards/DEEPSEEK_SOP_IMPLEMENT_PROMPT.md) | Marked superseded. Part A authority corrected; Part B withdrawn. |
| [FUNNEL_DEV_CARD.md](../06-plans/cards/FUNNEL_DEV_CARD.md) | States that no usable protected population is established. |
| `EDGE_DEV_WORKFLOW.md` | **Not changed.** The D30 provenance and C-1 chronology are outdated there. It is a governed plan document, so the change needs a scoped instruction. |

## Next mission: C-1 round 3 (existing authority)

**Maker handoff (DeepSeek).** Hand off the existing Rework 3 repair under its
original C-1 scope:
- Identify the reviewed revision, the changed files, and the exact commands and
  their results, in `REWORK3_GRID_PARITY.md`.
- Report summary parity and per-trade parity separately.
- No new evaluation, no rule change, no commit, and no claim of acceptance.
- If the evidence is incomplete, say so instead of widening the scope.

**Checker checklist (Codex).**
1. Use `8ef8957` as the pinned grid reference.
2. Call the actual grid entry point for all 81 cells, with a cold and a warm
   cache.
3. Match trades by unique entry timestamp, and compare exit time, direction and
   exact Decimal R.
4. Verify the grid-specific origin and final-bar behaviour. Walk-forward
   defaults must be unchanged.
5. Check cache separation and the accounting regressions the repair affects.
6. Run the tests the C-1 card requires and report failures as they are.
7. Return PASS, FAIL or BLOCKED for this scope only. Do not accept C-2 or C-3,
   and do not authorize research.

**Update (2026-12-04, planner).** Round 3 is recorded in CHECK_C-1.md as PASS for criterion 9 only, but by a session that also wrote the Maker handoff. Independent confirmation prompt: [C-1_ROUND3_CONFIRM_PROMPT.md](../06-plans/cards/C-1_ROUND3_CONFIRM_PROMPT.md).
