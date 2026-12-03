# Agent prompts: implement the SOP priorities (C-1 fix, then M-TFC-0)

> **SUPERSEDED 2026-12-03 by audit M-EDGE-SOP-OPT-01** ([AUDIT_M-EDGE-SOP-OPT-01.md](../../evidence/AUDIT_M-EDGE-SOP-OPT-01.md)). Do not paste.
> - Part A: the Rework 3 repair already exists (commit `9276d2d`). Its authority is C-1's own rework scope (D26/D27, D31 C-1), not DS-1. Use the handoff and round-3 checklist in the audit record instead.
> - Part B: conflicts with TREND_FAMILY_COMPARISON §9 (M-TFC-0 is report-only, no files). Withdrawn.

Written for DeepSeek as Maker, and for Codex as Checker. Paste each part
as-is.

Source: [PROFESSIONAL_SOP_MAPPING.md](../../03-methodology/PROFESSIONAL_SOP_MAPPING.md)
§3, [TREND_FAMILY_COMPARISON.md](../../04-strategies/TREND_FAMILY_COMPARISON.md)
§9, and D31 and D35.

**Authority:**
- **Part A** is authorized: DS-1 includes fixing Checker failures (D31).
- **Part B** is documentation only. It starts only after the owner writes
  "M-TFC-0: go" and that is recorded as a decision. D35 authorized planning
  only.

---

## Part A: DeepSeek, fix C-1 criterion 9 (authorized)

You are the Maker for Bybit AI Exec. Read these first, in this order:
1. `AGENTS.md`
2. `docs/05-operations/TOKEN_POLICY.md`
3. `docs/evidence/CHECK_C-1.md`
4. `docs/06-plans/cards/DEEPSEEK_REWORK3_T-E1-E3.md`

Do exactly what rework 3 says. In summary:

- **Problem.** `scripts/b1_grid.py` now uses `b1_walkforward._simulate`, which
  scans from `WARMUP_BARS = 210`. HEAD's grid used `backtest_trend.backtest`,
  which scans from `max(entry_lookback, ema_period) + 10`. Trades differ from
  HEAD in 48 of 81 cells.
- **Fix.** Make the grid output equal HEAD trade for trade in all 81 cells (BTC,
  ETH, SOL × 27). Match on entry time, exit time, direction and R, by time, not
  by list position. Keep the run cache: either call `backtest_trend.backtest`
  behind the cache, or pass HEAD's scan origin to the grid path only.
- **Do not change:**
  - walk-forward behaviour or `WARMUP_BARS`
  - frozen rules, `specs/` or gate thresholds
  - existing `docs/evidence/trials.jsonl` rows
  - the AM-1 search accounting that already passed (C-1 checks 1-8)
- **Add `tests/test_grid_parity.py`:**
  - per-cell trade parity against HEAD's engine, for all three symbols, with a
    cold and a warm cache;
  - one test that fails if the grid scan origin changes.

Rules:
- Demo only: no orders, no `.env` or keys, no MT5.
- Stay inside the rework 3 file scope.
- Do not commit. Do not mark your own work as checked.

Report, as it is, failures included:
- files changed
- tests added
- the full `.venv\Scripts\python -m pytest tests -q` summary
- the `python scripts/check_docs.py` output

Then stop.

### Codex: C-1 round 3, criterion 9 only

You are the Checker. Read `AGENTS.md` and `docs/evidence/CHECK_C-1.md`. Then:

1. Re-run your parity reproduction against HEAD `8ef8957`'s grid engine for all
   81 cells, with a cold and a warm cache.
2. Re-run `.venv\Scripts\python -m pytest tests -q`.
3. Confirm that checks 1-8 still hold, using the counts in CHECK_C-1.

Append round 3 to `docs/evidence/CHECK_C-1.md` with **PASS**, **FAIL** (name
the criterion and show a failing command) or **BLOCKED**. Do not fix what you
fail.

---

## Part B: DeepSeek, M-TFC-0 readiness and contracts (docs only; needs "M-TFC-0: go")

Start only after C-1 round 3 is PASS and D36 records "M-TFC-0: go".

Read these first, in this order:
1. `AGENTS.md`
2. `docs/05-operations/TOKEN_POLICY.md`
3. `docs/04-strategies/TREND_FAMILY_COMPARISON.md` (revision 2)
4. `docs/04-strategies/B3_TREND_CONTINUATION.md`
5. `docs/03-methodology/PROFESSIONAL_SOP_MAPPING.md` §4
6. decisions D30-D36

Deliverables:

| # | Deliverable | File | Must contain |
|---|---|---|---|
| 1 | B3 D0 readiness report | `docs/evidence/B3_D0_READINESS.md` | H1, H4 and funding coverage for BTCUSDT, read from `data/*_manifest.json` and the CSVs: first and last bar, row count, gaps longer than one bar with timestamps, duplicate timestamps. A small read-only script under `scripts/` may generate it. The output must be identical on two runs. |
| 2 | EMA pullback H4/H1 contract (draft) | `docs/04-strategies/B4_EMA_PULLBACK.md` | All fields of the hypothesis template (SOP §4); funnel stages with rejection reasons; cost floor against V0; one section on how it differs from the retired intraday `ema_pullback.py`. Status: draft, not run. |
| 3 | Stand-in outcome definition for rejected candidates | new section in `B3_TREND_CONTINUATION.md` | Fixed horizon (in H1 bars), the same stop geometry as the would-be trade, net R after `costs-v1`, MFE and MAE. Never counted as a trade. The censoring rule is stated. |
| 4 | Funnel event-table schema | `docs/03-methodology/FUNNEL_EVENT_SCHEMA.md` | One row per opportunity per stage. Fields: opportunity id, bar time, family, identity, stage, pass/fail, rejection reason code, stand-in outcome fields, data and cost-model ids. Includes an example row. |
| 5 | Trial-slot ledger fields (proposal) | section in `FUNNEL_EVENT_SCHEMA.md` | `family`, `slot`, `parent_id`, `mode` (exploratory/confirmatory), reservation time; how this follows D35 §5. **No change to `ledger.py` or `trials.jsonl`.** |
| 6 | Inputs for the OD-3 exposure audit | `docs/evidence/OD3_EXPOSURE_INPUTS.md` | For B1, B3 and B4: which datasets and periods have already been read in development, selection or grids, with evidence (ledger rows, reports, commits). Facts only; it proposes no protected period. |

Rules:
- **No code under `src/`.** No backtest. No ledger row. No change to `specs/`,
  gate thresholds or existing evidence.
- **The script for item 1** reads bar files only. It never runs a strategy.
- **Demo only:** no orders, no `.env` or keys, no MT5, no QuantConnect.
- **Every new doc** is linked from `docs/README.md` or a parent doc, so
  `check_docs.py` shows 0 orphans.
- **Do not commit.**

Report:
- files changed
- the full pytest summary
- the `check_docs.py` output
- anything left undone

Then stop.

### Codex: one round on M-TFC-0

Verify against the deliverables table above and D35:
- regenerate item 1 twice and diff the two outputs;
- confirm that no file under `src/`, `specs/` or `trials.jsonl` changed
  (`git diff --stat`);
- re-run pytest and `check_docs.py`.

Write `docs/evidence/CHECK_M-TFC-0.md` with PASS, FAIL (name the item) or
BLOCKED.
