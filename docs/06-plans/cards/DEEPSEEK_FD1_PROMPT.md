# DeepSeek prompt: Maker for FD-1a (funnel development tooling)

Written for DeepSeek as Maker.

**Ready to paste (2026-12-04).** D34 is recorded and C-1 has passed (D36).
OD-b (the sample floor) and OD-c (descriptive metrics) are still open, so
items 3 and 6 below apply as written.

You are the Maker for Bybit AI Exec. Read these first, in this order:
1. `AGENTS.md`
2. `docs/05-operations/TOKEN_POLICY.md`
3. `docs/06-plans/cards/FUNNEL_DEV_CARD.md`
4. decisions D30-D36 in `docs/01-charter/DECISIONS.md`

Rules:
- **Scope:** do FD-1a only. That means tooling and synthetic fixtures. Do not
  run anything on real market data, do not run a campaign, and do not read the
  holdout or the protected population.
- **Demo only:** never arm a session, confirm a ticket or place an order. Never
  read or print `.env` or keys. Do not launch MT5.
- **Do not edit:** `specs/`, gate thresholds, or existing `trials.jsonl` rows.
  Risk sizing, leverage and loss limits are not requirements or experiment axes.
- **Reuse:** read the current `src/bybit_ai_exec/edgelab/` (`funnel.py`,
  `robustness.py`, `holdout.py`), `windows.py`, `scan.py` and `costs.py`
  before writing code. Extend these modules; do not duplicate them.
- **Reporting:** report test output as it is, failures included. Do not mark
  your own work as checked. Do not commit.

Build:
1. **Stage 1 window scoring.** Input: bars plus a cost model. Output, per
   window cell (session, hour, weekday, ATR-percentile regime, funding
   proximity):
   - setup density
   - net range divided by round-trip cost
   - n

   The output must be deterministic and cacheable.
2. **Stage 2 pair ranking.** Rank the pairs within each top window using
   volume rank, spread, `range_to_cost >= 3` (definition in the card), ATR % and BTC correlation. Also
   output the unfiltered baseline net expectancy per cell.
3. **Sample floor.** A cell below the floor is labelled `INSUFFICIENT_SAMPLE`
   and is never ranked as good. The floor comes from config and is **unset** by default (OD-b open).
   When unset, ranking refuses to label any cell as good. Tests use synthetic
   floor values only; no default value ships.
4. **Ledger tagging.** Each synthetic evaluation appends exactly one row to a
   **scratch ledger** (temp path), never to `docs/evidence/trials.jsonl`; add a
   test that the real ledger is unchanged. Rows carry
   `note: "funnel_dev"` and `["stage","<n>"]` in `params`.
5. **Holdout guard.** Stage 1-5 code paths refuse holdout or protected data.
   Enforce this with a test.
6. **Descriptive metrics.** Skip until OD-c is answered (D34). If OD-c is yes, add PF, WFE and Monte Carlo
   drawdown as descriptive output only. Add a test that `gates.py` never reads
   them.
7. **Driver.** Add a driver script in `scripts/` that produces the window and
   pair tables. Two runs must be byte-identical.

Report:
- files changed
- tests added
- the full `.venv\Scripts\python -m pytest tests -q` summary
- the `python scripts/check_docs.py` output
- anything left undone
- the start and end `git rev-parse HEAD` and `git status --short`

Save the report as a file outside the repo and give its path. Then stop. Codex runs one Checker round against the FD-1 acceptance list.

---

## Codex prompt: Checker for FD-1a (one round)

