# C-1 Checker result - 2026-12-03

VERDICT: **FAIL - acceptance criterion 9 (grid trade parity and unchanged warm-up).**

Checker: Codex. Baseline HEAD: `8ef8957`. One review round; no implementation fixes,
commit, trading actions or terminal launch. Scratch root: `C:\Users\aungp\AppData\Local\Temp\codex_c1_review_bhkqqhrw`.
This checks the submitted working tree, including its pre-existing Maker changes.

## Failed criterion 9

The grid now calls `W._simulate(..., records=True)` at `scripts/b1_grid.py:123`
instead of HEAD's `backtest_trend.backtest`. Those engines have different scan
origins: `backtest_trend.py:161` uses `max(entry_lookback, ema_period) + 10`,
while `b1_walkforward.py:375` uses constant `WARMUP_BARS` (210).
The replacement changes actual trades in **48 of 81** full-history cells:
BTC 12/27, ETH 18/27, SOL 18/27. Equal trade counts can still hide different trades.

Concrete BTC 40/10/150 reproduction: HEAD grid path has 235 trades and first
entry `2020-08-10 00:00 UTC`; candidate has 234 and first entry
`2020-08-17 12:00 UTC`. BTC 40/10/250 changes 208 to 209 trades.
The BTC 40/10/150 mean R also changes from 0.1695397982850506340202087363 to 0.1725605240680960582341922015.
This violates the explicit unchanged warm-up and per-trade parity requirement.
Do not fix this by changing a frozen rule or by changing walk-forward semantics.
Return the engine/cache integration discrepancy to the Maker within its existing scope.

Independent failing command (project `.venv` Python):

```powershell
.venv\Scripts\python C:\Users\aungp\AppData\Local\Temp\codex_c1_review_bhkqqhrw/reproduce_grid_parity.py
```

Output: `grid parity mismatches: 48`, followed by the cells below, then:

```text
Traceback (most recent call last):
  File "C:\Users\aungp\AppData\Local\Temp\codex_c1_review_bhkqqhrw/reproduce_grid_parity.py", line 18, in <module>
    assert not bad, 'C-1 check 9: candidate grid changes HEAD trades'
AssertionError: C-1 check 9: candidate grid changes HEAD trades
```

Exit 1. An initial inline assertion of the same full-record/reference equality
also exited 1 (`<stdin>`, line 15, `AssertionError`); it was investigated, not
excluded as setup noise. No repository test was added or changed by the Checker.

## Other acceptance observations

| Check | Result and independent evidence |
|---|---|
| 1 | PASS: proven identity counts 1,1,2,3; unproven 1,2,3,4; Sharpe and expectancy reader lengths match these Sharpe-complete fixtures. |
| 2 | PASS as reported here: `trials_without_sharpe = 22` distinct identities with no observed Sharpe; 94 raw rows lack Sharpe. No values fabricated. |
| 3 | PASS: 29 provenance records (BTC 27, ETH 1, SOL 1), checked against cited commit `3eb18a7` manifests and matching legacy keys/cost versions. 20 unproven keys listed below. |
| 4 | PASS: `trial_count`, `sharpes`, `expectancies` deduplicate through `identity_of`; the independent identity probes agree. |
| 5 | PASS numerically: historical cold/warm replay preserves rows 121, identities 49, trend identities 29, trend Sharpes 27, variance 0.0006000826342778655158106877985. Check 9 separately rejects changed grid trades. |
| 6 | PASS: actual grid five-cell view and renamed view preserve 27 rows/identities/Sharpes and full-search variance 0.0005826620630108363152469592704. Warning now correctly says deflation uses ledger history. |
| 7 | PASS: separately declared bookkeeping fixture with its own ledger counts 3 identities/Sharpes. Renaming the original data does not reset 27. This tests isolated ledger accounting, not a production campaign manager. |
| 8 | PASS for cache mechanics: grid cold 0/27 and warm 27/0 hits/misses; BTC walk-forward cold 0/280, warm adds 280 hits; PBO cold 27 misses then 27 hits; actual report build hits the populated grid cache once; full BTC EMA(200) has one miss then one hit. A hit adds no ledger row. These do not cure check 9. |
| 9 | FAIL for changed grid trades. Fold/window and selected/pooled comparisons and cache round trips are reported below, but cannot establish grid parity by themselves. |

The refreshed current dataset legitimately adds 27 identities on a scratch replay:
121/49/29/27 becomes 148/76/56/54 (rows/all/trend/Sharpes); variance becomes
0.0005804981942139957435921306926. Warm replay adds nothing further.
The historical-data replay adds zero rows on its first run, correcting the old failure.
These are engineering replays of existing declared cells; no new strategy was researched.

