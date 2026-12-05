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
5. **The D32 purge gap (amended by D40).** T-V1 places the gap on the
   verification side. Development keeps every bar before the cut-off.
   The verification hook requires an explicit embargo and refuses one
   shorter than the longest development holding time (B1: 337 H4 bars,
   measured over the full grid). The operational forward scan is exempt
   (D40); a test checks that its outputs never feed research.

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
Maker's report. Read the Maker report in full first:
C:\Users\aungp\AppData\Local\Temp\claude\s\888776688290\scratchpad\D39_IMPL_MAKER_REPORT.md
(expected SHA-256 b3d429ab7ff174da34488f01a18e712426913c41881f8fac15a1e1c2943321a2)
The Maker is Claude Code (owner instruction). The work is uncommitted on
branch d39-impl. The report discloses three deviations; judge each
against T-V1 and D39 and say whether it is acceptable.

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

Checker results go in [CHECK_D39_IMPL.md](../../evidence/CHECK_D39_IMPL.md).

---

## Prompt 3: Codex (Checker), round 2

```
You are the Checker for D39-IMPL, round 2. Verify from the repository,
not the Maker's report. Read the Maker report in full first:
C:\Users\aungp\AppData\Local\Temp\claude\s\888776688290\scratchpad\D39_IMPL_MAKER_REPORT_R2.md
(expected SHA-256 b6950b7b54015f7a3a7e63127790edc2b3365c426bd6999b4f253c2a0fa4d4a4)

Rules and criteria: Prompt 2 in this card (D-01 to D-09). Round 1
(docs/evidence/CHECK_D39_IMPL.md) failed D-04, D-05, D-06 and D-07.
Since then the owner decided D40 (docs/01-charter/DECISIONS.md):
- the purge is the T-V1 verification-side embargo, with a minimum equal
  to the measured longest development holding time and no development-side gap;
- the operational forward scan b1_signal_scan.py is exempt, and its
  outputs must never feed research.
Judge D-05 and D-07 against D39 as amended by D40, and card item 5 as
reworded. Re-run your round-1 probes (unused-loader, dynamic path, B1
simulate_cell, funnel cache hit). Check that the 337-bar measurement
reproduces from the stated command.

No writes to the repository; return the report in your reply. Do not
regenerate docs/STATUS.md. Return PASS, FAIL (criterion and defect) or
BLOCKED per criterion, with commands and outputs. PASS accepts D39-IMPL
only; it authorizes no refresh, no FD-1b run and no verification.
```

---

## Prompt 4: Codex (Checker), round 3 (D-06 only)

```
You are the Checker for D39-IMPL, round 3. Round 2
(docs/evidence/CHECK_D39_IMPL.md) passed every criterion except D-06.
Same rules as Prompt 2; no writes to the repository; report in your reply.

Maker change (Claude), confined to tests/test_d39_seal.py:
- `_bypasses` now flags any mention of a reader name, not only a call:
  an ImportFrom of one (aliased or not), an Attribute or Name equal to one,
  or a string constant equal to one (getattr).
- `test_the_coverage_check_catches_bypassing_scripts` gains four cases:
  your round-2 aliased reader, `import csv as c`, a rebound
  `f = csv.DictReader`, and `getattr(csv, 'reader')`.
Maker run: 1756 passed in 283.78s; docs check 0 broken, 0 orphan.

Judge D-06 only: re-run your aliased probe against the repository's
_bypasses, try at least one further evasion of your own, and confirm
test_every_csv_reader_is_allowlisted still passes. Confirm that nothing
outside tests/test_d39_seal.py changed since round 2, apart from the
planner's additions to CHECK_D39_IMPL.md and this card. Run the full suite
in the real working tree, not in a copy. Return PASS, FAIL or BLOCKED.
PASS accepts D39-IMPL only; it authorizes no refresh, no FD-1b run and no
verification.
```

---

## Prompt 5: Codex (Checker), round 4 (D-06 only)

