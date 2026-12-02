# Agent brief (tool-neutral)

Project: Bybit AI Exec. Demo-only, owner-confirmed trading toolkit. Roles and who
holds them: [docs/01-charter/ROLES.md](docs/01-charter/ROLES.md). Aim and scope:
[docs/01-charter/OBJECTIVE.md](docs/01-charter/OBJECTIVE.md). Doc index:
[docs/README.md](docs/README.md).

## Always
- Follow the token usage policy: [docs/05-operations/TOKEN_POLICY.md](docs/05-operations/TOKEN_POLICY.md).
- Read the task card first. Stay inside its file scope.
- Demo only. Never arm a session, confirm a ticket or place an order. Never read, print or commit `.env` or key material.
- Risk sizing, leverage and loss limits are owner-managed; do not derive requirements from them.
- Do not edit frozen specs in `specs/`, gate thresholds, or existing rows of `docs/evidence/trials.jsonl`.
- Report test output as it is, including failures.

## Commands
- Tests: `python -m pytest tests -q` (use the project's `.venv`).
- Docs check: `python scripts/check_docs.py`.
- Preflight (read-only): `bybit-ai-exec preflight`.

## Maker
You are the main worker and researcher. Do the research, backtests, implementation and tests the card asks for, record every variant in the trial ledger, report negative results plainly, and report test output as it is. Do not mark your own work as checked.

## Checker
Verify from the repository, not the Maker's summary: re-run the tests, regenerate generated docs and diff them, compare with the acceptance criteria. Return `PASS`, `FAIL` (name the criterion) or `BLOCKED`. Do not fix what you fail.