## Parity and regenerated reports

The existing `backtest` functions match between HEAD and candidate across 81 cells;
1,458 instrumented fold/window traces and selected folds/pooled R also match.
Combined comparison digest: `d2e1051f04f46eccd5b78b65684c20b8d6ca20a36fb11a55fa4457b8e2c89e40`.
That comparison alone is insufficient: the changed grid no longer calls `backtest`.
The additional actual-grid-engine comparison above is what finds the 48 failures.

All 81 canonical `_simulate` results survive cold/warm cache serialization exactly;
record digest `54222bb338e7741f688cebf8512a05d7a781ed75b7c3fb723b33461056353715`.
This proves cache round trips, not agreement with HEAD's grid engine.
Historical/current grid reports regenerated into scratch are byte-identical cold/warm.
Actual full-BTC EdgeLab report regeneration: uncached and cached reference trades, pooled results and same-flag agree; rendered Markdown files are byte-identical. Walk-forward cold/warm/fresh outputs agree for BTC/ETH/SOL (125/104/88 pooled trades respectively). Two distinct 3,000-bar BTC windows also match their fresh results, correcting the old collision.

## Commands and suite output

All Python probes used `.venv\Scripts\python`, run from `D:\Bybit Scalping`:

- `C:\Users\aungp\AppData\Local\Temp\codex_c1_review_bhkqqhrw/probe_ledger.py C:\Users\aungp\AppData\Local\Temp\codex_c1_review_bhkqqhrw`: exit 0; counts/provenance/replays reported above, full JSON in `probes_ledger.json`.
- `C:\Users\aungp\AppData\Local\Temp\codex_c1_review_bhkqqhrw/probe_view.py C:\Users\aungp\AppData\Local\Temp\codex_c1_review_bhkqqhrw`: exit 0; actual 27-cell grid, five-cell and renamed views, separately declared three-cell fixture; full JSON in `probes_view.json`.
- `C:\Users\aungp\AppData\Local\Temp\codex_c1_review_bhkqqhrw/parity.py C:\Users\aungp\AppData\Local\Temp\codex_c1_review_bhkqqhrw/head D:/Bybit Scalping/data C:\Users\aungp\AppData\Local\Temp\codex_c1_review_bhkqqhrw/parity_head.json` and same against the working tree: exit 0 each; BTC 27/540, ETH 27/486, SOL 27/432 full cells/fold traces. Source snapshots contain Python files only; no credentials copied.
- `C:\Users\aungp\AppData\Local\Temp\codex_c1_review_bhkqqhrw/probe_cache.py C:\Users\aungp\AppData\Local\Temp\codex_c1_review_bhkqqhrw`: exit 0; exact per-consumer counters and parity flags in `probes_cache.json`.
- `C:\Users\aungp\AppData\Local\Temp\codex_c1_review_bhkqqhrw/reproduce_grid_parity.py`: exit 1 with assertion above. All mismatching cells are retained below and in `full_records.json`.
- `.venv\Scripts\python -m pytest tests -q`: **1546 passed in 432.02s (0:07:12)**; exit 0.
- `python scripts/check_docs.py`: before Checker writes: `0 broken link(s), 0 orphan document(s)`; exit 0. Final check below.
- `git diff --quiet HEAD -- docs/evidence/trials.jsonl specs src/bybit_ai_exec/gates.py`: exit 0.

Protected file hashes (specs, ledger, provenance, gates) were unchanged during checking.
No existing ledger row was modified. Checker writes only this report, the appended
C-1 follow-up in [CHECK_TE1_TE4.md](./CHECK_TE1_TE4.md), and blocked-card reports.
A check result grants no further permission.

## Grid mismatch output

