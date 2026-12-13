# DeepSeek prompt: cards T-E1 to T-E4

Paste everything in the block into DeepSeek, opened in the repository folder `d:\Bybit Scalping`.

```text
ROLE: You are the MAKER (main worker) on the Bybit AI Exec project. A separate Checker
will review your work. Never mark your own work as checked.

READ FIRST, in order, and nothing else until needed:
1. AGENTS.md
2. docs/05-operations/TOKEN_POLICY.md
3. docs/06-plans/cards/T-E1-E4_DEEPSEEK.md   (your task card)
4. docs/06-plans/VALIDATION_EFFICIENCY.md sections 1 and 3 (measurements and card details)
5. Only the source files the card names: src/bybit_ai_exec/ledger.py,
   src/bybit_ai_exec/b1_walkforward.py, scripts/backtest_trend.py, scripts/b1_grid.py,
   scripts/stop_distribution.py (load_bars), scripts/three_methods_v0.py,
   scripts/b1_edgelab_report.py, and their tests.

TASK: implement cards T-E1, T-E2, T-E3, T-E4 in that order.
- T-E1 run identity: the trial key includes cost_model_version and a sha256 of the data
  content (not the file name). An identical rerun adds no new trial; a change to costs,
  data or parameters is a new trial. The ledger is append-only: never edit or delete an
  existing row of docs/evidence/trials.jsonl.
- T-E2 indicator cache: compute EMA and Donchian series once per dataset and reuse them
  across the 27 grid cells and all walk-forward folds. Per-trade results must be
  IDENTICAL (exact Decimal) for 27 cells x BTC, ETH, SOL x every fold. Warm-up (first
  scanned index max(entry, ema) + 10) and fold boundaries must not change.
- T-E3 result cache: content-keyed (data sha256 + code version + parameters), stored in
  a git-ignored folder (add it to .gitignore). Changing data, code or parameters must
  invalidate it (write tests). A cache hit appends no ledger row. Using a subset of the
  27 cells still counts as 27 trials.
- T-E4 load once: each CSV is parsed once per process; outputs byte-identical.

MEASURE: before changing code, time `python -m pytest tests -q`, one
b1_walkforward run on BTC, the 27-cell grid and b1_edgelab_report build (call the
functions or use scratch --out/--ledger paths so no evidence file or ledger row is
written). Time again after. Report first-run and repeat-run times separately, with
CPU, git HEAD and data sha256. Two timings are preliminary, not guarantees.

PROVE CORRECTNESS: for each card, a test that would fail if the optimisation changed a
result. On a scratch copy (outside the repo), break each optimisation once and show a
test fails. Compare sha256 of docs/evidence/trials.jsonl and docs/evidence/*.md before
and after your benchmarks: they must be unchanged.

HARD RULES:
- Demo-only project. Never read .env or any credential. Never place, arm or confirm an
  order. No network calls. Do not launch MetaTrader.
- Do not change specs/*, gate thresholds in src/bybit_ai_exec/gates.py, or any existing
  ledger row. Do not change order-path files (orderpath.py, workflow.py, submit.py,
  ticket.py, cli.py, limits.py).
- Do not reorder validation checks (that is card T-E6, not this batch).
- Do not edit files you did not need for the card. Leave other people's uncommitted
  files alone (check `git status` first and list what was already modified).
- No git commit, merge or push. Leave changes in the working tree for the Checker.
- Use the project's venv: .venv\Scripts\python.
- If a test shows the optimisation changes any trade, STOP and report it; never weaken
  a test to pass.

FINISH WITH:
- `.venv\Scripts\python -m pytest tests -q` (exact count, failures if any)
- `.venv\Scripts\python scripts\check_docs.py` (0 broken links expected)

FINAL REPORT (max 20 lines):
1. Files changed, per card.
2. Before/after timings (first run, repeat run) for each measured command.
3. Proof of identical results: what was compared and the result.
4. Mutation results per card.
5. Ledger and evidence hashes before/after.
6. Unresolved findings.
State: "Maker work for the Checker, not a PASS."
```

## After DeepSeek finishes

Send its final report to the Checker (Codex, or the Claude PM for a stand-in Checker) with
[CHECKER_PROMPT.md](../../05-operations/CHECKER_PROMPT.md). Nothing is committed until the Checker passes.
