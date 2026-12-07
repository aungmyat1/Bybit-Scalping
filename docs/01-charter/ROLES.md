# Roles and governance

Status: official, set 2026-12-02 by the owner. The assignments below can be
changed by the owner at any time (section 5).

## 1. Role registry

This table is the single place that names who holds each role. Everything else in
the docs refers to the role, not the tool.

| Role | Holder | Responsibility |
|---|---|---|
| **Owner** | the owner | Sets the aim, approves plans, types `CONFIRM`, reassigns any role |
| **PM and Planner** | Claude | Scope, plans, task cards, sequencing, status, final report |
| **Maker** | DeepSeek | Main worker and researcher: does the research, implementation, backtests, tests and generated evidence on a task card |
| **Checker and Validator** | Codex | Independently verifies the Maker's work against the card |

Last changed: 2026-12-02 (initial assignment; Maker confirmed as main worker and researcher).

Card-specific owner reassignment, 2026-12-07: for **FD-1b only**, Maker is
**Codex** (previously DeepSeek), and independent Checker is **Claude**
(previously Codex). The registry above and historical assignments remain
applicable to other cards. Codex must not check or approve its implementation.
See [D43](DECISIONS.md#d43---2026-12-07-fd-1b-role-reassignment).

## 2. What each role does and does not do

**Owner**
- Decides the aim, risk management (owner-managed), symbols, alert sink and any move beyond Demo.
- Is the only role that arms a session or types `CONFIRM`.

**PM and Planner**
- Writes the plan and breaks it into task cards with acceptance criteria.
- Keeps [ROADMAP.md](../06-plans/ROADMAP.md) and [DECISIONS.md](./DECISIONS.md) current.
- Reads the Checker's verdicts and reports to the Owner; does not overrule a failed check.
- Does not do the research or implementation itself; that is the Maker's work. The Planner may do a card only if the Owner reassigns the Maker role to it.

**Maker (main worker and researcher)**
- Carries most of the project's work: research (data, backtests, replication, literature and repo review), implementation, tests and generated evidence.
- Works exactly to the task card, in the card's file scope. Research questions, hypotheses and thresholds come from the card, fixed before the run.
- Records every variant it tries in the trial ledger and reports negative results as plainly as positive ones.
- Runs the tests named in the card and reports the output, including failures.
- Does not edit the card's acceptance criteria, the frozen specs, the gates, or the trial ledger rows.
- Does not mark its own work as checked.

**Checker and Validator**
- Verifies from the repository, not from the Maker's report: re-runs the tests, regenerates generated docs, diffs the result.
- Compares against the card's acceptance criteria and the pre-registered evidence rules.
- Returns one verdict: `PASS`, `FAIL` (with the failing criterion) or `BLOCKED` (cannot be verified).
- Does not fix what it fails; the card goes back to the Maker.

## 3. Hard rules for every AI role

- No AI role arms a session, confirms a ticket or places an order. The `CONFIRM` gate and the Demo-only lock stay as built.
- Demo only. Nothing here authorizes mainnet.
- Never read, print or commit `.env` or any key material.
- Risk sizing, leverage and loss limits are owner-managed; no card derives a requirement from them.
- The Maker and the Checker on a card must be different holders. A holder never checks its own work.
- Evidence comes from the code and the data, not from another role's summary.
- A frozen spec, a gate threshold or a pre-registered evidence rule changes only by Owner decision, recorded in [DECISIONS.md](./DECISIONS.md), and counts as a new trial where the ledger requires it.

## 4. Task card and status flow

Every unit of work is a task card kept in [ROADMAP.md](../06-plans/ROADMAP.md) (or linked from it).

| Field | Content |
|---|---|
| ID | short, unique (e.g. `T-A2-signal-log`) |
| Goal | one sentence, tied to the plan |
| File scope | the files the Maker may change |
| Acceptance criteria | testable statements; at least one command that must pass |
| Evidence rules | what counts as proof; thresholds fixed in advance |
| Out of scope | what the Maker must not touch |

Status flow: `PLANNED` -> `MADE` (Maker) -> `CHECKED: PASS | FAIL | BLOCKED` (Checker)
-> `ACCEPTED` (PM, with the Owner for anything that changes behaviour or evidence rules).
A `FAIL` returns the card to the Maker; the Planner may rewrite the card only if the
criterion itself was wrong, and says so in the log.

## 5. Changing a role

The Owner can reassign any role at any time, for example to swap the Maker or the
Checker or to take a role directly.

1. Edit the registry table in section 1 and the "Last changed" line.
2. Add one entry to [DECISIONS.md](./DECISIONS.md): date, role, old holder, new holder.
3. Cards in progress keep their Maker and Checker unless the Owner says otherwise.
4. The Maker and Checker must still differ on every card.

## 6. Where each tool finds its instructions

| Holder | Reads |
|---|---|
| Claude | `CLAUDE.md` if present, memory, this document |
| DeepSeek | the task card plus [AGENTS.md](../../AGENTS.md) |
| Codex | [AGENTS.md](../../AGENTS.md) plus the card's acceptance criteria |

[AGENTS.md](../../AGENTS.md) is a short, tool-neutral brief that points back to this document.