| Symbol | Entry/exit/EMA | HEAD grid trades | Candidate grid trades |
|---|---|---:|---:|
| BTCUSDT | 40/10/150 | 235 | 234 |
| BTCUSDT | 40/10/250 | 208 | 209 |
| BTCUSDT | 40/20/150 | 172 | 171 |
| BTCUSDT | 40/20/250 | 155 | 156 |
| BTCUSDT | 40/30/150 | 153 | 153 |
| BTCUSDT | 40/30/250 | 139 | 140 |
| BTCUSDT | 55/10/250 | 188 | 189 |
| BTCUSDT | 55/20/250 | 142 | 143 |
| BTCUSDT | 55/30/250 | 130 | 131 |
| BTCUSDT | 70/10/250 | 169 | 170 |
| BTCUSDT | 70/20/250 | 129 | 130 |
| BTCUSDT | 70/30/250 | 120 | 121 |
| ETHUSDT | 40/10/150 | 202 | 201 |
| ETHUSDT | 40/10/250 | 188 | 188 |
| ETHUSDT | 40/20/150 | 163 | 162 |
| ETHUSDT | 40/20/250 | 154 | 154 |
| ETHUSDT | 40/30/150 | 135 | 134 |
| ETHUSDT | 40/30/250 | 129 | 129 |
| ETHUSDT | 55/10/150 | 179 | 178 |
| ETHUSDT | 55/10/250 | 165 | 165 |
| ETHUSDT | 55/20/150 | 146 | 145 |
| ETHUSDT | 55/20/250 | 137 | 137 |
| ETHUSDT | 55/30/150 | 124 | 123 |
| ETHUSDT | 55/30/250 | 118 | 118 |
| ETHUSDT | 70/10/150 | 159 | 158 |
| ETHUSDT | 70/10/250 | 151 | 151 |
| ETHUSDT | 70/20/150 | 130 | 129 |
| ETHUSDT | 70/20/250 | 125 | 125 |
| ETHUSDT | 70/30/150 | 112 | 112 |
| ETHUSDT | 70/30/250 | 110 | 110 |
| SOLUSDT | 40/10/150 | 193 | 192 |
| SOLUSDT | 40/10/250 | 171 | 172 |
| SOLUSDT | 40/20/150 | 147 | 146 |
| SOLUSDT | 40/20/250 | 132 | 133 |
| SOLUSDT | 40/30/150 | 122 | 121 |
| SOLUSDT | 40/30/250 | 111 | 112 |
| SOLUSDT | 55/10/150 | 169 | 168 |
| SOLUSDT | 55/10/250 | 152 | 153 |
| SOLUSDT | 55/20/150 | 131 | 130 |
| SOLUSDT | 55/20/250 | 120 | 121 |
| SOLUSDT | 55/30/150 | 109 | 108 |
| SOLUSDT | 55/30/250 | 101 | 102 |
| SOLUSDT | 70/10/150 | 149 | 148 |
| SOLUSDT | 70/10/250 | 137 | 138 |
| SOLUSDT | 70/20/150 | 118 | 117 |
| SOLUSDT | 70/20/250 | 109 | 110 |
| SOLUSDT | 70/30/150 | 99 | 98 |
| SOLUSDT | 70/30/250 | 92 | 93 |

## Unproven legacy keys

These 20 keys remain separate; no provenance was invented.

- `1850f6fe9fb57a29be8269ef6e5cb47c6671579c575736e6be024c3e232f8010`
- `3f9fd3ec323e81e789fcd4fe23a233a85cb2ad783985c78ff731ba405fca1134`
- `5638f349caa5577d835aa0216ccd291436d90ac9a81497961ce623d19f6c6bf1`
- `5a21a8aa7bd3547aa38a22e7c6a9d3b62cb8b38a0838225a2c87bdec2025dd57`
- `6e287d63a04b06ed1052dce1ef167c6e0f5f79d2c40dbe959d535d110763c027`
- `731e430b815b5138fcf7e85fab24473f867ccc1545c318f1bf2897c1e81280d1`
- `7bb971fedf5fff35c784b90bcab37c7b60d5972d80b5cbbbcb86934b98663521`
- `7d69257b865ad4cbe081573c6649a2f51a0474a7e32c6cb2746e68a477e02a3c`
- `8c9f230b3c5ff579f3c216dccc63fffadf82177dbd31dbcb72320a90ee01e6cc`
- `90fc558db48090deee6665a7568c40a5828fc41cffc6bad9dd4ac69fef9d067e`
- `a262d8e096d06b023c8d24a8101f0e0da6eeed4bfc14ac60f0e7ded7e35ba98b`
- `b2dd005ac0a39675f829dbbc844056f3e1d683474696679e750de8e77aff715e`
- `b84b53c4b7a079ab7859210a4270948d4729b1507da34477b687a28fd4034a52`
- `cd8f9b0f79b096a98ce68cf80604149fda7f74b2513c44d0d878da7f59428450`
- `cf46cf6a2625979863133069b49af0ebd14f572a7d76cd6fd50ec85bd3f83642`
- `d10d2c0a91db943d3b45435f4716def9ad5d0ced26a5b78516a008c64261262b`
- `dd4eb10f4a9b01e8aeac6bb67401740ea6317cad36a04d245e57f2e09b59107f`
- `df8081cfd13f38e6234d97f72bdb3f436d9a9c9c735a1d7db5967b2f936bfc7c`
- `ea71233523f2240feaff1d9611d6504ed8de7d2a61f711814855b4fe47c91c5f`
- `f6b895d94ff8094e86bc3aeec77dc9879b49b0ac4ac1fc9a2eb632d223a3490e`

