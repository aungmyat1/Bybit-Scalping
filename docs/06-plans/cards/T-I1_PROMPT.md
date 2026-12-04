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

Checker results go in `docs/evidence/CHECK_T-I1.md` (created by the
planner when the first verdict arrives).
