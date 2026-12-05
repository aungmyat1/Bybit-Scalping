# Integration batches (from the 2026-12-03 structural review)

Status: **proposed.** Each card needs owner authority before a Maker starts.
"no" in ROADMAP's owner-decision column means no decision dependency; it is
not implementation authority.
Order-path cards (T-T1d, T-T1e) also need owner review, as ROADMAP already
states.

Source: an owner-supplied read-only structural review, checked against the
code on 2026-12-03. Decision: keep the current repository and fix integration
first. No large folder restructure. No new thresholds and no strategy trials
come in through cleanup.

## Review findings, checked

| Finding | Check | Evidence |
|---|---|---|
| B1 does not fit the generic runner | **Confirmed, and worse than stated.** `trend_following.scan` returns `(setup, reason)`. `runner.py:257` reads `result.decision` *outside* the `try` at line 248, so a B1 spec run through `operate.py` would raise `AttributeError` and stop the cycle, not record `BLOCKED`. `atr_value` is harmless: B1 absorbs it through `**_ignored`. | `operate.py:76,156`, `trend_following.py:133-169`, `runner.py:248-257` |
| Submit allows `journal=None` | Confirmed as a planned card | ROADMAP `T-T1c-journal-required` |
| Concurrent duplicate submission; order accepted before it is journalled | Confirmed as planned cards (owner review) | ROADMAP `T-T1d`, `T-T1e` |
| Roadmap says the scheduler is open/planned while code exists | Confirmed: `schedule.py`, `scripts/refresh_bars.py`, `scripts/register_b1_schedule.ps1` exist. Operational qualification is still unproven. | ROADMAP lines 50, 91 |
| Latest Checker failure | Actual-grid trade parity, C-1 criterion 9 (48/81 cells); older cache failures are superseded. Maker repair `9276d2d` awaits round 3 | [CHECK_C-1.md](../../evidence/CHECK_C-1.md) |
| No CI under `.github/` | Confirmed | — |

## Batch 1: correctness (P0)

| Card | Change | Acceptance | Authority |
|---|---|---|---|
| **T-I1-b1-adapter** | Add an explicit adapter in `operate.py` that wraps `trend_following.scan` and returns the runner's result type (`decision`, `setup`, reason code). Map `None` + reason to `NO_SETUP` with the reason text kept. | End-to-end test: a B1 spec through `Runner.run_cycle` on fixture bars records `NO_SETUP` and `TICKET` correctly. A contract test checks that every registered strategy returns the runner type. A strategy returning the wrong type becomes `BLOCKED` with a `SPEC_MISMATCH` fault and never crashes. B1 signal rules are unchanged (same setups as `backtest_trend` on the fixtures). | done: **D38**, Codex PASS round 4 ([T-I1_PROMPT.md](T-I1_PROMPT.md)) |
| T-T1c-journal-required | `submit()` refuses `journal=None` before any exchange call | Test with a fake transport: zero calls when the journal is absent | needs owner go |
| T-T1d-concurrent | Atomic reservation before the POST | Two concurrent submissions of one plan → exactly one reaches the transport | owner review (order path) |
| T-T1e-crash-window | Reconcile on start, or reserve before the POST | Simulated crash between acceptance and journal → detected on restart, no duplicate | owner review (order path) |

C-1 rework 3 (already authorized, D31) runs alongside, from
[DEEPSEEK_SOP_IMPLEMENT_PROMPT.md](DEEPSEEK_SOP_IMPLEMENT_PROMPT.md) Part A.

## Batch 1b: accounting and cost follow-up (from audit M-EDGE-SOP-OPT-01)

| Card | Change | Authority |
|---|---|---|
| T-I7-accounting-inventory | Classify every evaluation entry point. Known bypasses: `_choose_cell()` evaluates 27 cells per train window without ledger rows; walk-forward CLI has no accounting hook; baseline/scalping scripts expose `--no-ledger`. Every evaluation is counted or explicitly labelled non-trial. | needs owner go |
| T-I8-v2-caller-stress | `backtest_trend.py` passes unstressed mean/bootstrap into V2; the gate validates but does not apply its 1.5× cost multiplier. Fix the caller; thresholds unchanged. Also record that B1 results omit funding. | needs owner go |
| T-I9-dataset-identity | B1 baseline quotes 13,999 BTC H4 bars; the manifest now records 14,008. Pin the dataset hash for every quoted result. | done: M-DATA-01A, Codex PASS (D37) |

## Batch 2: evidence (P1)

| Card | Change |
|---|---|
| T-I2-run-manifest | One manifest per evaluated run: code revision, spec/data/cost hashes, trial id, evaluation window, output hashes. It extends the existing manifests and does not replace them. |
| T-I3-status-single-source | STATUS.md stays the one generated status record. ROADMAP rows that disagree with the code (e.g. scheduler) are corrected with evidence links. |

## Batch 3: operations (P1, part of P7)

| Card | Change |
|---|---|
| T-I4-bar-coverage | Qualify refresh → closed-bar scan → decision log → alert, including stale data, a missed bar and restart. Evidence: every expected closed bar has exactly one decision row. |

## Batch 4: maintenance (P2)

| Card | Change |
|---|---|
| T-I5-ci | GitHub Actions without credentials: pytest + `check_docs.py`; no secrets, no network calls to Bybit. |
| T-I6-boundaries | Dependency-boundary tests: strategy modules never import order-path modules; research runs without credentials. Modules are split only when a scoped card needs it. |

Logical boundaries to grow into, without a mass move: domain, strategies,
research, execution, adapters, operations, reporting.

Full read-only audit prompt: [AUDIT_M-EDGE-SOP-OPT-01_PROMPT.md](AUDIT_M-EDGE-SOP-OPT-01_PROMPT.md).

Data foundation planning: [M-DATA-01_PROMPT.md](M-DATA-01_PROMPT.md) (planning only; 01A-01E need separate approval).