```
You are the Checker for D39-IMPL, round 4. Round 3
(docs/evidence/CHECK_D39_IMPL.md) failed D-06 only: a computed attribute
name (getattr(csv, 'Dict' + 'Reader')) escaped _bypasses. Same rules as
Prompt 2; no writes to the repository; report in your reply.

Maker change (Claude), confined to tests/test_d39_seal.py:
- _bypasses now also flags reaching a reader module at all: any import
  of csv, pandas or numpy (plain, aliased or from-import), and any call
  to __import__ or import_module. The name checks from round 3 stay.
- Three cases added: your round-3 computed getattr, __import__('c'+'sv'),
  importlib.import_module(x).
- ALLOWLIST gains fetch_bars.py and fetch_funding.py (csv.writer only)
  and rule_harness.py (import_module for strategy modules; bars come
  from the sealed calibrate_opening_range loader). Check each reason
  against the file.
Maker run: 1756 passed in 277.44s; docs check 0 broken, 0 orphan.

The detector is a static tripwire; it does not claim to stop deliberate
obfuscation such as exec of an encoded string. Judge D-06 as "any
ordinary way a script under scripts/ can parse a bar CSV is caught or
allowlisted with a true reason". Re-run your round-3 probe and try at
least one further ordinary evasion. Confirm scope with
`git diff --stat` and `git status --short` against round 3: only
tests/test_d39_seal.py, CHECK_D39_IMPL.md and this card changed. Run the
full suite in the real working tree. Return PASS, FAIL or BLOCKED. PASS
accepts D39-IMPL only; it authorizes no refresh, no FD-1b run and no
verification.
```

---

## Prompt 6: Codex (Checker), round 5 (D-06 only)

```
You are the Checker for D39-IMPL, round 5. Round 4
(docs/evidence/CHECK_D39_IMPL.md) failed D-06 only: an aliased
import_module and a hand-written open()+split(',') parser escaped
_bypasses. Same rules as Prompt 2; no writes to the repository; report
in your reply.

Maker change (Claude), confined to tests/test_d39_seal.py. Hand parsing
cannot be caught by any list of parser names, so the rule changed:
- A script under scripts/ that reads any file, or loads code dynamically,
  must be on ALLOWLIST with a true reason. _bypasses flags: any call to,
  bare reference to, or import of open/read_text/read_bytes/fdopen/
  readlines; any x.open(...) call; any reference to __import__,
  import_module, exec, eval or compile; any import of csv, pandas,
  numpy, importlib, io, mmap, codecs, fileinput, runpy or pickle; plus the
  earlier reader-name checks. An uncalled attribute such as bar.open is
  not a read (test added).
- New cases: your two round-4 probes, Path.open, Path.read_text, exec.
- ALLOWLIST gains 12 scripts with reasons. Check each reason against the
  file, above all that the five research scripts get bars only through
  stop_distribution.load_bars or load_bars_cached.
Maker run: 1757 passed in 319.82s; docs check 0 broken, 0 orphan.

Judge D-06 as "any ordinary way a script under scripts/ can read a bar
file is caught or allowlisted with a true reason". Re-run your round-4
probes and try one further ordinary evasion. Scope: there is no
round-to-round snapshot, so judge scope as D-02 does, from the full
`git diff HEAD` and `git status --short`. Run the full suite in the real
working tree. Return PASS, FAIL or BLOCKED. PASS accepts D39-IMPL only;
it authorizes no refresh, no FD-1b run and no verification.
```

---

## Prompt 7: Codex (Checker), round 6 (D-06 only)

```
You are the Checker for D39-IMPL, round 6. Round 5
(docs/evidence/CHECK_D39_IMPL.md) failed D-06 only: `read_file =
Path.open` escaped _bypasses. Same rules as Prompt 2; no writes to the
repository; report in your reply.

Maker change (Claude), confined to tests/test_d39_seal.py. Five rounds
show any static detector can be evaded by an ordinary alias, so coverage
no longer rests on detection:
- New binding test test_every_script_is_classified: every
  scripts/*.py must be in ALLOWLIST with a reviewed reason, whatever it
  contains. A new script fails until it is read and classified.
  _bypasses stays as an extra tripwire.
- ALLOWLIST gains the 11 remaining scripts, so it lists all of scripts/.
- test_the_inventory_catches_an_evasion_the_detector_misses records your
  round-5 probe as invisible to _bypasses but unlisted.
Maker run: 1759 passed in 386.14s; docs check 0 broken, 0 orphan.

Judge D-06 as: every script under scripts/ is classified, each reason is
true for the file (check the 11 new ones: does any read a sealed H4/H1
bar file other than through stop_distribution.load_bars or
load_bars_cached?), and adding an unlisted script fails the suite (try
it in a temporary copy or by reasoning from the test). Scope from the
full `git diff HEAD` and `git status --short`, as D-02. Run the full
suite in the real working tree. Return PASS, FAIL or BLOCKED. PASS
accepts D39-IMPL only; it authorizes no refresh, no FD-1b run and no
verification.
```