```
You are the Checker for FD-1a. Verify from the repository, not the Maker's
report. Read the Maker report file in full first: <PATH>

Rules:
- Do not fix what you fail, and do not commit.
- Send any scratch output to a temp directory and delete it at the end.
- No real market data, network, MT5, arming or submitting.
- Hash docs/evidence/trials.jsonl at the start and the end.
- Record HEAD and `git status --short` at the start and the end.

Read docs/06-plans/cards/FUNNEL_DEV_CARD.md (Acceptance) and decisions
D34-D36. Then return PASS, FAIL (name the criterion) or BLOCKED for each:

| # | Criterion |
|---|---|
| F-01 | `.venv\Scripts\python -m pytest tests -q` passes and `python scripts/check_docs.py` passes; report the output as printed |
| F-02 | The window and pair tables are reproducible from the cache; two driver runs give byte-identical output (show both hashes) |
| F-03 | Each synthetic evaluation appends exactly one row to a scratch ledger, tagged `funnel_dev` and with its stage; a test proves trials.jsonl is untouched, and its hash is unchanged |
| F-04 | No stage 1-5 code path reads holdout or protected data; a test enforces it |
| F-05 | A cell below the floor is labelled INSUFFICIENT_SAMPLE (test) |
| F-06 | No floor value ships by default; with the floor unset, no cell is labelled good (test); tests use synthetic floors only |
| F-07 | Only synthetic fixtures are used; no real-data run and no campaign |
| F-08 | Existing edgelab modules (funnel, robustness, holdout), windows, scan and costs are extended, not duplicated |
| F-09 | No change to specs/, gate thresholds, existing ledger rows, the order path or .env; descriptive metrics are absent (OD-c open), or gates.py provably never reads them |
| F-10 | The Maker did not self-PASS and did not commit |

PASS means FD-1a tooling is accepted. It does not authorize FD-1b, any real
data run, or OD-3.
```

---

## DeepSeek rework prompt: FD-1a round 2

```
Rework FD-1a. Codex round 1 failed F-02, F-03 and F-04
(docs/evidence/CHECK_FD-1a.md); everything else passed, so keep it.
Same rules as the Maker prompt above. Change only what is needed for these
fixes, and do not commit.

1. F-02, cache.
   - The cache key for each stage table must contain everything that changes
     its output: the actual cost fraction, n_definition, and the canonical
     hash of the whole stage config (including floor, dimensions and
     thresholds), plus the data hash and code version.
   - The driver must pass --cache-dir through to run_once(); with
     --cache-dir set, a cache is created and a second run is served from it.
   - Add a stage-2 cache path with the same key rules.
   - Tests: changing the cost misses and returns the fresh table;
     changing n_definition misses; the second driver run hits the cache
     and gives byte-identical output.
2. F-03, ledger. Append one scratch-ledger row per evaluation: one per
   stage-1 window cell and one per stage-2 pair evaluation (per
   FUNNEL_DEV_CARD.md, around line 74), each tagged `funnel_dev` and with
   its stage. Replace the test that asserts 2 rows with one that asserts
   rows == window cells + pair evaluations, and that trials.jsonl is
   unchanged.
3. F-04, guard.
   - Every scoring entry point (stage1.score_windows, cached_stage1, the
     stage-2 ranker, and any other public function that iterates bars) must
     call the guard before reading its input.
   - Require an explicit data class; there is no default.
   - The driver must not set DEVELOPMENT unconditionally. Take the class
     from the fixture or the --bars declaration, and refuse when it is
     absent.
   - Tests: a sentinel marked PROTECTED (and one marked HOLDOUT), passed to
     each real entry point, raises the refusal before any iteration (assert
     zero read attempts).

Report as before: save it as a file outside the repo and give its path.
Include files changed, the full test output, the docs check, start and end
HEAD and status, and anything left undone. End with READY FOR CHECK and
"This is not a PASS."
```

---

## DeepSeek rework prompt: FD-1a round 3

```
Rework FD-1a again. Codex round 2 (docs/evidence/CHECK_FD-1a.md) failed
F-02 and F-04; everything else passes, so keep it. Fix only these two. Do
not commit, and work on top of HEAD 0048e74.

1. F-02. Build the stage-2 cache key from every input that changes the
   stage-2 output, including pairs_per_cell and the list of windows passed
   in (not only the config hash). List each argument of the stage-2 path
   and say whether it is in the key or provably does not affect output.
   Test: a warm run with a different pairs_per_cell misses and returns the
   fresh table.
2. F-04. In run_once(), call the guard first, before hashing, reading or
   checking any cache. A cache hit must never skip the refusal. Tests: for
   PROTECTED and HOLDOUT sentinels, both cold and warm (with the cache
   pre-filled by a DEVELOPMENT run), run_once raises the refusal with zero
   reads, writes no ledger row and touches no cache entry.

Report as before (file outside the repo, path given): files changed, full
test output, docs check, start and end HEAD and status. End with READY FOR
CHECK and "This is not a PASS."
```

Checker results: [CHECK_FD-1a.md](../../evidence/CHECK_FD-1a.md).
