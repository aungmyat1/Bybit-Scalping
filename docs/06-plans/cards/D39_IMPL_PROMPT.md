# D39-IMPL: set OD-b/OD-c values and seal the OD-3 population (card and prompts)

**Authority:** D39 (2026-12-05), owner "go D39 impl".
**Roles:** a local Maker with shell access; Codex is Checker.
**Urgency:** the cut-off is **2026-12-07 00:00 UTC**. The stored data ends
around 2026-12-01, so nothing sealed is on disk yet. The next
`refresh_bars` run after the cut-off will store sealed bars, so this card
should land before that run. The owner should not run a refresh until it
passes.

## What the code must do

1. **OD-b and OD-c config.** In the FD-1a stage config, set
   `n_definition = "trades"`, `sample_floor = 30`, and all three
   `descriptive_metrics` flags to true. This is a new config version
   (`stage-config-v2`); v1 stays unchanged for reproducibility. The metrics
   are descriptive output only. The existing test that `gates.py` never
   reads them stays, and labels and ranks must not depend on them.
2. **Seal (OD-3).** One module holds the cut-off,
   `SEAL_CUTOFF_UTC = 2026-12-07T00:00:00Z`, and the sealed set (BTC, ETH,
   SOL USDT linear; H4 and H1). Development and selection code must never
   receive a sealed bar:
   - a research loader returns only bars that open before the cut-off, and
     reports how many it withheld;
   - a guard refuses any bar sequence that contains a sealed bar, failing
     closed in the funnel stages and the B1 research scripts;
   - only an explicit verification entry point (a T-X9 placeholder) may
     read sealed bars. It needs a named argument, and it records a ledger
     note of the read. Build the hook only; there is no verification run.
   Reconcile with the existing `edgelab/holdout.py` and `edgelab/guard.py`
   rather than duplicating them.
3. **Coverage.** Every research script that reads bar CSVs goes through the
   research loader. A static test lists each bar-CSV reader under
   `scripts/` and fails if one bypasses the loader, apart from an explicit
   allowlist with a stated reason per entry (for example fetch_bars,
   refresh_bars, verify_data and the operate path).
4. **Seal evidence.** On each `refresh_bars` run, append one record to
   `docs/evidence/SEAL_LEDGER.jsonl`, append-only and never rewritten:
   the cut-off, the symbol and interval, the manifest `csv_sha256` and
   `dataset_identity` (01A), the row counts before and after the cut-off,
   and the UTC time. A `verify_seal` check recomputes the latest record
   from the files and reports any mismatch. It is detection only.
5. **The D32 purge gap.** Record the purge width at the cut-off as a named
   constant, and make the research loader also withhold that gap. Use the
   existing T-V1 purge definition if one exists; otherwise make it a
   config value set to the largest lookback in use (B1's 200-bar EMA), and
   say so in the report.

---

## Prompt 1: Maker

```
You are the Maker for D39-IMPL in D:\Bybit Scalping (create branch
d39-impl from master). Read AGENTS.md, D39 in docs/01-charter/DECISIONS.md,
docs/06-plans/OD_B_C_3_PROPOSAL.md and
docs/06-plans/cards/D39_IMPL_PROMPT.md ("What the code must do", items
1-5). Build exactly that.

Rules:
- Demo only. Never arm, confirm, submit or place anything. Never read .env
  or keys. No network. Do not run fetch_bars.py or refresh_bars.py against
  the exchange, and do not change anything under data/.
- Do not edit specs/, gate thresholds, existing rows of
  docs/evidence/trials.jsonl, or stage_config_v1.json.
- Do not change strategy signal rules or the order path.
- Do not commit. Report test output exactly as printed. Do not call your
  work passed.

Tests (synthetic fixtures; reading real files read-only is allowed where
stated):
- config v2 loads with trades/30/metrics on; v1 is unchanged; with v2 a
  cell at n=29 is INSUFFICIENT_SAMPLE and at n=30 can be GOOD;
- PF/WFE/MC appear in descriptive output and never change a label or rank;
- the loader withholds bars at or after the cut-off, plus the purge gap,
  and reports the count; the guard refuses a sequence that contains a
  sealed bar; a bar at 2026-12-06T20:00Z (H4) passes and one at
  2026-12-07T00:00Z is refused;
- the verification hook refuses without its named argument;
- the static coverage test fails on a synthetic script that reads a bar
  CSV directly;
- a refresh on fixtures appends exactly one seal record; verify_seal
  detects a tampered record and a changed CSV;
- the current real data: the loader withholds 0 bars today (read-only).

Run:
  .venv\Scripts\python.exe -m pytest tests -q
  .venv\Scripts\python.exe scripts\check_docs.py

Report, saved as a file outside the repo, path given: start and end
git rev-parse HEAD and git status --short; files changed and why; tests
mapped to items 1-5; full output of both commands; trials.jsonl SHA-256
at start and end; the purge-gap value and its source; the allowlist with
its reasons. End with "READY FOR CHECK" and "This is not a PASS."
```

---

## Prompt 2: Codex (Checker)

```
You are the Checker for D39-IMPL. Verify from the repository, not the
Maker's report. Read the Maker report in full first: <PATH>
(expected SHA-256 <HASH>)

Rules: no fixes, no commits, no writes to the repository (return your
report in the reply). Scratch in a temp directory, deleted at the end (if
refused, say so and give the path). No network, MT5, arming or
submitting. Record HEAD, `git status --short` and the trials.jsonl
SHA-256 at the start and the end. Do not regenerate docs/STATUS.md.

Binding: D39, docs/06-plans/OD_B_C_3_PROPOSAL.md and
docs/06-plans/cards/D39_IMPL_PROMPT.md.

| # | Criterion |
|---|---|
| D-01 | Full suite and docs check pass; output as printed |
| D-02 | Scope: no change to data/, specs/, gates, existing trials.jsonl rows, stage_config_v1.json, strategy rules or the order path |
| D-03 | Config v2 is trades / 30 / metrics on; the floor boundary (29 vs 30) behaves as specified |
| D-04 | PF/WFE/MC are descriptive only: gates.py does not read them, and labels and ranks are unchanged when they are toggled |
| D-05 | The cut-off is 2026-12-07T00:00Z, in one place; the loader withholds sealed bars and the purge gap; the guard refuses sealed bars in the funnel and the B1 research paths |
| D-06 | Coverage: no research script reads bar CSVs outside the loader, except allowlisted entries with reasons; probe with your own bypassing script |
| D-07 | Only the named verification hook can read sealed bars; nothing runs verification |
| D-08 | The seal ledger is append-only; a refresh on fixtures writes one record with the fields listed; verify_seal detects tampering and a changed CSV |
| D-09 | The Maker did not self-PASS or commit |

Return PASS, FAIL (criterion and defect) or BLOCKED per criterion, with
commands and outputs. PASS accepts D39-IMPL only. It authorizes no
refresh, no FD-1b run and no verification.
```

Checker results go in `docs/evidence/CHECK_D39_IMPL.md`. The planner
creates that file when the first verdict arrives.
