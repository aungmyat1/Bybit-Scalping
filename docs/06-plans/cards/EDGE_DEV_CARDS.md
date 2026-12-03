# Edge development cards (revision 2; scoped work authorized by D31)

Plan: [EDGE_DEV_WORKFLOW.md](../EDGE_DEV_WORKFLOW.md); the authorization matrix is in §6.
Maker is DeepSeek and Checker is Codex ([ROLES.md](../../01-charter/ROLES.md)).
Batching follows [TOKEN_POLICY.md](../../05-operations/TOKEN_POLICY.md). Hard rules are in
[AGENTS.md](../../../AGENTS.md). A Checker PASS grants no permission. Each Maker report
ends "Maker work for the Checker, not a PASS."

D31 explicitly authorizes C-1 (Codex), DS-1 including fixes for the latest Checker
failures (DeepSeek), the OD-3 exposure audit and DS-2 tooling only. OD-5 waits
until a protected verification population exists. Use D31 for these activities;
do not request approval again. D30's approval provenance is now **VERIFIED** as
recorded in
[DECISIONS.md](../../01-charter/DECISIONS.md#d30-approval-provenance-clarification-2026-12-03);
D31 remains the separate authority for these steps, and OD-5 stays deferred.
Existing review and
fixture dependencies remain; no research campaign or new Tester run is granted.

## Amendments (recorded in D30; D30 provenance confirmed 2026-12-03)

**AM-1, [DEEPSEEK_REWORK2_T-E1-E4.md](./DEEPSEEK_REWORK2_T-E1-E4.md).**
- Replace FIX 2d with: "SEARCH_SIZE: (i) a subset run of the known 27-cell B1 grid is a
  view; the count used for deflation stays 27 and dispersion comes from the full search
  (T-E3 row, VALIDATION_EFFICIENCY.md). (ii) A declared separate campaign uses its own
  count from its own trial records. Tests cover both cases. Neither a cache hit, a
  filter nor a renamed dataset lowers the count."
- Add to FIX 1: "Rows without `sharpe_r` are reported as `trials_without_sharpe`. The
  sharpes()-length == count check applies only to fixtures where every trial has a
  Sharpe."
- The rest of the card is unchanged.

AM-1 restores the original T-E3 search-history requirement; it does not introduce
a new policy. C-1 may check that original requirement under D26/D27; D30's
provenance is now recorded as VERIFIED, so the earlier caveat no longer applies.

**AM-2, ID collision.** [VALIDATION_EFFICIENCY.md](../VALIDATION_EFFICIENCY.md) defines
**T-E5-fast-vs-detailed** (agreed comparison fields, tolerances and the action on
disagreement). That obligation is unchanged and still blocks the T-X1 MT5 pilot. The
"T-E5 Funnel metrics gap" card in [DEEPSEEK_T-X7b_X8_E5.md](./DEEPSEEK_T-X7b_X8_E5.md) is
renamed **T-E9-funnel-metrics**. Replace "T-E5" with "T-E9" in its title line, its
"CARD T-E5" heading and its "ACCEPT"/report lines. Nothing in VALIDATION_EFFICIENCY.md
changes.

**AM-3, T-E9 scope** (replaces items 1 and 5 of the old funnel card).
- Item 1: descriptive PASS/FAIL reference comparison only, under a declared observation
  policy written in `funnel_config_v1.json` before the report is read. Label it
  `DESCRIPTIVE_REFERENCE`. Do not call it a selection effect or delta. Missing outcomes
  print `unavailable`.
- Item 5: no ablation, no rule-removal replay and no parent delta in this card.
- D31 authorizes T-E9 as descriptive tooling in DS-2. DS-1 excludes it.

**AM-4, before writing any diagnostics code.** The Maker reads the current ag-edgelab
`optimization/funnel_optimizer.py` and `analytics/diagnostic.py` and lists which
behaviours are reused and which are deliberately not.

**AM-5, [B1_MT5_FUNNEL.md](../B1_MT5_FUNNEL.md).**
- F2 modelling becomes "every tick based on real ticks (D29)".
- The HELD note on F2 is replaced by that text. There is no OHLC smoke-test exception.
- F8 stays HELD (OD-2).

**AM-6, ROADMAP T-V4.** The verdict names are exactly `EDGE_VERIFIED`, `NO_EDGE` and
`INSUFFICIENT_EVIDENCE`, with the evidence rules in workflow §8. A development gate
failure is `DEV_REJECTED`, never `NO_EDGE`.

## C-1 Codex: narrow recheck of rework 2 (T-E1, T-E3). Authorised by D26/D27; next card

Latest execution (D31, 2026-12-03): **FAIL checks 5, 8 and 9**. See
[round 3 in CHECK_TE1_TE4.md](../../evidence/CHECK_TE1_TE4.md). Provenance/readers
and the actual 27-cell ledger view passed; cached walk-forward did not. Return
the failed items to the Maker under the existing rework scope, then perform a
narrow recheck. This batch is not accepted and dependent work is not released
by the 45 passing focused tests.

Acceptance (the original requirements are retained, AM-1 is added):
1. Probe: a legacy row, then a replay, then a changed data hash, then a changed cost
   version. With a proven provenance record the counts are 1,1,2,3; without one they
   are 1,2,3,4. On those Sharpe-complete fixtures, `sharpes()` length equals the count.
2. Real ledger: rows lacking a Sharpe are reported as `trials_without_sharpe`, not
   fabricated or silently dropped.
3. Every `trial_provenance.jsonl` record cites a repository source that proves its hash.
   Unproven legacy keys are listed.
4. All statistical readers (`trial_count`, `sharpes`, `expectancies`) use `identity_of()`.
5. A scratch replay of the real ledger leaves rows, distinct count, trend count, Sharpe
   count and Sharpe variance unchanged, or the report gives the exact increase and the
   reason.
6. **View case:** a subset of the 27 B1 cells (e.g. 5 cells, cache-served) produces a
   deflation count of 27 and the full-search dispersion.
7. **Separate-campaign case:** a declared fixture campaign with its own records uses its
   own count. Renaming the dataset file does not reset either count.
8. Cache: grid, walk-forward/PBO and the EdgeLab report each record a hit. Full BTC
   EMA(200) gives 1 miss then 1 hit. A hit appends no ledger row.
9. Per-trade digest equals HEAD (27 cells × BTC/ETH/SOL, folds, pooled). Warm-up and folds
   are unchanged. Existing ledger rows are byte-identical.
Output: a round 3 section appended to `CHECK_TE1_TE4.md`. If rework 2 implemented FIX 2d
as originally written, check 6 fails and AM-1 rework is needed.

## DS-1 DeepSeek: authorised engineering (D28/D29)

- **T-X7b:** fix the latest Codex findings in the existing EA/parity file scope;
  do not treat passing Python tests as clearance of source-review defects:
  - `OnTick` uses oldest-first rates and `signalIndex=count-2`; `Channel` still
    searches `shift+lookback`, so the authorized entry lookbacks always hit its
    bounds rejection. Use a consistent chronological indexing convention.
  - Local `CopyRates(..., 0, 2, rates)` without series indexing places the last
    closed bar at index 0, not 1. Deinit must not export/mark the forming bar.
  - Align the EMA seed history, exported history and first scanned index with
    Python, including terminal-preloaded warm-up bars.
  - Check successful trade retcodes and the resulting execution/position state
    on entries and closes. Logging a retcode only when a Boolean call fails is
    not an execution check.
  Add regression cases that detect these behaviors; do not merely assert that
  API names or guard strings appear in the source. No compile or Tester launch.
- **T-X8:** retain its original file scope and fix the independent probes:
  - An unrelated same-side stop was accepted, changing a 2R trade to 0.1R;
    extra stop rows were silently ignored. Require an explicit, checked trade
    identity mapping and account for every supplied record. Reject ambiguity.
  - A 2-unit long entered at 100, exited 1 unit at 110 and 1 unit at 90, with
    initial stop 90, is 0R gross; the importer returned -1R by using only the
    last exit. Account for volume-weighted fills or explicitly reject unsupported
    multi-fill/partial-exit reports rather than returning a wrong value.
  - Label price-only results GROSS_REFERENCE_R and state omitted costs. A net-R
    claim requires signed costs and an explicit initial-risk conversion.
  - Hash the stops file as well as the report and retain the mapping identity.
  - Describe symmetric slippage noise as two-sided sensitivity, not exclusively
    adverse-cost stress. Do not infer an edge or capital limit from shuffling.
- **Excluded from DS-1:** T-E9 and T-G3. D31 authorizes them as tooling in DS-2,
  not as a real campaign.

Accept: targeted tests; `python -m pytest tests -q` once with totals reported as they
are; `python scripts/check_docs.py`; only the listed files changed.

## C-2 Codex: one round on T-X7b, T-X8

Check the EA against the repository:
- native data and trade APIs;
- the same EMA seed history and scan origin as Python;
- STOP, TRAIL and END handling, including on the final bar;
- CSV encoding the parity script can read;
- price tolerance derived from the symbol's point size;
- a position-aware close with a retcode check;
- tests that exercise behaviour on realistic exports.

Reproduce the specific DS-1 regression cases above: chronological channel
indexing, deinit closed-bar identity, preloaded-history alignment, successful-call
execution rejection, unmatched/extra stops and partial exits. Confirm gross/net
labels and both input hashes. The previous 98-test focused PASS did not cover
these failures; it is not acceptance of this batch. Unsupported partial exits
may fail closed if that limitation is explicit and tested.

A PASS lets F0 proceed only with the owner's go-ahead (D28).

## DS-2 DeepSeek: tooling (authorized by D31)

After C-1/C-2, use synthetic fixtures only. No campaign, ablations, real-strategy
contract or T-G4/T-G5 demonstration is included. D31 supplies explicit current
tooling authority; no further OD-4 approval or D30 provenance is required for it.

**T-E9-funnel-metrics:** per AM-3 and AM-4.

### C-1, C-2, C-3 status as recorded (do not upgrade without a newer verdict)

| Round | Recorded verdict | Where | What would upgrade it |
|---|---|---|---|
| C-1 | **FAIL**, criterion 9 (grid trade parity / unchanged warm-up) | [CHECK_C-1.md](../../evidence/CHECK_C-1.md) | a later independent Checker recheck of the same criterion |
| C-2 | **BLOCKED**, DS-1 Maker handoff absent | [CHECK_C-2.md](../../evidence/CHECK_C-2.md) | a DS-1 handoff, then a C-2 round |
| C-3 | **BLOCKED**, DS-2 Maker handoff absent | [CHECK_C-3.md](../../evidence/CHECK_C-3.md) | a DS-2 handoff, then a C-3 round |

- The historical C-1 failure is preserved as recorded. It is not superseded by a
  later Maker change.
- Rework 3 changed `b1_walkforward.reference_scan_origin()` / `_simulate(...)`,
  `scripts/b1_grid.py:simulate_cell()` and added `tests/test_grid_parity.py`
  ([REWORK3_GRID_PARITY.md](../../evidence/REWORK3_GRID_PARITY.md)). That is **Maker
  evidence for the repair**, produced by the Maker. It is not an independent
  verdict, and it does not close C-1.
- No newer independent verdict for C-1 exists in this repository. C-1 therefore
  stays FAIL, C-2 and C-3 stay BLOCKED, and this card's checklist is not accepted.
- **Passing unit tests are not Checker acceptance.** C-1 and C-2 record a shared
  full-suite run of 1546 passing tests and explicitly state that it is not
  acceptance.

### D30 provenance wording (final recorded state)

[DECISIONS.md](../../01-charter/DECISIONS.md) records D30's approval provenance as
**VERIFIED**: the owner re-confirmed D30 with a second "accept" in the same Claude
Code session that drafted it, after OD-3 was replaced with the owner's own wording.
Earlier wording in this card said D30's quote "remains unverified"; that is
superseded by the recorded confirmation. It does not change OD-5: OD-5 stays
deferred.

**D32 additions (P-1 Part A and item 5).** Same rules: synthetic fixtures, no real data.
- **T-V1 embargo** (P-1 item 1): `edgelab/holdout.py`. Embargo = longest development
  holding time; a boundary-spanning trade marks the population EXPOSED.
- **T-L1 look-ahead check** (P-1 item 2): `edgelab/lookahead.py`,
  `tests/test_lookahead.py`. Static read only; a hit blocks freeze until cleared.
- **T-X9a cost closure** (P-1 item 3): an open or unpinned cost term returns `HOLD`.
- **T-G1 market-condition rules** (P-1 item 4): the contract refuses a candidate missing
  any of the four condition rules.
- **T-E9 selectivity against total return** (P-2 item 1, D33): trade count, total net R
  and largest fall in cumulative R per rule; `SELECTIVITY_COST` flag; reporting only.
- **T-E9 random-entry null** (P-1 item 5): descriptive output only, seeded, same exits,
  costs and trade count; never read by `gates.py`.

**T-G3 Funnel population reconciliation.** Files: `edgelab/funnel.py`,
`tests/test_funnel_reconcile.py`.
- Every phase satisfies `input == passed + failed + routed/terminated` (NO_SETUP counts
  as terminated with a reason).
- Each terminal record carries candidate id, bar time, rule version and outcome.
- Tests: a dropped record fails; a double-counted record fails.

**T-G1 Research contract.** Files: `docs/03-methodology/RESEARCH_CONTRACT.md`,
`edgelab/contract.py`, tests.
- Required fields: hypothesis; scope; Context, Location, Trigger, Risk, Execution and
  Outcome rules; information available at each decision; per-dataset exposure audit
  (workflow §4); development and verification populations; allowed experiment kinds;
  search budget; stop and selection rule; costs; uncertainty method; promotion policy id.
- Refuses: sizing, leverage or loss limits as experiment axes; a verification or holdout
  dataset listed as a development input; a missing exposure audit.

**T-G2 Candidate lineage.** Files: `edgelab/lineage.py`, append-only
`docs/evidence/candidates.jsonl`, tests.
- Fields: id (hash of rules, params and source), parent, mutation kind, contract id,
  ledger identity, label, lifecycle state (workflow §8).
- A rejected child is kept. Search totals are the contract total, never reset along
  child chains.

**T-G4 Comparison.** Files: `edgelab/compare.py`,
`edgelab/promotion_policy_v1.json` (header `PROPOSED - not approved`), tests.
- Same population as defined in workflow §5. The outputs listed there.
- Trades are matched by opportunity id and time, never by ordinal position.
- Outputs `RETAIN|REJECT|INSUFFICIENT_SAMPLE` only under an approved policy. Otherwise
  it outputs `POLICY_NOT_APPROVED`.
- Tests: a different universe is refused; ordinal pairing is absent; a single improved
  metric does not retain; a budget overrun is refused.

**T-G5 FrozenStrategyManifest.** Files: `edgelab/manifest.py`, tests.
- Binds rules, params, source/build sha, data sha, costs, lineage head, search count,
  evaluation policy and evidence hashes.
- Any change changes the hash.

**T-X9 verification controls** (split):
- **a. Pre-run authorisation.** Refuses unless the manifest is frozen, the dates are
  inside a protected population registered in T-V1, the exposure state is UNSEEN and
  the data and cost identities match.
- **b. Evidence capture.** Writes immutable copies and hashes of the Tester report,
  deals, logs and run identity. Marks the population EXPOSED at first access, before
  any result is read.
- **c. Post-run validation.**
  - Real-tick modelling.
  - Tick coverage per day and session against the expected trading calendar. One
    History Quality percentage is not enough.
  - The settings match the manifest.
  - Exact trade/deal reconciliation.
  - Internal consistency.
  - Failure gives `RUN_INVALID`, and the population stays EXPOSED.
- **d. Verdict eligibility.** All mandatory evidence and the independent checks (T-V2,
  T-V4) are complete. Otherwise `INSUFFICIENT_EVIDENCE`.

Tests: an OHLC report is refused; dates outside the window are refused; an invalid run
leaves the population EXPOSED; a manifest mismatch is refused.

## C-3 Codex: one round on DS-2

Recompute from fixtures. Confirm that no real contract, ledger row or gate changed.
Also check the D32 additions: each listed test exists and fails on its planted fault, and
`gates.py` does not import the random-entry output.

## P-1 external validation practices (OD-6 = b, D32: Part A and item 5 as diagnostic accepted; items 6-7 held)

Source: a review of Objective A in the owner's `mt5-1144985` repository (master plan
v4.3) and public validation tooling (purgedcv, overfit-gauntlet, TradeLab, MQL5
validation articles), 2026-12-03. The repository already has Deflated Sharpe,
PBO/CSCV, bootstrap bounds, a hold-out module, the trial ledger and pre-registration.
These items fill gaps only. External libraries are reference designs, not dependencies.

