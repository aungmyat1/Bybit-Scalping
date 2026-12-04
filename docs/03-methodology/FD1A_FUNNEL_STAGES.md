# FD-1a funnel stages: window scoring and pair ranking (tooling)

Status: **FD-1a tooling implemented (D34)**. Synthetic fixtures only. No
campaign, no real market data, no freeze, no verdict. OD-b and OD-c remain open.

Card: [FUNNEL_DEV_CARD.md](../06-plans/cards/FUNNEL_DEV_CARD.md).
Decision: D34 in [DECISIONS.md](../01-charter/DECISIONS.md).

## What this is

FD-1 replaces blind parameter grids with a staged funnel that says *where* to
search before *what* to tune. FD-1a builds the tooling for stages 1 and 2 and
the guards around them. It scores nothing real.

| Module | What it does |
|---|---|
| `src/bybit_ai_exec/edgelab/stage1.py` | Window scoring: one row per (session, hour, ATR regime[, weekday, funding proximity]) cell |
| `src/bybit_ai_exec/edgelab/stage2.py` | Pair ranking inside a window, plus the unfiltered baseline per cell |
| `src/bybit_ai_exec/edgelab/stage_config.py` | Loads `stage_config_v1.json`; never substitutes a default |
| `src/bybit_ai_exec/edgelab/guard.py` | Refuses holdout/protected data; the `funnel_dev` scratch ledger |
| `scripts/funnel_stages.py` | The driver: builds both tables, writes them, appends the rows |

Reused, not duplicated: `funnel.py`, `robustness.py`, `holdout.py`, `costs.py`,
`windows.py`, `scan.py`, `runcache.py`.

## Round-1 rework (F-02, F-03, F-04)
Codex round 1 failed three items; the rest passed and is unchanged.

**F-02, cache.** The cache key for each stage table now carries everything that
changes its output: the **actual cost fraction** (`cost.round_trip_fraction`,
not just the `costs-v1` label), the **`n_definition`**, the **canonical hash of
the whole stage config** (`config.as_json()`, so the floor, dimensions and
thresholds are all in the key), the **data hash** and the **code version**. The
first cut keyed on the config id and the cost-model version only, so a cost
change 0.001→0.002 returned the stale table and a changed `n_definition`
returned cached `n=None`. Stage 2 has its own key, which additionally carries
**`pairs_per_cell`** and **`pairs_sha256`** — the content hash of the pair rows
the run will actually rank. `--cache-dir` is passed through to `run_once()`; with
it set, run 1 misses and run 2 is served from the cache with byte-identical
tables.

| Stage-2 argument | In the key? | Why |
|---|---|---|
| `pairs` | yes, as `pairs_sha256` | the ranked rows; the output is a pure function of the list |
| `pairs_per_cell` | yes, as `pairs_per_cell` | it selects how many windows the rows cover |
| `bars` / `n_for_spec` | yes, as `data_sha256` and `window_sha256` | the rows and their window keys derive from the bars |
| `cost.round_trip_fraction` | yes, as `cost_fraction` | part of the run identity |
| `config.n_definition` | yes, as `n_definition` | decides `n`, which decides the floor label |
| `config.sample_floor` | yes, via `config_sha256` | the label switch |
| `config.range_to_cost_min` | yes, via `config_sha256` | the `RANGE_TO_COST_FAIL` threshold |
| `config.dimensions`, `atr_period`, `funding_hours`, `funding_proximity_minutes` | yes, via `config_sha256` | they shape the stage 1 cells that supply the window keys |
| `config.cost_model_version` | yes | separate key component |
| the setup detector | yes, as `setup` | `sweep_setup` supplies the cells |
| the code | yes, as `code_sha256` | `runcache.CODE_FILES` |
| `out_dir`, `scratch`, `cache_dir` | no | none of them changes the output bytes |

**F-03, ledger.** One scratch row per **evaluation**, not per stage: one per
stage 1 window cell and one per stage 2 pair evaluation (FUNNEL_DEV_CARD.md,
Ledger). A full run is 144 cells + 15 pairs = 159 rows. Each row is tagged
`funnel_dev` and carries `["stage","<n>"]` plus the cell it scored. The test
that asserted 2 rows is replaced by one asserting
`rows == cells + pairs`, with the per-stage counts checked separately, and by
one asserting `docs/evidence/trials.jsonl` is byte-unchanged.

## Round-2 rework (F-02, F-04)

Codex round 2 failed two items; the rest passed and is unchanged. F-03 stays
repaired at 159 rows.

**F-02, stage-2 key completeness.** `pairs_per_cell` changes the stage-2 table —
a warm run asked for one window returned the cached fifteen pairs where a fresh
run gives five — so it is now in the key, together with `pairs_sha256`, the
content hash of the actual pair rows this run will rank. The key builder is
split into `stage1_cache_key()` and `stage2_cache_key()`, each documenting its
own arguments; `pairs_digest()` binds the key to row content, so any change to
the window selection or the per-symbol values is a different key by
construction rather than by enumeration.

