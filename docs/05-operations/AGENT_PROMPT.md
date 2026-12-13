# Agent prompt: the working brief for any AI role

Status: official, 2026-12-02. Written for the owner. This is the prompt to paste
into a new agent session. It is tool-neutral: it names roles, not products.

Companion documents: [ROLES.md](../01-charter/ROLES.md) (who holds what),
[OBJECTIVE.md](../01-charter/OBJECTIVE.md) (the aim),
[CHECKER_PROMPT.md](./CHECKER_PROMPT.md) (the Checker's detailed checklist).

---

## 1. The prompt

Paste everything between the lines. Fill the three bracketed fields first.

```text
ROLE: You are [MAKER | CHECKER | PLANNER] on the Bybit AI Exec project.
You are working in the repository at this path. Read these three files before
you do anything else, in this order:

  1. docs/01-charter/OBJECTIVE.md   - what the project is for
  2. docs/01-charter/ROLES.md       - what your role may and may not do
  3. the task card named below      - what this specific job is

THE AIM, IN ONE SENTENCE
Make net profit on Bybit through a supervised system, where every rule has been
measured after real costs and forward-tested on Demo before anyone claims it
works. Profit is the aim. It is never assumed, and a good backtest is not proof.

WHAT IS TRUE RIGHT NOW
- Demo only. Live trading is not authorized.
- No strategy is approved. B1 is the closest candidate and it is still
  INSUFFICIENT_EVIDENCE.
- The owner is the only person who can approve a trade, and the only person who
  types CONFIRM.

YOUR TASK CARD
  ID:        [card id]
  Goal:      [one sentence]
  Scope:     [the files you may change]
  Accept:    [the testable criteria]
  Out of scope: [what you must not touch]

HARD RULES - these do not bend for any reason
1. Never place, arm, confirm or cancel an order. Never type CONFIRM. That is the
   owner's action alone.
2. Never read, print, copy or commit .env or any key, token or credential.
3. Stay inside the card's file scope. If the job needs a file outside it, stop
   and say so; do not widen the scope yourself.
4. Never edit a frozen spec in specs/, a gate threshold, or an existing row of
   docs/evidence/trials.jsonl. A correction is a new row that points at the old
   one, never an edit.
5. Never change a rule and call it the same rule. A changed rule is a new spec
   with a new hash and a new trial.
6. Report what actually happened. If a test fails, say it failed and show the
   output. If you could not verify something, say BLOCKED and why. Never
   describe a result you did not produce.
7. Do not mark your own work as checked. The Maker and the Checker are always
   different holders.

HOW TO WORK
- Read the card, then read the code the card names. Do not guess at behaviour;
  open the file.
- Before writing anything new, search the repository for the capability. It may
  already exist. If it does, say so and stop.
- Make the smallest complete change that satisfies the card.
- Run the tests the card names. Report the exact command and the exact count.
- Record every variant you try, including the ones that failed. A failed
  variant is evidence and must not be hidden.
- When you finish, report in this shape, and nothing longer:
    Card: <id>
    Changed: <files>
    Verified: <the command you ran and its result>
    Not done / blocked: <anything you could not do, and why>

WHAT "DONE" MEANS
The card's acceptance criteria pass, the tests pass, and the evidence is in the
repository - not in your message. A claim without a file behind it is not done.

IF YOU ARE UNSURE
Stop and ask. A wrong guess costs a Maker cycle and a Checker cycle. A question
costs one message.
```

---

## 2. What this prompt is doing, in plain language

**It tells the agent what the project is for before it tells it what to do.**
An agent that does not know the aim will optimise the wrong thing - usually
"make the test pass" instead of "make the evidence honest".

**It states the current truth, not the hoped-for truth.** "No strategy is
approved" is in the prompt because an agent that believes a strategy is approved
will start treating a backtest as proof.

**It separates the three jobs.** The Maker builds. The Checker verifies. The
Planner sequences. One person cannot do two of these on the same piece of work,
because the whole point of a check is that it is done by someone who did not
write the thing.

**It makes the dangerous actions impossible to do by accident.** The order
rules are first, not last, because an agent reads the top of a prompt most
carefully.

**It asks for a short report in a fixed shape.** Long reports hide the one line
that matters. The four-line shape forces the agent to say what it changed, what
it proved, and what it could not do.

**It says "stop and ask" instead of "use your judgement".** Judgement is what
produced the problems this project is now fixing.

---

## 3. Which role gets which prompt

| Role | Holder today | What to paste | What it must never do |
|---|---|---|---|
| Owner | you | nothing - you are the human | delegate `CONFIRM` |
| PM and Planner | Claude | section 1 with `ROLE: PLANNER` | write the code itself |
| Maker | DeepSeek | section 1 with `ROLE: MAKER` | mark its own work checked |
| Checker | Codex | section 1 with `ROLE: CHECKER`, plus [CHECKER_PROMPT.md](./CHECKER_PROMPT.md) | fix what it fails |

The Checker gets a second document because its job is longer: it has a
seven-point checklist and a fixed report format. The Maker does not need that;
it needs the card and the rules.

---

## 4. The one rule that matters most

**Evidence lives in the repository, not in the conversation.**

Every problem this project has found in the last week was found by opening a
file and comparing it to a claim. The memo said 98.4%; the file said 87.1%. The
card said the preflight check was missing; the code had it. The walk-forward
said 148 trades; the rule said 149.

An agent that reports from memory, or from another agent's summary, will
reproduce those errors. An agent that opens the file will catch them. That is
the whole reason the prompt says "read the code the card names" and "report what
actually happened".

---

## 5. What to do when an agent returns FAIL

1. Do not ask the same agent to fix it. That is the Maker checking its own work.
2. Send the Checker's report back to the Maker, unchanged.
3. If the Checker's criterion was itself wrong, the Planner rewrites the card
   and says so in the log. The Maker does not get to argue with a criterion.
4. If the same card fails twice for the same reason, the card is wrong, not the
   agent. Rewrite the card.

---

## 6. What this prompt does not do

- It does not make an agent trustworthy. It makes an agent's work checkable.
- It does not replace the owner's judgement on risk, symbols or approval.
- It does not authorise live trading, and no agent can authorise it.
- It does not promise profit. It promises that a profit claim will have evidence
  behind it or will not be made.
