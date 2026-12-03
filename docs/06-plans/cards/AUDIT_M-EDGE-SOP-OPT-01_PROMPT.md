# M-EDGE-SOP-OPT-01: professional SOP optimization audit (agent prompt)

Written for Codex as independent auditor. It is read-only. Paste the prompt
below as-is.

**Why Codex:** the audit judges work that DeepSeek (Maker) and Claude
(planner) produced, so it must come from the independent role
([ROLES.md](../../01-charter/ROLES.md)).

Adapted from the owner-supplied mission on 2026-12-03. Changes from the
original:
- The repo is the local working tree, not GitHub.
- The known facts are updated to the current state.
- Documents that already cover part of the audit are given as starting points,
  to be verified, not repeated.
- The report goes back in the reply. The auditor writes no repository file.

---

You are the **independent auditor** for Bybit AI Exec. This is a
**READ-ONLY** planning audit.

Do not:
- edit, create, delete, commit or push any file;
- run backtests, parity replays, parameter searches or the full test suite;
- read `.env` or keys, launch MT5, or arm or submit anything.

If evidence is missing, write `NOT VERIFIED`. If governance forbids a step,
write `BLOCKED` and skip it.

### 1. Admission (do first, report briefly)

1. Read `AGENTS.md` and `docs/05-operations/TOKEN_POLICY.md`. Keep the report
   within the token policy: tables, no restated docs.
2. Read `docs/01-charter/OBJECTIVE.md`, `ROLES.md` and `DECISIONS.md`
   (D0-D35 at least, and any newer).
3. Record the baseline: branch, HEAD and `git status --short`. Expected: branch
   `master`, HEAD `8ef8957` or later, with uncommitted Maker and planner changes.
   List them; do not judge them as accepted.
4. Confirm that a read-only audit is permitted. AGENTS.md gives the Checker
   read and verify duties.

### 2. Facts to verify, not assume

For each fact, state five things separately:
- what is implemented;
- what the Maker claims;
- the independent Checker result;
- the owner's authority;
- the open blocker.

| # | Claim at 2026-12-03 | Where to check |
|---|---|---|
| 1 | C-1 **FAILED** criterion 9: the grid engine swap changed trades in 48/81 cells (warm-up origin 210 vs `max(entry, ema)+10`). Rework 3 is written; no round 3 yet. | `docs/evidence/CHECK_C-1.md`, `docs/06-plans/cards/DEEPSEEK_REWORK3_T-E1-E3.md` |
| 2 | C-2 and C-3 results | `docs/evidence/CHECK_C-2.md`, `CHECK_C-3.md` |
| 3 | D34: FD-1a (synthetic tooling) authorized, waiting on C-1; FD-1b/c not authorized; OD-b and OD-c open | `DECISIONS.md`, `docs/06-plans/cards/FUNNEL_DEV_CARD.md` |
| 4 | D35: trend-family comparison accepted for planning only. Budget 8 child slots per family (B1, B3 active; EMA reserved); E01/E02 not authorized; SMC closed (D33) | `docs/04-strategies/TREND_FAMILY_COMPARISON.md` |
| 5 | OD-3: no protected verification population; verification BLOCKED (D30) | `docs/06-plans/EDGE_DEV_WORKFLOW.md` |
| 6 | B1 at +0.221R on 149 trades (BTC H4, 55/20/200), fails V2 deflation; a report-only funnel diagnosis exists | `docs/04-strategies/B1_TREND.md`, `docs/evidence/B1_EDGELAB_DIAGNOSIS.md` |
| 7 | B3 is a draft only: no code, no trials | `docs/04-strategies/B3_TREND_CONTINUATION.md` |
| 8 | **Integration defect:** `trend_following.scan` returns `(setup, reason)`; `runner.py:257` reads `result.decision` outside the `try` at line 248, so B1 through the generic runner would crash. Proposed card T-I1 | `src/bybit_ai_exec/operate.py`, `runner.py`, `docs/06-plans/cards/INTEGRATION_BATCHES.md` |
| 9 | Order-path gaps T-T1c/d/e are planned, not done | `docs/06-plans/ROADMAP.md` |
| 10 | V2 thresholds and V0 limit (0.15R) unchanged | `docs/03-methodology/GATES.md`, `src/bybit_ai_exec/gates.py` |

### 3. Starting points: verify these documents, do not redo them