**Part A: fits inside authorised work (D31 tooling, OD-3 audit). Proposed as amendments.**

1. **Purge and embargo gap (T-V1 / exposure audit).** A protected verification
   population starts no earlier than the end of development data plus an embargo of at
   least the longest trade holding time in development. Trades that are open across the
   boundary count as development exposure. Tests: a trade spanning the boundary marks
   the population EXPOSED; a population without the gap is refused.
2. **Static look-ahead check (before freeze).** Inspects strategy code for uses of
   unfinished bars or future rows (for example negative shifts, `iloc[i+1]`, or
   indicators read on the signal bar's close before it closes). The check reads code;
   it does not run it. A hit blocks freezing until a human clears it. Tests: planted
   look-ahead in a fixture is found; the current B1 rule is clean or each hit is listed.
3. **Cost closure before verification (T-X9a).** Pre-run authorisation also refuses
   unless every cost term in the manifest (fee schedule version, funding treatment,
   slippage assumption) is closed and hash-pinned. An open term gives `HOLD`, not a
   run, so the protected data is not spent on an incomplete cost model.
4. **Market-condition rules on the strategy card.** Each candidate states one frozen rule
   for: exchange maintenance, funding-time spikes, gaps or outages, and spread or price
   spikes. Rules are fixed before development results are read and are not changed
   after verification.

**Part B: changes a gate or a review. Owner decision required; not covered by D31.**

5. **Random-entry null.** Real entries against random entries with the same exits, costs
   and trade count. First as a descriptive diagnostic in T-E9 only. Using it as a gate
   needs a new owner decision; frozen gate thresholds are not edited.
6. **Execution quality in the forward Demo test.** Monthly: slippage against the closed
   cost model, rejections per 100 orders, and journal/exchange reconciliation breaks.
   A break or two reviews outside the cost assumption pauses the test.
7. **Trade-order Monte Carlo and block bootstrap.** Verify the untracked
   `scripts/mt5_monte_carlo.py` (Checker) before relying on it. Reporting only.

**Reminders (no change):** MT5's built-in forward window is not a hold-out (D29
engineering-only stands). Walk-forward runs across many templates are counted in the
ledger like any other variant.

