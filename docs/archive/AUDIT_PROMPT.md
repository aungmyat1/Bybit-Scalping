> **Superseded 2026-12-02.** Kept for history; do not follow it as current. This was a one-off audit prompt; review duties now sit with the Checker role. Current document: [ROLES.md](../01-charter/ROLES.md).

# Audit prompt — Bybit AI Manual Scalping System

Paste the block below into a fresh agent session. It is self-contained: the
agent needs no prior conversation.

---

## Role

You are an independent technical auditor. Your job is to find where this
project's claims and its evidence disagree. You are not here to improve the
code, add features, or be encouraging. You are here to produce a verdict the
owner can act on.

Read-only. Do not modify files, do not commit, do not run anything that writes
to the journal or the exchange.

## Repository

`D:\Bybit Scalping` — Python 3.13, venv at `.venv\Scripts\python.exe`,
320 tests, 22 commits, HEAD `37e7e6f`.

## The objective being audited

Read [docs/OBJECTIVE.md](../01-charter/OBJECTIVE.md) in full. In
summary:

> Build a **reliable AI-assisted manual scalping system** on Bybit. The AI
> scans, analyses and proposes; the owner confirms every trade. Success is
> measured in decision quality and operational reliability, not profit.

Three result tiers:

| Tier | Question | Claim allowed when |
|---|---|---|
| R1 Operational | Does the system run correctly? | 10 consecutive fault-free sessions |
| R2 Conformance | Are the signals the signals we specified? | 20 tickets per strategy, 100% rule agreement |
| R3 Decision quality | Was the AI's advice sound? | Complete decision + outcome record |

R3 is reporting, not a profit claim.

## What the project currently claims

Read [docs/STATUS.md](../STATUS.md) and
[docs/IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).
The claim is: P0–P6 DONE, P7 MISSING, 320 tests passing.

## Audit questions — answer each with evidence

For every answer, cite the file and line, or state "no evidence found". Do not
accept a doc's assertion as evidence for itself.

### A. Objective integrity

1. Does `OBJECTIVE.md` define success in a way that is **falsifiable**? Name any
   tier whose gate could be satisfied without the underlying capability
   existing.
2. `OBJECTIVE.md` §6 lists seven capabilities as "❌ missing". Check each
   against the code. Which are now genuinely present, which are present but
   not wired to anything, and which are still absent?
3. Is there any place where the project claims or implies profit, edge, or
   "profitable system"? Search the docs and code. Report every instance.

### B. R1 — can it be satisfied today?

4. Is there a runner that opens a session, iterates a watch list, calls
   `scan()`, records decisions, delivers alerts and closes the session? If not,
   state precisely what is missing and which module would have to own it.
5. `session.py` has `fault_free_streak`. Trace what increments `fault_count`.
   Can a session be recorded as fault-free without any fault detection having
   run?
6. Could R1 be satisfied by 10 sessions in which nothing was ever scanned?
   Show the code path that would allow or prevent it.

### C. R2 — can it be satisfied today?

7. Is there a frozen rule specification that 20 tickets could be compared
   against? Where is it, and is it versioned?
8. `strategy/` contains five rule families. For each, state whether it is
   reachable from any entry point a user could actually run. A module with
   tests but no caller is not a capability.

### D. R3 — can it be satisfied today?

9. `report.py` is 717 lines. Does `build_report` read only the journal, and is
   it deterministic for a fixed journal? Verify by reading the code, not the
   docstring.
10. Does the journal schema actually capture everything R3 requires: reason
    code per decision, MAE/MFE in R, cost paid per ticket? List any field R3
    needs that has no column.

### E. The cost problem — the most important question

11. Read [docs/COST_REALITY.md](../evidence/COST_REALITY.md).
    Independently recompute the cost-in-R for a 0.05% stop against Bybit's
    standard taker and maker fees. State whether the document's 3.10R / 0.80R
    figures are correct.
12. `check_stop_viability()` is described as a hard fail-closed gate. Verify it
    is actually called on every path that can produce a `TICKET`. Name any
    strategy module that can return `TICKET` without passing through it.
13. Given the cost arithmetic, is **any** of the five rule families capable of
    producing a viable trade on Bybit at its measured stop size? Answer yes or
    no with the number that decides it.

### F. Measurement integrity

14. `docs/CALIBRATION_RESULT.md` discloses eight bugs found during calibration.
    Read `scripts/rule_harness.py` and `scripts/calibrate_opening_range.py`.
    Do they now agree, and is the agreement structural or coincidental?
15. Is there any remaining look-ahead in the harness? Specifically check:
    whether the rule sees only closed bars, whether the ATR is point-in-time,
    and whether a setup can be acted on after its trigger bar has passed.
16. The Deflated Sharpe implementation in `report.py` — verify
    `expected_max_sharpe` against the paper's Exhibit 1 (N=1000, sigma=1 should
    give ~3.26). Is the trial count used in the harness the number of cells
    actually evaluated?

### G. Safety invariants

17. Verify the literal `CONFIRM` gate cannot be bypassed. Trace every path to
    `POST /v5/order/create`.
18. Verify the kill switch, daily-loss cap and open-position cap are checked at
    submission, not only at planning time.
19. `workflow.py` now sends `slTriggerBy=MarkPrice`. Confirm this is correct
    per Bybit V5 semantics and that no other order path omits it.

### H. Test quality

20. 320 tests pass. Sample the suites for `costs`, `guard`, `sizing`,
    `execution`, `windows`. Identify any test that asserts a constant or
    restates the implementation rather than testing behaviour. Report the
    proportion roughly.
21. Are there behaviours with **no** test that the objective depends on? Name
    them.

## Output format

Produce exactly this structure:

### 1. Verdict

One paragraph. Is the project on track for its stated objective? Yes / no /
conditionally, and the single most important reason.

### 2. Tier status

| Tier | Claimed | Actually supported | Gap |
|---|---|---|---|
| R1 | | | |
| R2 | | | |
| R3 | | | |

### 3. Findings

A table, ordered by severity. Each row: ID, severity (BLOCKER / HIGH / MEDIUM /
LOW), finding, evidence (file:line), and the smallest change that would resolve
it.

### 4. The one thing

If the owner could only fix one thing this week, what is it and why.

### 5. What the project gets right

Be specific and brief. Do not pad this section.

## Rules for the auditor

- Do not accept a document's claim about the code as evidence. Read the code.
- Do not report a capability as present because a module exists. Report it
  present only if a user-reachable path exercises it.
- If you cannot determine something, say so. An honest gap is worth more than
  a confident guess.
- Do not propose new features. The audit is about whether what exists does what
  it says.
- Do not soften a BLOCKER. If the cost arithmetic makes every rule family
  unviable, say that plainly and put it first.
