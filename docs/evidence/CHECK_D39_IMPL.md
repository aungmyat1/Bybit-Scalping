# CHECK D39-IMPL

Card: [D39_IMPL_PROMPT.md](../06-plans/cards/D39_IMPL_PROMPT.md). Authority: D39.
Maker: Claude Code (owner instruction). Checker: Codex.

## Round 1 (Codex, 2026-12-05, HEAD `ca8f19f` + working tree): FAIL (D-04, D-05, D-06, D-07)

Maker report SHA-256 `b3d429ab…21a2`. Full suite: 1750 passed, 1 skipped
(on the Checker's temp copy). Docs check: 0/0. D-01, D-02, D-03, D-08 and
D-09 pass. trials.jsonl is unchanged (`ae301c39…b8c2`).

| # | Defect |
|---|---|
| D-04 | `descriptive.describe` has no production caller; the funnel reports (`scripts/funnel_stages.py:371`) carry no metrics. Deferral to FD-1b judged unacceptable |
| D-05 | `DEVELOPMENT_PURGE_BARS = 0` withholds no gap (the card asked for one); `embargo_bars` is any non-negative int, not tied to the longest development holding time. B1 `simulate_cell` accepts sealed input. The funnel cache-hit path bypasses `refuse_sealed` |
| D-06 | Static coverage passes a script that imports the loader but reads the CSV directly, and misses a reader whose path is an argument |
| D-07 | `b1_signal_scan.py:289` reads H4 bars directly via `CsvBarSource`, so verification is not the only path that can read sealed bars |

Deviation rulings: 1 (zero development purge) unacceptable; 2 (seal scope)
acceptable; 3 (metrics deferred) unacceptable.

Scratch cleanup refused by policy:
`%TEMP%\d39-check-b093bf295c3541cc8a30c70804ca66ea`,
`%TEMP%\pytest-of-aungp\pytest-1268`.

## Round 2 (Codex, 2026-12-05, HEAD `ca8f19f` + working tree): FAIL (D-06)

Maker report hash matched (`b6950b7b...a4d4a4`). D-01 to D-05 and D-07 to
D-09 pass. D-05 and D-07 were judged under D40. All four round-1 probes now
pass (unused loader, dynamic path, `simulate_cell`, funnel cache hit). The
337-bar holding measurement (SOLUSDT 40/30/150, 2022-04-25) reproduces.
Suite in Codex's temporary copy: 14 failures from files missing in that copy
(the MT5 source and `.gitattributes`). They pass when rerun with those files
(49 and 1). The replay test was skipped (no git history) and passes with
`GIT_DIR` set. Docs check: 0 broken. trials.jsonl unchanged.

| # | Defect |
|---|---|
| D-06 | `_bypasses` (tests/test_d39_seal.py) matches call names only, so `from csv import DictReader as read_rows` goes undetected. No existing script does this |

Scratch cleanup refused by policy:
`%TEMP%\d39-r2-e2432127fc274625adf0c82187be3217`, `%TEMP%\d39-r2-current.txt`.

## Round 3 (Codex, 2026-12-05, HEAD `ca8f19f` + working tree): FAIL (D-06)

The aliased import from round 2 is now detected. A computed name still
escapes: `getattr(csv, 'Dict' + 'Reader')`. Suite in the real working tree:
1756 passed in 267.82s. Allowlist test passes. Docs check: 0 broken.
trials.jsonl unchanged. Codex's snapshot comparison found only the permitted
files changed. Eight files had no counterpart in its snapshot, so it could
not confirm the full scope.

## Round 4 (Codex, 2026-12-05, HEAD `ca8f19f` + working tree): FAIL (D-06)

The round-3 probe is now detected. Two ordinary evasions still escape:
`from importlib import import_module as load_module`, and `open(path)`
followed by a hand-written `split(',')`. The three new allowlist reasons
match their files. Suite in the real working tree: 1756 passed in 263.26s.
Docs check: 0 broken. trials.jsonl unchanged. Scope compared with round 3:
BLOCKED, because there was no round-3 snapshot to compare against.

## Round 5 (Codex, 2026-12-05, HEAD `ca8f19f` + working tree): FAIL (D-06)

Both round-4 probes are now detected. A bound alias escapes:
`read_file = Path.open`. D-01 and D-02 pass. The 12 new allowlist reasons
are valid: all five research scripts get their bars through `load_bars` or
`load_bars_cached`. Suite in the real working tree: 1757 passed in 269.95s.
Docs check: 0 broken. trials.jsonl unchanged.

Scratch cleanup refused by policy: `%TEMP%\pytest-of-aungp\pytest-1280`.

## Round 6 (Codex, 2026-12-05, HEAD `ca8f19f` + working tree): PASS

D-06 meets the inventory criterion. All 35 scripts are classified; none is
missing or stale. The 11 new reasons match their files. An unlisted script
makes `test_every_script_is_classified` fail with AssertionError. D-01 and
D-02 were rechecked and pass; the other criteria stand from earlier rounds.
Suite in the real working tree: 1759 passed in 303.13s. Docs check:
0 broken. trials.jsonl unchanged (`ae301c39...b8c2`). This PASS accepts
D39-IMPL only; it authorizes no refresh, no FD-1b run and no verification.

Scratch cleanup refused by policy: `%TEMP%\pytest-of-aungp\pytest-1282`.
