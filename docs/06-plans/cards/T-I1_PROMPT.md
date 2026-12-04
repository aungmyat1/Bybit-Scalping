# T-I1-b1-adapter (card and prompts)

**Authority:** D38 (2026-12-04). **Batch:** 1, correctness (P0),
[INTEGRATION_BATCHES.md](INTEGRATION_BATCHES.md).
**Roles:** a local agent with shell access is Maker; Codex is Checker.

**Defect.** `strategy/trend_following.scan` returns `(setup, reason)`.
`operate.py` registers it directly as `"trend_following"`, and
`runner.py` reads `result.decision` after the `try` around the rule call,
so B1 through `Runner.run_cycle` raises `AttributeError` instead of
recording a decision.

---

## Prompt 1: Maker

```
You are the Maker for T-I1-b1-adapter in D:\Bybit Scalping (branch
t-i1-b1-adapter). Read AGENTS.md, decision D38 in
docs/01-charter/DECISIONS.md and docs/06-plans/cards/T-I1_PROMPT.md.

Rules:
- Demo only. Never arm, confirm, submit or place anything. Never read .env
  or keys. No network.
- Do not edit specs/, gates, docs/evidence/trials.jsonl, data/, or
  src/bybit_ai_exec/strategy/trend_following.py (B1 rules stay unchanged).
- Do not touch the order path (submit, journal, transport).
- Do not commit. Report test output exactly as printed. Do not call your
  work passed.

Build:
1. src/bybit_ai_exec/operate.py: an explicit adapter that wraps
   trend_following.scan and returns the runner's result type (decision,
   setup, reason code). (setup, reason) with a setup -> TICKET with that
   setup; (None, reason) -> NO_SETUP with the reason text kept. Register
   the adapter, not the raw scan.
2. src/bybit_ai_exec/runner.py: a rule that returns the wrong type must
   give BLOCKED with a SPEC_MISMATCH fault and never raise. Keep every
   other runner behaviour.
3. Tests (fixture bars only):
   - end-to-end: a B1 spec through Runner.run_cycle records NO_SETUP and,
     on a breakout fixture, TICKET;
   - contract: every registered strategy returns the runner result type;
   - wrong type: a rule returning a tuple or None gives BLOCKED +
     SPEC_MISMATCH, no exception;
   - parity: the adapter yields the same setups as backtest_trend's use of
     scan on the fixtures.

Run:
  .venv\Scripts\python.exe -m pytest tests -q
  .venv\Scripts\python.exe scripts\check_docs.py

Report, saved as a file outside the repo, path given: start and end
git rev-parse HEAD and git status --short; files changed and why; test
names mapped to the four test items; full output of both commands;
trials.jsonl SHA-256 at start and end. End with "READY FOR CHECK" and
"This is not a PASS."
```

---

## Prompt 2: Codex (Checker)

```
You are the Checker for T-I1-b1-adapter (D38). Verify from the
repository, not the Maker's report. Read the Maker report in full first:
<PATH>

Rules: no fixes, no commits. Scratch in a temp directory, deleted at the
end (if refused, say so and give the path). No network, MT5, arming or
submitting. Hash docs/evidence/trials.jsonl and record HEAD and
`git status --short` at the start and the end.

| # | Criterion |
|---|---|
| T-01 | Full suite and docs check pass; output as printed |
| T-02 | Only operate.py, runner.py, tests and generated docs changed; trend_following.py, specs, gates, data/, trials.jsonl and the order path are unchanged |
| T-03 | A B1 spec through the real Runner.run_cycle records NO_SETUP and TICKET on fixtures, with no exception |
| T-04 | Every registered strategy returns the runner result type (contract test exists and runs over the real registry) |
| T-05 | A wrong-type result gives BLOCKED with a SPEC_MISMATCH fault and never raises |
| T-06 | B1 setups via the adapter equal those from scan as used by backtest_trend on the fixtures; the reason text is kept |
| T-07 | The Maker did not self-PASS or commit |

Return PASS, FAIL (criterion and defect) or BLOCKED per criterion, with
commands and outputs. PASS accepts T-I1 only; it authorizes no session,
arming or order-path change.
```

