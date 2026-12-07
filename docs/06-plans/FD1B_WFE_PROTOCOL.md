# FD-1b development-only WFE protocol - proposed

Prepared 2026-12-07 for owner review. NOT approved for implementation/evaluation by the preparation instruction. No WFE run was performed. Scope: BTCUSDT H4 B1, frozen 27 cells; existing D39 descriptive definitions only. No gates, labels, rankings, selection or T-X9 are created. This supplements [Card C](cards/D41_CARDS.md) only after explicit owner approval.

## Preconditions and population

Use one authentic independently admitted 01A dataset entirely before 2026-12-07 00:00 UTC; inspect coverage and refuse sealed inputs before OHLC access. Pin full identity, bytes, code including uncommitted source, config v2, cost-model parameters and this approved protocol's hash before evaluation. No legacy-provenance substitution; see [data recovery findings](../evidence/FD1B_DATA_RECOVERY.md).

All development bars have been exposed to research; the chronological test slices below are development temporal diagnostics, not protected/unseen OOS or a V4/verification PASS. The strategy is fixed separately for each of the existing 27 parameter tuples. Do not call the best-cell selector or choose a winner from WFE.

## Exact fold construction

Let S be the admitted first H4 bar open, and E the last admitted H4 bar close (last open plus four hours), capped at the seal cutoff. Use UTC elapsed days, not calendar months. Initial train length 365 days, test length 180 days, step 180 days, expanding train, matching existing anchored-split duration defaults.

For k=0,1,... define B_k = S + (365 + 180*k) days. Train [S,B_k), test [B_k,B_k+180 days). Emit only complete folds with B_k+180 days <= E; no shortened tail, shifted start, best horizon or fallback. Persist all fold bounds before simulation. No completed fold => WFE unavailable with reason, not zero or PASS.

For every fold evaluate all 27 fixed cells, even when empty. IS and chronological test are separate simulations, flat at each scoring start. Use only preceding bars as warmup; no warmup trade enters a scoring population. Respect the canonical grid engine's origin and no-final-bar-entry behavior. Indicators use information available by the entry decision. Evaluate only entry bars whose decision close lies inside the scoring interval; never allow an entry decided at the interval end. Exit observations must belong to bars closing no later than the scoring end.

A position still open at the scoring boundary is unresolved/censored: do not force close or use later bars to finish it. Report its stable setup ID and exclusion separately. Reset flat for the next scored simulation and report that convention. Never split a cross-boundary trade into fictional completed trades. Synthetic boundary/stop tests must verify actual engine behavior before real runs. This protocol changes the diagnostic population, not the original full-development trade list.

There is no additional proposed development embargo in this fixed-cell, closed-trade protocol. All IS scoring is finalized using only information available before the test decision period. D40's verification-side 337-H4-bar minimum remains unchanged and is not invoked as verification authority here. If implementation requires fitted/tuned state or an embargo, return a revised protocol for review before evaluating; do not choose one after seeing results.

## Calculation and presentation

For each (cell, fold), apply existing `descriptive.walk_forward_efficiency(IS_net_R, TEST_net_R)`: mean test net R / mean IS net R. Use actual completed per-trade Decimal R under identical costs-v1 parameters (current round trip 0.0008 maker/maker; assumptions, not measured qualification). State funding omitted.

Either population empty, unavailable, or IS mean <= 0 => null with reason. A zero test mean against positive IS is exactly zero, not null. Negative test means remain negative. Record IS/test counts, means, population IDs, unresolved positions and both bounds beside each ratio. Apply no new WFE pass/fail threshold. Existing sample floor 30 is reported as a sufficiency annotation where applicable; it does not suppress accounting or alter fixed Stage-1 outcomes.

The primary WFE output is a per-cell/per-fold table, not one invented pooled scalar. IS windows overlap: do not pool repeated IS trades as independent observations. An optional median of defined fold ratios per fixed cell may be shown as a secondary descriptive summary, with defined/undefined-fold counts; never use it to rank/select. Existing full-development/window Stage-1 counts and PF/MC remain attached to their original populations. Stage-window WFE stays null unless a separately approved fold/membership calculation supplies its own disjoint temporal inputs. Owner review must confirm this C-3 presentation before claiming completion.

## Accounting and reproducibility

Count every distinct evaluated IS/test cell through the existing Card B hook, including empty cells. Identity must pin cell, full data identity, effective scored interval, train/test role, warmup/execution/censoring conventions, code/config/cost and protocol identity as required to distinguish the evaluated population. Reconcile with copied ledger AND copied provenance; never invent aliases to historical selectors or count a cached replay twice. Diagnostic WFE ratios over already-accounted trades are summaries, not extra searched variants.

New rows go to an external exact-schema proposal ledger, with exact hashes/counts and copied-ledger N impacts. No additional real-ledger append is authorized. Enumerate observed and excluded populations, all input/output hashes, seeds where relevant, failures and command outputs. Changes to dates, treatment, parameters or selection are a revised research protocol, not an implementation convenience.

## Verification before any real WFE run

Synthetic tests must pin complete fold boundaries, causal warmup, flat starts, no cross-boundary exits/entries, unresolved reporting, positive/zero/negative/undefined ratio arithmetic, unchanged Stage-1 labels/ranks, complete accounting, rerun identity and sealed refusal. Then an independent Checker reviews the implementation/protocol mapping. The owner must approve this proposed protocol before implementation or real fold evaluation; authenticity admission remains a separate prerequisite.

## Regression permission already granted

The owner permits unchanged legacy regression/parity tests on their existing stored fixtures solely for software validation, including B1 B-3 and fast-backtest reference tests. This is not research authorization, data admission or permission to read sealed bars. No candidate selection, new data or persistent research outputs; explicit temporary ledgers/cache/database/report paths. Existing fixtures must be unchanged, pre-seal and locally available. If any required test cannot meet those boundaries, report that node specifically rather than silently skip it or claim full-suite PASS. Tests must preserve raw printed failures and use the project's .venv.

No full suite was run during this metadata/document-only task. Its execution is now permitted within those bounds; the outstanding full-suite requirement remains until completed. A separate Codex session, authorized by the owner after Claude became unavailable, must remain independent of the FD-1b Maker.


## Owner approval - 2026-12-07, D45

The owner explicitly approved this protocol and bounded acquisition under D45. Earlier proposed-status text records its preparation state. This approval permits implementation, with the existing synthetic preflight/independent review and authentic admission prerequisites retained before real WFE. No WFE run is claimed here; no additional real-ledger append, forward testing or T-X9.