## Final integrity and documentation check

`python scripts/check_docs.py` after all four Checker evidence writes:
`0 broken link(s), 0 orphan document(s)`; exit 0.
Protected-file SHA256 comparison against the pre-check snapshot: zero changes.


## Round 2 - C-1 criterion 9 re-check, 2026-12-03

**VERDICT: FAIL - criterion 9 remains reproducibly unsatisfied.**

Checker: Codex. Scope: criterion 9 only, plus the explicitly requested full suite.
HEAD: `8ef895724aff99ed15aecff052aa0436d722a7f4`. No implementation changes,
commits, terminal launches or trading actions. Rework 3 is **not present in this
checkout**: `scripts/b1_grid.py:125` still calls `W._simulate(records=True)` without
a grid-specific scan origin; `_simulate` still starts at `WARMUP_BARS=210` at
`src/bybit_ai_exec/b1_walkforward.py:375`. `tests/test_grid_parity.py` does not exist.
The preceding interrupted implementation turn made no source edits.

### Independent actual-grid comparison

Scratch root: `C:\Users\aungp\AppData\Local\Temp\codex_c1_round2_hxm4qsgc`.
Command: `.venv\Scripts\python C:\Users\aungp\AppData\Local\Temp\codex_c1_round2_hxm4qsgc/probe.py C:\Users\aungp\AppData\Local\Temp\codex_c1_round2_hxm4qsgc` (exit 1).
The probe invokes the actual `b1_grid.main()` for all three symbols, each with
scratch ledger/output/cache paths, capturing the returned canonical trade records.
It runs cold and warm. HEAD's `backtest` function is loaded from `git show
8ef8957:scripts/backtest_trend.py`; an AST observation adds only `exit_utc` at its
existing trade append, leaving its scan origin, decisions and arithmetic unchanged.
Trade maps use unique **entry timestamps**, with values `(exit timestamp, direction,
exact Decimal R)`. Duplicate entry timestamps are refused. Lists are not paired by
ordinal position. The complete results are in scratch `results.json` and the
reproducible script in `probe.py`.

```text
BTCUSDT cold/warm mismatches 12 12
ETHUSDT cold/warm mismatches 18 18
SOLUSDT cold/warm mismatches 18 18
TOTAL mismatches: 48
AssertionError: C-1 criterion 9: actual grid differs from HEAD by trade time
```

Each symbol's cold run has 0 cache hits / 27 misses; warm has 27 hits / 0 misses.
Cache hits therefore reproduce the parity defect. Both reports and all ledger
writes from these probes are scratch artifacts. The real ledger is unchanged.

BTC 40/10/150 still has HEAD 235 trades versus candidate 234; first entry changes
from `2020-08-10 00:00 UTC` to `2020-08-17 12:00 UTC`. Its timestamp maps have one
missing entry. Matching counts in some other cells do not mean matching trades.
HEAD's engine starts at `max(entry_lookback, ema_period)+10`; the grid's replacement
engine starts at 210. This violates unchanged grid warm-up and trade parity.

### Requested tests and documentation output

Targeted command `.venv\Scripts\python -m pytest tests/test_grid_parity.py -q`:

```text
ERROR: file or directory not found: tests/test_grid_parity.py