**F-04, guard first.** `run_once()` calls `refuse_holdout()` as its first
executable statement — before the bars are generated, before the code hash,
before the cache is opened. The earlier cut guarded only inside the scorers, so
a run whose caches both hit never reached a scorer and a `PROTECTED` population
was accepted and ledger rows were written. Tests now cover the cold **and** warm
paths, with the cache pre-filled by a legitimate `DEVELOPMENT` run, and assert
the refusal raises with zero read attempts, writes no ledger row and adds no
cache entry.

**F-04, guard.** Every scoring entry point — `stage1.score_windows`,
`stage1.dimension_values`, `stage2.rank_pairs`, `stage2.baselines`,
`cached_stage1` and `run_once` — takes a **required** `data_class` and calls
`refuse_holdout()` **before** it reads its input. There is no default class. The
driver no longer labels its input `DEVELOPMENT` unconditionally: the class comes
from the fixture (a `<bars>.class.json` sidecar) or from `--data-class`, and an
absent declaration is refused. Tests pass a read-counting sentinel marked
`PROTECTED` and one marked `HOLDOUT` to each entry point and assert the refusal
raises with **zero read attempts**.

## Round-2 rework (F-02, F-04)

Codex round 2 failed two items; the rest passed and is unchanged.

**F-02, stage-2 key completeness.** `pairs_per_cell` changes the stage-2 table
— a warm run asked for one window returned the cached fifteen pairs where a
fresh run gives five — so it is now in the key, together with `pairs_sha256`,
the content hash of the actual pair rows this run will rank. The key function is
split into `stage1_cache_key()` and `stage2_cache_key()` so each stage documents
its own arguments. `pairs_digest()` binds the key to the row content, so any
change to the window selection or the per-symbol values is a different key by
construction rather than by enumeration. The full argument table is in the
`stage2_cache_key()` docstring.

**F-04, guard first.** `run_once()` now calls `refuse_holdout()` as its first
executable statement — before the bars are generated, before the code hash,
before the cache is opened. The earlier cut guarded only inside the scorers, so
a run whose caches both hit never reached a scorer and a `PROTECTED` population
was accepted. Tests cover the cold and warm paths, with the cache pre-filled by
a legitimate `DEVELOPMENT` run, and assert the refusal raises with zero reads,
writes no ledger row and touches no cache entry.

## Stage 1: window scoring

Input: bars plus a cost model. Output, per window cell:

