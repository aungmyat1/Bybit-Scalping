# FD-1a Checker results

Card: [FUNNEL_DEV_CARD.md](../06-plans/cards/FUNNEL_DEV_CARD.md). Prompts:
[DEEPSEEK_FD1_PROMPT.md](../06-plans/cards/DEEPSEEK_FD1_PROMPT.md).
Authority: D34; start condition met by D36.

## Round 1 (Codex, 2026-12-04, HEAD `d227757`): FAIL (F-02, F-03, F-04)

The Maker's work is uncommitted in the working tree. Full suite: 1609
passed. FD-1a tests: 50 passed. Docs check: 0/0. The trials.jsonl hash
(`ae301c39…b8c2`), HEAD and status were unchanged from start to end. Two
driver runs gave byte-identical output (stage1 `7bd92acd…`, stage2
`16d570f7…`).

| # | Verdict | Finding |
|---|---|---|
| F-01 | PASS | Suite and docs check pass |
| F-02 | FAIL | The cache key in `scripts/funnel_stages.py` omits the cost fraction and `n_definition`: a cost change 0.001→0.002 returned the stale table, and a changed `n_definition` returned cached `n=None`. The driver ignores `--cache-dir` (no cache created). Stage 2 has no cache path |
| F-03 | FAIL | Two stage-summary rows (144 window cells and 15 pair evaluations → 2 rows); the card requires one row per evaluation. The existing test asserts 2 |
| F-04 | FAIL | `stage1.score_windows()` and `cached_stage1()` never call the guard; the driver labels input `DEVELOPMENT` unconditionally. A `PROTECTED` sentinel was iterated at both entry points (no real protected data was read) |
| F-05 | PASS | Below-floor label tested |
| F-06 | PASS | Floor and `n_definition` ship unset; nothing labelled good |
| F-07 | PASS | Synthetic only; no campaign |
| F-08 | PASS | `guard.py` guards development-access declarations and scratch destinations; `holdout.py` is the hash-chained registry. Not duplication |
| F-09 | PASS | The `runcache.CODE_FILES` addition changes B1/C-1 cache identities only, not arithmetic, costs, gates or trial identities. It couples caches (extra recomputation) but is acceptable |
| F-10 | PASS | No self-PASS, no commit |

Scratch cleanup was refused by tool policy:
`%TEMP%\codex-fd1a-e5c1fe6f0c9146d58a8c28e7a788b0f3` remains for owner
cleanup.

**Cleanup (2026-12-04):** the scratch directory was deleted on the owner's instruction.