Checker results go in [CHECK_T-I1.md](../../evidence/CHECK_T-I1.md).

---

## Prompt 3: Codex (Checker), round 2

```
You are the Checker for T-I1-b1-adapter, round 2 (D38). Verify from the
repository, not the Maker's report. Read the Maker report in full first:
C:\Users\aungp\AppData\Local\Temp\claude\s\888776688290\scratchpad\T-I1_MAKER_REPORT_R2.md
(expected SHA-256 8746b212c1c5da6c7c18fddd4f86620919a91e3c6b250972d907b1a28abec19b)

Rules and criteria: Prompt 2 in docs/06-plans/cards/T-I1_PROMPT.md.
Round 1 (docs/evidence/CHECK_T-I1.md) failed T-04 and T-05; the rest
passed. Re-judge all of T-01 to T-07, focusing on:
- T-04: every registered rule returns at least once on fixtures it can
  use (vwap_bounce included), and a rule that only raises fails the test.
- T-05: re-run your round-1 probe, SimpleNamespace(decision=NO_SETUP,
  reason_code=NO_SETUP); it must give BLOCKED + SPEC_MISMATCH with no
  exception. Try other near-miss objects of your own.
Note: docs/evidence/CHECK_T-I1.md and this card are planner edits. Do not
regenerate docs/STATUS.md into the working tree.

Return PASS, FAIL (criterion and defect) or BLOCKED per criterion, with
commands and outputs. PASS accepts T-I1 only.
```

---

## Prompt 4: Codex (Checker), round 3

```
You are the Checker for T-I1-b1-adapter, round 3 (D38). Verify from the
repository, not the Maker's report. Read the Maker report in full first:
C:\Users\aungp\AppData\Local\Temp\claude\s\888776688290\scratchpad\T-I1_MAKER_REPORT_R3.md
(expected SHA-256 06af827f0b89000eed14fd7b523cb680d4764bb25dd95b2c3b846ac2e9c5e63d)

Rules and criteria: Prompt 2 in this card. Round 2
(docs/evidence/CHECK_T-I1.md) failed T-05 only. Judge T-05 and confirm
that nothing else regressed since round 2:
- re-run both of your round-2 reproductions (setup=object() TICKET;
  raising detail property); each must give BLOCKED + SPEC_MISMATCH with no
  exception;
- try further malformed results of your own;
- confirm the new test cases exist in tests/test_t_i1_b1_adapter.py.
Do not write to the repository (return your report in the reply; the
planner records it). Do not regenerate docs/STATUS.md.

Return PASS, FAIL (criterion and defect) or BLOCKED per criterion, with
commands and outputs. PASS accepts T-I1 only.
```

---

## Prompt 5: Codex (Checker), round 4

```
You are the Checker for T-I1-b1-adapter, round 4 (D38). Verify from the
repository, not the Maker's report. Read the Maker report in full first:
C:\Users\aungp\AppData\Local\Temp\claude\s\888776688290\scratchpad\T-I1_MAKER_REPORT_R4.md
(expected SHA-256 f2cab288dc31a7431d2bd613ab7564a626466a09b04c32705260db6bcbb247c7)

Rules and criteria: Prompt 2 in this card. Round 3
(docs/evidence/CHECK_T-I1.md) failed T-05 only. Judge T-05 and confirm
that nothing else regressed:
- re-run all your round-2 and round-3 probes (setup=object(), raising
  detail, NaN stop, Infinity entry, entry changing after first read);
  none may raise out of run_cycle; malformed ones give BLOCKED +
  SPEC_MISMATCH;
- T-05's scope is the runner's handling of what a rule returns. Faults
  raised later by the exposure, size or alert callbacks are already
  contained by their own try/except; note them but do not fail T-05 on
  them unless an exception escapes run_cycle.
Do not write to the repository; return the report in your reply. Do not
regenerate docs/STATUS.md.

Return PASS, FAIL (criterion and defect) or BLOCKED per criterion, with
commands and outputs. PASS accepts T-I1 only.
```