| Column | Definition |
|---|---|
| `setup_density_pct` | setups per 100 bars in the cell |
| `range_to_cost` | `median(high - low)` in the cell divided by the round-trip cost **in the same price units** (cost fraction × the cell's median close) |
| `net_range_over_cost` | `range_to_cost - 1`, the card's "net range divided by round-trip cost" |
| `bars_n`, `setups_n`, `trades_n` | the three raw counts |
| `n` | **`None`** until the config names an `n_definition` |

`range_to_cost` is dimensionless because the numerator and the denominator are
both price units at the same reference price. Changing the reference price
scales both and leaves the ratio unchanged, which is what makes a cell summary
comparable across symbols.

**Why three counts and a null `n`.** The card says "Trades, setups and bars are
different counts; the owner fixes which one before OD-b is set." Picking one in
code would decide OD-b. The module therefore computes all three and leaves `n`
`None` until `n_definition` is set in config.

Deterministic and cacheable: the table is a pure function of (bar content, cost
fraction, dimensions, setup detector, ATR period, funding grid). Nothing reads a
clock. `table_digest()` is the content hash used to compare two runs.

`n_definition` is `None` in the shipped config, so `n` is `None` there.

## Stage 2: pair ranking

The card names the inputs in order: volume rank, spread, `range_to_cost >= 3`,
ATR %, BTC correlation. All five are fields on `PairInput` and all five are in
the deterministic sort key; the symbol name breaks the final tie so two
otherwise-equal rows still order identically.

The **unfiltered baseline** is reported separately, per cell, over every member,
before the floor and before the cost ratio. The card's kill-first rule depends
on that: a filter that improves the ranking while turning a positive baseline
negative has to be visible, not hidden behind the ranking.

Labels (closed vocabulary):

| Label | Meaning |
|---|---|
| `GOOD` | above the floor and `range_to_cost >= 3`; the only label that gets a rank |
| `INSUFFICIENT_SAMPLE` | below the floor, or `n` unavailable |
| `FLOOR_UNSET` | the config has no floor; **nothing** is labelled good |
| `RANGE_TO_COST_FAIL` | sample is adequate but the cost ratio is below 3 |

Only `GOOD` pairs receive a rank. A non-good pair keeps `rank = None`, so
nothing downstream can mistake a labelled-as-weak row for a recommendation.

## The sample floor (OD-b, open)

The floor lives in `stage_config_v1.json` and is **`null`**. While it is null,
`rank_pairs` returns every pair with `label=FLOOR_UNSET`, `eligible=False`,
`good=False` and no ranks — including pairs whose numbers would otherwise clear
both the floor and the cost ratio.

That is the whole point: an unset floor must not behave like a permissive one.
No default value ships. Tests use synthetic floor values only, and a test asserts
the loader keeps a missing floor key as `None` rather than substituting one.

`n_definition` is likewise `null`. Setting the floor without setting
`n_definition` yields `INSUFFICIENT_SAMPLE`, because there is no count to compare
against the floor.

## Ledger tagging

Every synthetic **evaluation** appends **exactly one** row to a **scratch**
ledger, never to `docs/evidence/trials.jsonl` — one row per stage 1 window cell
and one per stage 2 pair evaluation (FUNNEL_DEV_CARD.md, Ledger).
`ScratchLedger` refuses a path that resolves to the real ledger, and
`scratch_path()` additionally refuses any path under `docs/evidence/`, so a
caller cannot append to the record by passing the wrong string.

Each row carries `note: "funnel_dev"` and `["stage","<n>"]` in `params`. The
stage tag cannot be smuggled in through `params`; the guard owns the key. A row
without either is refused by `require_tagged()`.

A cache hit appends no row: the cache is a memo, the ledger is the record.

Real-ledger rows start in FD-1b. FD-1a's rows are scratch.

## Holdout guard

Stages 1–5 are development. They may read the development population and nothing
else. `refuse_holdout()` raises `HoldoutRefusal` unless the population is
declared `DEVELOPMENT`.

The guard runs **before** the input is read at every scoring entry point
(F-04), and in `run_once()` it is the **first executable statement** — before
the bars are generated, before the code hash and before the cache is opened
(round-2 F-04). A cache hit must never skip the refusal, so a run whose caches
both hold a previous result still refuses a refused population.
`score_windows`, `dimension_values`, `rank_pairs`, `baselines`, `cached_stage1`
and `run_once` all take a required `data_class` with no default and call
`refuse_holdout()` first, so a refused population is refused with zero read
attempts rather than after a partial scan. `development_bars()` remains the
sanctioned door for a caller that wants the bars handed back after the check.

The guard is keyed on an explicit declared class, never on a heuristic. An
undeclared class is refused too: an unlabelled population cannot be *shown* to be
development data, and the fail-closed direction is to refuse.

The driver does not assume a class. It takes one from the fixture (the
`<bars>.class.json` sidecar, if present) or from `--data-class`, and refuses when
neither supplies one, so a caller can express a holdout or protected population
and have it refused rather than silently relabelled.

A static test asserts `stage1.py`, `stage2.py` and `stage_config.py` cannot
reach any holdout symbol or path, so the guard cannot be bypassed by editing a
stage module alone.

## Driver

```
.\.venv\Scripts\python.exe scripts\funnel_stages.py --out <dir> --scratch <file> --data-class DEVELOPMENT
.\.venv\Scripts\python.exe scripts\funnel_stages.py --out <dir> --data-class DEVELOPMENT --cache-dir <dir> --check-determinism
```

`--data-class` is required (F-04). `--cache-dir` is optional and, when set, is
passed through to both stages (F-02).

The driver runs on a **synthetic fixture generated in memory** and refuses any
`--bars` path that is not under `--fixture-root`. It has no flag that reads
`data/`; FD-1a is synthetic only (D34). The default output directory and scratch
file are temp paths, so a plain run writes nothing into the repository.

`--check-determinism` runs the whole build twice and fails when the two table
digests differ. Both tables are also written as fixed-width text so a human can
diff them. The run summary reports `cache miss/miss` then `cache hit/hit` when
`--cache-dir` is set, which is the F-02 evidence that a second run is served
from the cache.

Acceptance item 2 of the card is "two runs produce byte-identical output". A
test asserts the four output files are byte-identical between two runs.

## Descriptive metrics (OD-c, open)

D34: "FD-1a makes the floor a config value and builds no PF/WFE/Monte Carlo
output until OD-c is answered." All three flags in `descriptive_metrics` are
`false`. No PF, WFE or Monte Carlo drawdown is produced anywhere in FD-1a.

A test asserts `gates.py` contains none of `profit_factor`, `wfe`,
`monte_carlo` or `descriptive_metrics` and does not import the edgelab package,
so there is nothing for a gate to read even after OD-c is answered. When OD-c is
answered the switch is set in config and the metrics become descriptive output
only.

## What FD-1a does not do


- No real market data, no campaign, no B1 or funding-carry run. That is FD-1b,
  and it also waits on the OD-3 population being named.
- No freeze, no spec, no gate threshold change.
- No PF/WFE/Monte Carlo until OD-c is answered.
- No `n` and no floor until OD-b is answered.
- No change to `identity_of()`, to ledger rows, to `specs/` or to the order path.
- No QuantConnect run (FD-1a authorizes none).

## Open owner decisions

- **OD-b** — the sample floor, and first the definition of `n` (trades, setups or
  bars). Until both are set, ranking labels nothing good.
- **OD-c** — whether PF, WFE and Monte Carlo drawdown are reported as
  descriptive diagnostics. Until answered, none are produced.
