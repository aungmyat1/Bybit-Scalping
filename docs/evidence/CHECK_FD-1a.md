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

## Round 2 (Codex, 2026-12-04, HEAD `0048e74`): FAIL (F-02, F-04)

Baseline: the owner commit `0048e74` (parent `d227757`) contains the round-1
work and the rework. The commit is not acceptance. Rework report SHA-256
`c2ade768…7b21`. Full suite: 1633 passed. FD-1a tests: 74 passed. Docs
check: 0/0. trials.jsonl `ae301c39…b8c2` unchanged. F-01 and F-03 to F-10
PASS; F-03 is now repaired (159 rows = 144 stage-1 + 15 stage-2, all tagged).

| # | Finding |
|---|---|
| F-02 | `pairs_per_cell` changes the stage-2 table but is not in the stage-2 cache key (`scripts/funnel_stages.py:254`, key at `:259`). A warm run asked for 1 window returned the cached 15 pairs; a fresh run gives 5 |
| F-04 | `run_once()` hashes the bars before any guarded scorer, and when both caches hit, no scorer runs, so a PROTECTED or HOLDOUT sentinel is accepted and ledger rows are written. The `run_once` refusal test covers only the cold path and does not assert zero reads |

Scratch cleanup was refused by tool policy:
`%TEMP%\codex-fd1a-r2-a86dc2dff11f4780aaee6c18271ab6b2`.

**Cleanup (2026-12-04):** the round-2 scratch directory was deleted on the owner's instruction.

## Round 3 (Codex, 2026-12-04, HEAD `0048e74` + working tree): **PASS**

Report SHA-256 `42f09eee…af06`. F-01 to F-10 all PASS. Full suite: 1641
passed. FD-1a tests: 82 passed. Docs check: 0/0. trials.jsonl
`ae301c39…b8c2` unchanged; HEAD and status unchanged from start to end.

- F-02: the stage-2 key binds the pair rows (`pairs_sha256`, all 11
  `PairInput` fields), `pairs_per_cell`, the data and window digests, cost,
  `n_definition`, code and the canonical config. Each mutation changes the
  key. The round-2 probe now misses and matches the fresh table.
- F-04: `run_once()` refuses first. PROTECTED and HOLDOUT, cold and warm:
  0 reads, no output, no ledger row, cache unchanged. All six entry points
  require an explicit class; the CLI exits 2 when the class is missing or
  refused.
- F-03: 159 rows (144 + 15), all tagged, in both cold and warm runs.

**Scope:** FD-1a tooling is accepted. FD-1b, any real-data run and OD-3 are
not authorized. The round-3 code is uncommitted on top of `0048e74`.