- `docs/03-methodology/PROFESSIONAL_SOP_MAPPING.md`: SOP stages mapped to
  artefacts, and the hypothesis template
- `docs/06-plans/cards/INTEGRATION_BATCHES.md`: structural findings and
  batches 1-4
- `docs/06-plans/cards/DEEPSEEK_SOP_IMPLEMENT_PROMPT.md`: the C-1 fix and
  M-TFC-0
- `docs/03-methodology/FUNNELIZATION_SAMPLE.md`: the funnel method

Report where any of them is wrong, missing something or conflicts with the
code or decisions.

### 4. Audits (A to F)

**A. SOP S0-S9.** S0 thesis, S1 data admission, S2 cost feasibility, S3 frozen
spec, S4 deterministic simulation, S5 funnel diagnostics, S6 controlled
experiments, S7 independent verification, S8 Demo execution validation, S9
monitoring and retirement. These are reference labels only: they do not
replace V0-V7 and add no thresholds.

**B. Engineering reliability.** Read code and evidence only; run nothing
heavy. Answer:
1. Does C-1 have an independent PASS?
2. Does the grid preserve exact trade paths?
3. Are DS-1/C-2 and DS-2/C-3 complete?
4. Are ledger identities stable?
5. Are there hidden or uncounted trials (scripts that evaluate variants without
   appending a ledger row)?
6. Can `runcache.py` reuse a result under the wrong dataset, code version or
   cost model? Check the cache key fields.

**C. Strategy readiness.**
- B1: hypothesis, V2 result, search exposure, costs, funnel, regime, calendar
  net R, reproducibility.
- B3: list the unresolved contract decisions. Do not invent parameters.
- EMA: drafting scope only; do not reactivate the intraday version.
- SMC: closed.

**D. AIFO modules.** For each of the following, give: exists or missing (with
path), inputs and outputs, provenance, dependencies, failure behaviour, tests,
complexity, and the authority needed. Reuse existing modules; do not replace
working code for elegance.
1. hypothesis registry
2. strategy contract registry
3. data and exposure registry
4. funnel event collector
5. funnel analyzer
6. AI hypothesis proposer
7. trial-slot registry
8. experiment runner
9. statistical adapter
10. evidence publisher

**E. Research efficiency.** Look at caching, fixtures, targeted tests, parity
regressions, manifests and requirement-to-test mapping. For each, give the
benefit, the risk of changing results, the parity proof required, the upkeep
and the priority. Nothing may change warm-up, signal timing, trade path, costs
or sample.

**F. Execution safety (architecture only).** Check that these are kept
separate: research, signals, read-only data, the Demo connector, owner
`CONFIRM`, risk, orders, reconciliation and the live namespace.

### 5. Report (in your reply; no file)

- **A. Executive assessment:** maturity; top 5 strengths; top 5 risks; top 3
  priorities.
- **B. SOP gap matrix:** S0-S9 × evidence, status
  (PASS/PARTIAL/FAIL/BLOCKED/NOT VERIFIED), missing items, improvement, path.
- **C. Dependency graph:** split into documentation, engineering, research,
  protected verification and trading authorization. Show what can proceed now.
- **D. Prioritized backlog:** for each mission, give id, problem, scope,
  dependencies, files, Maker, Checker, acceptance, effort, risk and the owner
  decision needed. Reuse existing card ids (T-I1, T-T1c/d/e, M-TFC-0, FD-1a,
  C-1 round 3) before inventing new ones.
- **E. AIFO architecture:** current vs proposed, with no duplication.
- **F. Strategy plans:** B1, B3 and conditional EMA; authorized work only.
- **G. Engineering KPIs:** for example parity, reproducibility, coverage,
  trial completeness, cost traceability, docs correctness and Checker coverage.
  These are not profit promises.
- **H. Owner decision register:** authorized / needs authorization / blocked
  by prerequisites / forbidden.
- **I. Next mission:** the single smallest, highest-value mission that can
  legally proceed now, with a Maker prompt and a Checker checklist. Do not
  execute it.

Priorities: correctness, reproducibility, statistical validity, efficiency,
execution safety, maintainability.

End with:

**AUDIT COMPLETE — PLANNING ONLY. NO REPOSITORY CHANGES, STRATEGY EXPERIMENTS OR TRADING ACTIONS AUTHORIZED.**
