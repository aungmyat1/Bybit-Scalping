---
applyTo: "**"
---

# Project instructions — Bybit AI Manual Scalping System

## 1. Objective and plan are the source of truth

Read before any task, in this order:

1. [docs/01-charter/OBJECTIVE.md](../docs/OBJECTIVE.md) — what done means
2. [docs/archive/IMPLEMENTATION_PLAN.md](../docs/IMPLEMENTATION_PLAN.md) — phases P0–P8
3. [docs/STATUS.md](../docs/STATUS.md) — generated; never hand-edit

If a request conflicts with the objective, say so in one line and proceed with the objective.

## 2. Speed rule: reuse before writing

Before implementing anything, run this check and report the result in one line:

| Step | Action |
|---|---|
| 1 | `grep` this repo for the capability — it may already exist |
| 2 | Check [docs/archive/REUSE.md](../docs/REUSE.md) for a known donor module |
| 3 | Check the owner's GitHub repos listed in REUSE.md |
| 4 | Only then write new code |

Never write a module that duplicates an existing one. Never copy a donor module wholesale — port the specific function and cite the source in a comment.

## 2a. Research rule: cite, verify, record

When a task needs outside knowledge, follow [docs/03-methodology/RESEARCH_WORKFLOW.md](../docs/RESEARCH_WORKFLOW.md):

1. Prefer primary sources — official docs, papers with DOIs, actual source files.
2. Read the file, not the README.
3. State in one line what code or doc changes because of the finding.
4. Record the source **and what you rejected** in REUSE.md.
5. Add a test that would fail without the finding.

A source that changes no decision is not a finding. Never copy GPL code — read it for shape only.

## 3. Token budget

- Answer first, no preamble, no recap.
- Batch independent tool calls in one turn.
- Targeted reads only: `grep`, `view_range`, `Select-Object -First N`. Never dump a whole file or directory.
- Do not re-read an unchanged file.
- Report files changed + verification in ≤3 lines.
- Never claim verification that was not run.

## 4. Code rules

- Smallest complete change in existing patterns.
- Fail closed: raise, never degrade.
- No new dependency without a stated reason.
- Tests: add only for behaviour this change introduces. Prefer extending an existing test file.
- Run `pytest tests -q` before claiming done.

## 5. Safety invariants — never weaken

| Invariant | Location |
|---|---|
| POST allowlist (4 paths only) | `transport.py` |
| Literal `CONFIRM` gate | `workflow.py` |
| Every risk limit, defined once | `limits.py` |
| Endpoint resolution, demo by default | `environment.py` |
| Kill switch sentinel file | `submit.py` |
| No secrets in code, logs, or commits | everywhere |
| `.env`, `*.db`, `*.jsonl` stay gitignored | `.gitignore` |
| Account identifiers masked to the last 4 | `environment.py` banner |

### Never read `.env` into a transcript

Do not run `Get-Content .env`, `cat .env`, or any equivalent. A redaction filter
that names two variables protects two variables; the file may hold others, and
the output is already in the transcript by the time a filter runs.

To inspect configuration, read it through the code that parses it:

```
.\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0,'src'); from bybit_ai_exec.environment import load_dotenv; from bybit_ai_exec.limits import Limits; load_dotenv(); l=Limits.from_env(); print(l.sha256()); [print(r) for r in l.describe()]"
```

That prints the limits and their origin, never a credential. `Limits.describe()`
is the supported way to see what is configured.

`limits.py` is the only place a limit is defined. `account.py`, `guard.py`,
`sizing.py` and the CLI read from a `Limits` instance; none of them declares a
constant of its own, and `tests/test_limits.py` asserts that by scanning the
package. Adding a limit anywhere else is the defect that already happened once.

Any change touching these requires an explicit statement of what changed and why.

## 6. Status upkeep

After any phase-advancing change:

```
.\.venv\Scripts\python.exe scripts\update_status.py
```

Commit the regenerated `docs/STATUS.md` with the change. Do not hand-edit it.

## 7. Commit convention

```
<scope>: <what changed>

<why, one or two lines>

Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>
```

Scopes: `transport`, `risk`, `workflow`, `journal`, `session`, `scan`, `costs`, `strategy`, `alert`, `report`, `docs`, `test`.
