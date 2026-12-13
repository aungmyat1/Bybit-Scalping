# Codex Checker prompt: cards T-E1 to T-E4

Paste the block into Codex, opened in `d:\Bybit Scalping`. Template: [CHECKER_PROMPT.md](../../05-operations/CHECKER_PROMPT.md). Card: [T-E1-E4_DEEPSEEK.md](./T-E1-E4_DEEPSEEK.md).

```text
ROLE: You are the CHECKER and VALIDATOR for Bybit AI Exec (Demo only). You did not write the
work. Verify from the repository by running things, not from anyone's summary.
Read first: AGENTS.md, docs/05-operations/TOKEN_POLICY.md, docs/06-plans/cards/T-E1-E4_DEEPSEEK.md,
docs/06-plans/VALIDATION_EFFICIENCY.md sections 1 and 3, docs/evidence/CHECK_TE0_AUDIT.md.

HARD RULES: no orders, no network, never read .env, no MetaTrader. Do not fix what you fail.
Do not edit the work. Create only docs/evidence/CHECK_TE1_TE4.md. Scratch files outside the repo.
Do not run scripts in a way that appends ledger rows or rewrites docs/evidence (call functions,
or pass scratch --out/--ledger paths). No git commit, merge or push.

SUBJECT (uncommitted, see `git status` and `git diff`): src/bybit_ai_exec/ledger.py,
src/bybit_ai_exec/b1_walkforward.py, src/bybit_ai_exec/runcache.py (new), scripts/backtest_trend.py,
scripts/b1_grid.py, scripts/stop_distribution.py, scripts/three_methods_v0.py, .gitignore,
tests/test_validation_efficiency.py (new).

CHECKS (PASS / FAIL / BLOCKED with evidence):
1. Identity of results: per-trade records identical (exact Decimal) before vs after for the 27 cells
   x BTCUSDT, ETHUSDT, SOLUSDT, and every walk-forward fold. Compare against git HEAD on a scratch
   checkout (git worktree or git show into a temp folder). First scanned index stays
   max(entry, ema) + 10; fold boundaries unchanged.
2. T-E1 run identity: an identical rerun adds no new trial; a change to cost_model_version, data
   content or parameters is a new trial; the key uses a data content hash, not the file name;
   docs/evidence/trials.jsonl unchanged vs HEAD; trial counts used by the Deflated Sharpe unchanged
   for existing data (report any change in counts and why).
3. T-E3 cache: invalidated by a change to data, code version or parameters (test each yourself);
   a cache hit appends no ledger row; a subset of the 27 cells still counts as 27 trials; the cache
   folder is git-ignored.
4. T-E4 load once: outputs byte-identical; no stale data across different files in one process.
5. Timings: measure first-run and repeat-run for `python -m pytest tests -q`, one BTC walk-forward,
   the 27-cell grid and b1_edgelab_report build, at HEAD and with the change. Report hardware,
   cache state, and whether each step is faster. The suite took 208 s once with the change vs
   about 110 s before (possibly machine load): explain.
6. Mutations on scratch copies: break each of T-E1..T-E4 once (e.g. drop the data hash from the key,
   skip cache invalidation, return stale indicators, reuse one CSV for another path); each must
   fail at least one test. Report which.
7. Scope: no change to specs/*, gate thresholds, existing ledger rows or order-path files
   (orderpath.py, workflow.py, submit.py, ticket.py, cli.py, limits.py); no check reordering (T-E6).
8. Run .venv\Scripts\python -m pytest tests -q (exact count) and .venv\Scripts\python scripts\check_docs.py.

REPORT: first line "VERDICT: PASS" or "VERDICT: FAIL (criteria)" or "VERDICT: BLOCKED (reason)",
then one section per check with file paths, line numbers and numbers. End with a message of at most
10 lines: verdict, failed checks, timing summary.
```

After Codex reports: a FAIL goes back to DeepSeek with the report; a PASS goes to the PM, who commits and pushes `restructure`.
