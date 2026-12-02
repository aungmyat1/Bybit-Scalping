# Agent prompt: next stage, cards that need no further owner decision

Status: official, 2026-12-02. Written by the Planner for the owner to paste into a
new agent session.

Companion documents: [AGENT_PROMPT.md](./AGENT_PROMPT.md) (the general brief),
[ROLES.md](../01-charter/ROLES.md) (who holds what),
[NEXT_STAGE_PLAN.md](../06-plans/NEXT_STAGE_PLAN.md) (the plan these cards come from),
[DECISIONS.md](../01-charter/DECISIONS.md) (D14-D20 are now decided).

---

## 1. What changed since the last prompt

The owner accepted six recommendations on 2026-12-02. They are recorded as D14-D20
and are no longer open questions:

| Decision | What it settles |
|---|---|
| D14 | The 24-month cap extension is automatic, once, on trade count + 95% scan completeness + a verified anchor |
| D15 | The forward thresholds: -0.25R / +0.10R at 20 trades; +0.10R and -0.15R at 40 |
| D16 | The forward clock starts only after approval **and** a passed readiness test |
| D17 | Ticket maximum age: 5 minutes, or the next H4 open, whichever is sooner |
| D18 | T-F1 and T-F4 must land before any change to the demo lock |
| D19 | Forward data comes from a scheduled CSV copy, not a job on the trading machine |
| D20 | The five card corrections are accepted |

**Do not re-open these.** If a card appears to conflict with one, the card is wrong.

---

## 2. The prompt

Paste everything between the lines. Fill the two bracketed fields.

```text
ROLE: You are [MAKER | CHECKER] on the Bybit AI Exec project.

Read these before you do anything else, in this order:
  1. docs/01-charter/OBJECTIVE.md      - what the project is for
  2. docs/01-charter/ROLES.md          - what your role may and may not do
  3. docs/01-charter/DECISIONS.md      - D14-D20 are decided; do not re-open them
  4. docs/06-plans/NEXT_STAGE_PLAN.md  - the plan and the card table
  5. the task card named below

THE AIM, IN ONE SENTENCE
Make net profit on Bybit through a supervised system, where every rule has been
measured after real costs and forward-tested on Demo before anyone claims it
works. Profit is the aim. It is never assumed, and a good backtest is not proof.

WHAT IS TRUE RIGHT NOW
- Demo only. Live trading is not authorized.
- No strategy is approved. B1 is INSUFFICIENT_EVIDENCE.
- The owner is the only person who can approve a trade or type CONFIRM.
- The forward clock has NOT started. It starts only when D16's readiness test
  passes, and that is not your call.

YOUR TASK CARD
  ID:        [card id]
  Goal:      [one sentence]
  Scope:     [the files you may change]
  Accept:    [the testable criteria]
  Out of scope: [what you must not touch]

HARD RULES - these do not bend
1. Never place, arm, confirm or cancel an order. Never type CONFIRM.
2. Never read, print, copy or commit .env or any key, token or credential.
3. Stay inside the card's file scope. If the job needs a file outside it, stop
   and say so.
4. Never edit a frozen spec in specs/, a gate threshold, or an existing row of
   docs/evidence/trials.jsonl. A correction is a new row pointing at the old one.
5. Never change a rule and call it the same rule. A changed rule is a new spec
   with a new hash and a new trial.
6. Report what actually happened. If a test fails, say so and show the output.
   If you could not verify something, say BLOCKED and why.
7. Do not mark your own work as checked. Maker and Checker are always different.

HOW TO WORK
- Read the card, then open the code the card names. Do not guess at behaviour.
- Before writing anything new, search the repository. It may already exist.
  Two cards in the last round asked for work that was already built; that cost
  a Maker cycle and a Checker cycle. Check first.
- Make the smallest complete change that satisfies the card.
- Run the tests the card names. Report the exact command and the exact count.
- Record every variant you try, including failures.
- Report in this shape and nothing longer:
    Card: <id>
    Changed: <files>
    Verified: <command and result>
    Not done / blocked: <anything you could not do, and why>

WHAT "DONE" MEANS
The acceptance criteria pass, the tests pass, and the evidence is in the
repository - not in your message.

IF YOU ARE UNSURE
Stop and ask. A question costs one message; a wrong guess costs two cycles.
```

---

## 3. The cards, in the order they should be issued

Only cards that need **no further owner decision** are listed. Each is ready to
paste into the prompt above.

### Round 1 — test-only, no production code

**T-P2-first-index-test** — *the highest-value card, because it closes a proven gap.*

```text
ID:     T-P2-first-index-test
Goal:   Prove the fast backtest first examines prices at exactly the rule's first
        index, and that a one-bar shift is caught.
Scope:  tests/test_backtest_trend_fast.py only. The file exists with 5 tests;
        this card EXTENDS it. scripts/backtest_trend.py is read-only.
Accept: (1) a test asserts the first scanned index equals
            max(entry_lookback, ema_period) + 10 for the defaults (210) and for
            two parameter overrides;
        (2) synthetic bars place a qualifying breakout at index 209, 210 and 211:
            the 209 breakout is NOT traded, 210 and 211 ARE;
        (3) the +11, +1 and -1 mutations of WARMUP_BARS each fail at least one
            test. Prove this by mutating a scratch copy and running the tests.
Out of scope: scripts/backtest_trend.py, any production module.
Why it matters: a +11 mutation currently passes all 5 tests (measured
        2026-12-02). The gap is real.
```

**T-F2-confirm-pass** — *test-only; may close as already-satisfied.*