no tests ran in 0.01s
```

Command runner reported exit 1. Required all-symbol parity and scan-origin
regression tests cannot be inspected or fault-injected because their file is absent.
This is an additional unmet rework requirement, not a passing test selection.

Full suite command `.venv\Scripts\python -m pytest tests -q`:

```text
1546 passed in 355.03s (0:05:55)
```

Full suite exit 0.

`python scripts/check_docs.py` before the evidence append:

```text
0 broken link(s), 0 orphan document(s)
```

Exit 0. Final documentation check follows below.
SHA256 snapshots of the grid, reference engine, walk-forward, result cache,
all three data files, specs, gates and real ledger were compared before/after:
zero changes. No protected file was edited by this Checker.
This round does not re-accept C-1 criteria 1-8, C-2 or C-3 and grants no further work.

### Mismatching cold-run cells (warm results identical)

| Symbol | Entry/exit/EMA | HEAD trades | Candidate trades | Missing/extra entry times | Changed exit/direction/R at shared entry time |
|---|---|---:|---:|---:|---:|
| BTCUSDT | 40/10/150 | 235 | 234 | 1 | 0 |
| BTCUSDT | 40/10/250 | 208 | 209 | 1 | 0 |
| BTCUSDT | 40/20/150 | 172 | 171 | 1 | 0 |
| BTCUSDT | 40/20/250 | 155 | 156 | 1 | 0 |
| BTCUSDT | 40/30/150 | 153 | 153 | 2 | 0 |
| BTCUSDT | 40/30/250 | 139 | 140 | 1 | 0 |
| BTCUSDT | 55/10/250 | 188 | 189 | 1 | 0 |
| BTCUSDT | 55/20/250 | 142 | 143 | 1 | 0 |
| BTCUSDT | 55/30/250 | 130 | 131 | 1 | 0 |
| BTCUSDT | 70/10/250 | 169 | 170 | 1 | 0 |
| BTCUSDT | 70/20/250 | 129 | 130 | 1 | 0 |
| BTCUSDT | 70/30/250 | 120 | 121 | 1 | 0 |
| ETHUSDT | 40/10/150 | 202 | 201 | 1 | 0 |
| ETHUSDT | 40/10/250 | 188 | 188 | 2 | 0 |
| ETHUSDT | 40/20/150 | 163 | 162 | 1 | 0 |
| ETHUSDT | 40/20/250 | 154 | 154 | 2 | 0 |
| ETHUSDT | 40/30/150 | 135 | 134 | 1 | 0 |
| ETHUSDT | 40/30/250 | 129 | 129 | 2 | 0 |
| ETHUSDT | 55/10/150 | 179 | 178 | 1 | 0 |
| ETHUSDT | 55/10/250 | 165 | 165 | 2 | 0 |
| ETHUSDT | 55/20/150 | 146 | 145 | 1 | 0 |
| ETHUSDT | 55/20/250 | 137 | 137 | 2 | 0 |
| ETHUSDT | 55/30/150 | 124 | 123 | 1 | 0 |
| ETHUSDT | 55/30/250 | 118 | 118 | 2 | 0 |
| ETHUSDT | 70/10/150 | 159 | 158 | 1 | 0 |
| ETHUSDT | 70/10/250 | 151 | 151 | 2 | 0 |
| ETHUSDT | 70/20/150 | 130 | 129 | 1 | 0 |
| ETHUSDT | 70/20/250 | 125 | 125 | 2 | 0 |
| ETHUSDT | 70/30/150 | 112 | 112 | 2 | 0 |
| ETHUSDT | 70/30/250 | 110 | 110 | 2 | 0 |
| SOLUSDT | 40/10/150 | 193 | 192 | 1 | 0 |
| SOLUSDT | 40/10/250 | 171 | 172 | 1 | 0 |
| SOLUSDT | 40/20/150 | 147 | 146 | 1 | 0 |
| SOLUSDT | 40/20/250 | 132 | 133 | 1 | 0 |
| SOLUSDT | 40/30/150 | 122 | 121 | 1 | 0 |
| SOLUSDT | 40/30/250 | 111 | 112 | 3 | 0 |
| SOLUSDT | 55/10/150 | 169 | 168 | 1 | 0 |
| SOLUSDT | 55/10/250 | 152 | 153 | 1 | 0 |
| SOLUSDT | 55/20/150 | 131 | 130 | 1 | 0 |
| SOLUSDT | 55/20/250 | 120 | 121 | 1 | 0 |
| SOLUSDT | 55/30/150 | 109 | 108 | 1 | 0 |
| SOLUSDT | 55/30/250 | 101 | 102 | 1 | 0 |
| SOLUSDT | 70/10/150 | 149 | 148 | 1 | 0 |
| SOLUSDT | 70/10/250 | 137 | 138 | 1 | 0 |
| SOLUSDT | 70/20/150 | 118 | 117 | 1 | 0 |
| SOLUSDT | 70/20/250 | 109 | 110 | 1 | 0 |
| SOLUSDT | 70/30/150 | 99 | 98 | 1 | 0 |
| SOLUSDT | 70/30/250 | 92 | 93 | 1 | 0 |

Round 2 final `python scripts/check_docs.py` after the evidence append:
`0 broken link(s), 0 orphan document(s)`; exit 0.