**OD-6 options:** (a) accept Part A as amendments to DS-2/T-X9 and hold Part B;
(b) accept Part A and item 5 as diagnostic only; (c) hold everything. Recommendation: (b).

## P-2 items from the external ag-edgelab review (OD-7 = a, D33: items 1-2 accepted; item 3 held until C-1 passes)

Source: an external review of the owner's `ag-edgelab` repository (commit `9affbd9`),
pasted 2026-12-03. Its counts and expectancy figures are illustrative, not measured.
Already covered here and not repeated: the six-phase funnel (EDGELAB_PORT), separate
development and verification, the verdict vocabulary (workflow §8), rejected-candidate
outcomes only under a declared counterfactual (EDGELAB_PORT), and ablation held (D30).

**Suitable (proposed):**
1. **Selectivity against total return (T-E9, descriptive).** Each rule's report shows,
   next to per-trade net expectancy, the trade count, total net R and the largest
   peak-to-trough fall in cumulative R. A rule that raises expectancy per trade but lowers
   total net R is flagged `SELECTIVITY_COST`. Reporting only; no gate.
2. **Deterministic numbers, AI wording only (workflow principle).** AI may explain funnel
   reports and propose hypotheses. Every statistic, gate result and verdict comes from
   deterministic code with a recorded identity. An AI-proposed variant is a ledger trial
   like any other.