```text
ID:     T-F2-confirm-pass
Goal:   Prove the confirm route refuses to submit without a current preflight pass.
Scope:  tests/ only.
Accept: a test drives _cmd_confirm end-to-end and asserts that
        (a) with no preflight pass on file, submission is refused with a named
            reason and no order is sent;
        (b) with a stale pass, submission is refused.
        If both pass immediately, the card closes as ALREADY-SATISFIED and says
        so in the report. Do not add production code to make a test pass.
Out of scope: src/bybit_ai_exec/cli.py. The check already exists at line 696.
Why it matters: the check is real but untested; an untested guard is a guard
        that can be removed by accident.
```

**T-T1a-duplicate** — *test-only.*

```text
ID:     T-T1a-duplicate
Goal:   Prove a duplicate orderLinkId is refused before the exchange call.
Scope:  tests/ only.
Accept: a fake transport records zero POSTs when the same orderLinkId is
        submitted twice; the second attempt is refused with a named reason.
Out of scope: production code, unless a test proves the refusal is missing.
```

### Round 2 — needs owner approval already given, but changes code

**T-F1-dryrun** — *D18 says this lands before any demo-lock change.*

```text
ID:     T-F1-dryrun
Goal:   Make an unparseable DRY_RUN value fail closed instead of silently
        disabling dry-run.
Scope:  src/bybit_ai_exec/limits.py, tests/test_limits.py, tests/test_cli.py.
Accept: DRY_RUN accepts a closed set of true values (1, true, yes) and false
        values (0, false, no); any other value (off, ofl, empty-but-set, a typo)
        raises with a named reason; unset keeps the current default (true).
        A test enumerates the accepted values and asserts every other value
        raises. Reverting the check fails that test.
Out of scope: the order path, the demo lock.
Measured today: off, ofl, 0, false, no all yield dry_run=False; only "" falls
        back to the default. That is the defect.
```

**T-F4-card-label** — *D18 pairs this with T-F1.*

```text
ID:     T-F4-card-label
Goal:   The confirmation card shows the resolved environment, never a hard-coded
        [MAINNET].
Scope:  src/bybit_ai_exec/workflow.py, src/bybit_ai_exec/ticket.py, tests/.
Accept: the card prints the environment resolved by environment.py (DEMO,
        DRY-RUN, or other); a mainnet resolution still prints a clear MAINNET
        warning; a test covers each environment.
Out of scope: orderpath.assert_demo_environment (D18: do not change it).
Measured today: workflow.py:31 hard-codes [MAINNET]; ticket.py:197 only
        replaces it in dry-run, so a real Demo order shows [MAINNET].
```

**T-T1b-expiry** — *D17 sets the number.*

```text
ID:     T-T1b-expiry
Goal:   Refuse a ticket older than its maximum age.
Scope:  src/bybit_ai_exec/ticket.py, src/bybit_ai_exec/workflow.py, tests/.
Accept: a ticket older than the maximum age is refused with a named reason;
        the age is a parameter with NO default (D17: 5 minutes, or the next H4
        open, whichever is sooner); a test covers both the boundary and the
        stale case.
Out of scope: the order path beyond the refusal.
```

### Round 3 — evidence quality, no owner decision

**T-F5a-cost-stress** — *the V2 stress is currently cosmetic.*

```text
ID:     T-F5a-cost-stress
Goal:   Apply the stated cost multiplier in V2 instead of only printing it.
Scope:  src/bybit_ai_exec/gates.py, scripts/backtest_trend.py, tests/test_gates.py.
Accept: V2 is fed mean R recomputed with costs multiplied by the stated factor;
        a unit test with a known trade list; the report states both 1.0x and
        1.5x results; any verdict that changes is listed, not hidden.
Out of scope: the threshold values themselves.
Measured today: cost_multiplier is validated (mult < 1 raises) then only
        interpolated into the detail string. mean_r is never recomputed.
```

**T-F6-data** — *data identities.*

```text
ID:     T-F6-data
Goal:   Every file in data/ has a manifest with a verified sha256.
Scope:  scripts/verify_data.py, docs/evidence/DATASET.md (regenerated), tests/.
Accept: every data file has a manifest; row counts, first and last bar and the
        gap list match; the SOL 2022 funding gap is reported, not filled.
Out of scope: the data files themselves.
```

---

## 4. What is blocked, and on what

| Card | Blocked on |
|---|---|
| T-F5b-ledger | Owner approval before any row is appended (decision sheet 4.5) |
| T-S1-refresh | D19: the owner must supply the scheduled CSV copy |
| T-S2-schedule, T-S3-alert-coverage | T-S1 |
| T-B1-S1, T-B1-S2 | T-P2, and T-B-fills for measured fees |
| T-B1-S3-forward | D16 readiness test, which needs T-S1 to T-S3 |
| T-B-fills | Owner `CONFIRM` on about 30 more Demo fills |

Do not start a blocked card. Say it is blocked and why.

---

## 5. How to run a round

1. Issue the cards in the order above, one Maker per card.
2. The Checker verifies each card independently, from the repository.
3. A `FAIL` goes back to the Maker with the Checker's report unchanged.
4. The Planner updates the roadmap status and reports to the owner.
5. Nothing merges until the owner reviews.

**Round 1 is the priority.** It is test-only, needs no owner decision, and
closes a gap that is proven to exist. Rounds 2 and 3 change code and should
follow only after Round 1 is checked.

---

## 6. What this prompt does not do

- It does not start the forward clock. That is D16, and it needs the readiness test.
- It does not authorise live trading, and no agent can.
- It does not re-open D14-D20.
- It does not promise profit. It promises that a profit claim will have evidence
  behind it or will not be made.
