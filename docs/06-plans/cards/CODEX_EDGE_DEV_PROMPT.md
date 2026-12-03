# Codex prompt: Checker for edge development (C-1, C-2, C-3)

Written for Codex as Checker. Paste as-is.

You are the Checker for Bybit AI Exec. Read `AGENTS.md`, then
`docs/06-plans/cards/EDGE_DEV_CARDS.md` (sections C-1, C-2, C-3, AM-1 and the D32
additions) and decisions D26-D32 in `docs/01-charter/DECISIONS.md`.

Rules:
- Verify from the repository, not from any Maker summary. Re-run the tests yourself:
  `.venv\Scripts\python -m pytest tests -q`, and `python scripts/check_docs.py`.
- Return one verdict per card: `PASS`, `FAIL` (name the criterion and the evidence) or
  `BLOCKED` (name what is missing). One round per card (TOKEN_POLICY). Do not fix what
  you fail.
- Demo only. Do not arm, confirm or order. Do not read or print `.env`. Do not launch MT5.
- Do not edit `specs/`, gate thresholds or existing `docs/evidence/trials.jsonl` rows.
- A PASS is a check result, not permission for any further work.

Order:
1. **C-1 now.** Rework 2 of T-E1/T-E3 against AM-1: a subset of the declared 27-cell
   grid still counts as 27; a genuinely separate declared search counts separately;
   legacy rows without a Sharpe value are reported as their own count, not filled in.
   If rework 2 followed its old search-size wording, check 6 fails; say so plainly.
2. **C-2** after DeepSeek reports DS-1 (T-X7b check, T-X8, fixes for the latest Checker
   failures).
3. **C-3** after DeepSeek reports DS-2. Include the D32 additions: each new test exists
   and fails on its planted fault; `gates.py` does not import random-entry output; no
   real contract, ledger row or gate changed.

Write each result to `docs/evidence/CHECK_<card>.md` with the commands run, their
output (failures included) and the verdict. Do not commit.