3. **Watch-only funnel view in the B1 scan (later, read-only).** The scan record shows
   each phase as PASS, FAIL, WAIT or NOT REACHED, with the edge status line
   ("NOT VERIFIED") and "WATCH ONLY". No ticket, alert change or order path change.
   Needs its own card after C-1 passes; it touches the P5 alert surface.

**Not suitable now:**
- **An SMC liquidity-sweep strategy as the first candidate.** The sweep family is retired
  here (CLOSED_SCALPING.md: cost binds) and reopens only if a V0 cost check at the rule's
  natural stop width gives 0.15R or less. A new candidate also needs OD-3 and an OD-5
  contract first.
- **FX instruments and MT5 Objective A/B work.** Outside this project; MT5 stays
  engineering-only (D29).
- **SaaS idea and alternative engines** (Backtesting.py, vectorbt, LEAN). Not in scope;
  an independent engine for parity is already planned as T-V2.

**OD-7 options:** (a) accept items 1 and 2 now, hold item 3 until C-1 passes;
(b) accept all three; (c) hold all. Recommendation: (a).

Prompts: [Codex](./CODEX_EDGE_DEV_PROMPT.md), [DeepSeek](./DEEPSEEK_EDGE_DEV_PROMPT.md).
Rework 3 prompt: [DEEPSEEK_REWORK3_T-E1-E3.md](./DEEPSEEK_REWORK3_T-E1-E3.md).

## FD-1 (FD-1a authorized, D34)

Funnel development, windows to pairs to rules: [FUNNEL_DEV_CARD.md](FUNNEL_DEV_CARD.md). FD-1a (tooling, synthetic only) authorized by D34; FD-1b and FD-1c not authorized.
