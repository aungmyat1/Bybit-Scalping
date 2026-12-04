# C-1 round 3: independent confirmation (Codex prompt)

**Why this exists.** [CHECK_C-1.md](../../evidence/CHECK_C-1.md) round 3
records **PASS for criterion 9 only**. Its header discloses that the same
session also wrote the Maker handoff
([REWORK3_GRID_PARITY.md](../../evidence/REWORK3_GRID_PARITY.md)).
[ROLES.md](../../01-charter/ROLES.md) requires the Maker and the Checker to
be different holders. So that PASS is not yet independent. This prompt asks
Codex, a different holder, to confirm or reject it.

- **Authority:** the existing C-1 scope (D26/D27, D31). It is not new work.
- **Criteria 1-8:** these passed in round 1 and are not re-judged here.

---

```
You are the independent Checker for C-1, criterion 9 only (grid trade parity
and unchanged warm-up). Verify the repository yourself. Do not rely on the
round-3 section of docs/evidence/CHECK_C-1.md or on
docs/evidence/REWORK3_GRID_PARITY.md: they were written by one session acting
as both Maker and Checker.

Rules:
- Edit, create or commit nothing in the repository.
- Send all reports, caches, ledger copies and scratch files to a temp
  directory, and delete it at the end.
- Never write to docs/evidence/trials.jsonl. Hash it before and after.
- No network calls, no MT5, and no arming or submitting of anything.
- Record branch, HEAD and `git status --short` at the start and the end.

Revisions:
- reference: 8ef895724aff99ed15aecff052aa0436d722a7f4 (pinned grid
  reference)
- repair: 9276d2dcb190c686d7c6877485348691f737a054
- current HEAD: d227757 or later

Checks:
1. Pin the reference. Extract scripts/backtest_trend.py from 8ef8957 and run
   it, not the current tree's copy. Confirm that backtest_trend.py,
   stop_distribution.py, strategy/trend_following.py, costs.py and gates.py
   are unchanged between 8ef8957 and 9276d2d.
2. Confirm the datasets. Show that data/{BTC,ETH,SOL}USDT_240m_bars.csv are
   identical to 9276d2d, and give their SHA-256 values.
3. Check parity across all 81 cells (3 symbols x 27). Drive the real
   scripts/b1_grid.py main() with scratch report, ledger and cache paths.
   Run it cold, then warm on the same cache. Match trades by the unique
   entry_utc (duplicates raise; no pairing by position) and compare exit
   time, side and exact Decimal R against the pinned reference. Report
   comparisons and mismatches for both runs.
4. Check origin and final-bar behaviour.
   - The grid uses reference_scan_origin = max(entry, ema) + 10 and
     final_bar_entry=False.
   - Walk-forward, PBO and report defaults are unchanged from 8ef8957:
     WARMUP_BARS 210, the default cell 55/20/200 gives 149 trades, and the
     walk-forward folds and pooled total are identical.
5. Check cache separation. The origin, final-bar flag, window and data each
   change the cache key. A warm hit adds no ledger row.
6. Run the tests and report the output exactly as printed, failures
   included:
     .venv\Scripts\python.exe -m pytest tests/test_grid_parity.py -q
     .venv\Scripts\python.exe -m pytest tests -q
     .venv\Scripts\python.exe scripts\check_docs.py
   The Maker harnesses (scripts/rework3_grid_evidence.py and
   rework3_mutation_check.py) are supplementary only. If you run them,
   confirm that they write only to scratch.
7. Confirm integrity at the end: trials.jsonl, trial_provenance.jsonl and
   gates.py have the same hashes as at the start; specs/ and docs/01-charter
   are unchanged; HEAD and status are unchanged.

Return one line, "VERDICT: PASS", "VERDICT: FAIL (check N: defect)" or
"VERDICT: BLOCKED (reason)", for criterion 9 only. Then give the evidence
for each check: commands and their outputs.

This verdict does not re-accept criteria 1-8, does not accept C-2 or C-3, and
authorizes no research. Do not fix anything you fail. Return the report in
your reply; the owner records it.
```
