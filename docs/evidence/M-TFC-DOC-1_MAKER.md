# M-TFC-DOC-1 Maker handoff

Mission: governed trend-family documentation correction (rounds 1 and 2).
Documentation only. Card: [M-TFC-DOC-1.md](../06-plans/cards/M-TFC-DOC-1.md).
Date: 2026-12-03. Role: Maker. This is **not** a Checker verdict and grants no
research, campaign, gate or trading authority.

Maker work for the Checker, not a PASS.

## 1. Authority

| Source | What it authorizes |
|---|---|
| Owner task instruction for M-TFC-DOC-1 (round 1, Phase 2 allowlist, R1–R8) | the scoped documentation edits in the seven-path allowlist |
| Owner task instruction for M-TFC-DOC-1-R1 (round 2, F1–F7, same allowlist) | the narrow documentation corrections recorded here |
| D31 | which work items exist and are scoped (C-1, DS-1, OD-3 audit, DS-2 tooling); no campaign, evaluation or implementation |
| D35 | planning-only acceptance of this comparison, 8/8/8 slot plan, and drafting of the EMA pullback contract only |

D31 and D35 are the governing constraints. They are **not** by themselves blanket
authority for documentation corrections; the two owner task instructions are the
authority for the edits. No instruction in this list grants research, evaluation,
gate, promotion or trading authority.

## 2. Starting state

| Item | Value |
|---|---|
| Branch | `master` |
| HEAD | `9276d2dcb190c686d7c6877485348691f737a054` |
| Baseline named in both instructions | `9276d2d` — identical to HEAD |
| Working tree at round 1 start | clean |
| Working tree at round 2 start | five modified + two untracked documentation files: the round-1 batch, preserved |
| Branch switch / pull / merge / rebase / reset / stash | none performed |

Round 2 did not restart the mission. The round-1 working-tree changes were kept
and corrected in place.

Budget statement (token policy rule 9): one Maker rework run in round 2, followed
by a separate independent Checker review. No full test suite, no ledger probe, no
cost probe, no strategy script.

## 3. Execution history — what was actually run

### Round 1 (original batch)

| Command class | What ran | Why it matters |
|---|---|---|
| Documentation check | `.venv\Scripts\python.exe scripts\check_docs.py`, three times | one early run failed with a broken link to the handoff that did not yet exist; the later runs passed |
| Git inspection | `git rev-parse`, `git status`, `git log`, `git show --stat`, `git diff --name-only` | baseline and scope evidence |
| **Read-only Ledger probe** | `.venv\Scripts\python.exe -c "... Ledger('docs/evidence/trials.jsonl') ... print(...)"` | printed row, identity, trend, Sharpe and unproven-key counts. **This departed from the original instruction: it refreshed current totals, which round 1 then put into `TRIAL_LEDGER.md`.** Round 2 removes those totals. |
| **Read-only `round_trip_cost()` probe** | `.venv\Scripts\python.exe -c "... round_trip_cost(True,True) ..."` | printed 0.0008 / 0.00195 / 0.0031. The documented cost figures come from the source constants in `costs.py`, not from this probe |
| Text search | `Get-ChildItem`, `Select-String`, `Get-Content -Tail` | locating sections and checking wording |

The round-1 handoff described `check_docs.py` and shell inspection as "the only
execution". That was inaccurate: the two probes above also ran. They are recorded
here rather than omitted.

No probe in either round wrote to the ledger, the provenance file, a spec, a
source file or an evidence report. Both were read-only. Neither is authorized by
the round-2 instruction, which is why round 2 runs none.

### Round 2 (this rework)

| Command class | What ran |
|---|---|
| Git inspection | `git rev-parse HEAD`, `git status --short`, `git diff --name-only`, `git diff --stat <baseline> -- <protected paths>` |
| Documentation check | `.venv\Scripts\python.exe scripts\check_docs.py` |
| File removal | `Remove-Item` on this handoff before rewriting it, because the create tool refuses to overwrite |
| Text search | `Select-String`, `view` |

No `Ledger` import, no `round_trip_cost()` call, no `gates` import, no script
under `scripts/`, no `pytest`, no backtest, grid, parity replay, MT5 launch, order
action or network call.

## 4. Correction matrix (round 2, F1–F7)

| # | Correction | File / section |
|---|---|---|
| F1 | §9 replaced: the file-writing deliverable table is gone. §9 now states what M-TFC-0 may and may not do, lists its six outputs as **report sections** with no repository mutation, and moves all document-writing deliverables into a separately labelled "Future documentation scope" table that records D35's narrow EMA-contract authority and marks the other five as not authorized | `TREND_FAMILY_COMPARISON.md` §9 |
| F2 | Adaptation table and both Funnel tables rewritten in place: per-row contract status, F0 split into optional preliminary screening (F0a) and definitive admission (F0b) placed after F6, F7 explicitly not the `costs-v1` fill model, entry/stop/trigger/fill/gap marked unresolved, aggregate V0 kept separate, widen-stop prohibition kept, M5 categorical wording replaced, H4 scalping result no longer implies B3 feasibility | `B3_TREND_CONTINUATION.md` Adaptation, Funnel stages, §1c |
| F3 | Synthetic "well inside any plausible sampling error" claim removed and replaced with the statement that no sampling model or suitable data exists, so neither significance nor negligibility can be asserted. Multiplication checks added. M5 claim replaced by an explicitly conditional inference whose condition was not established; M5 unmeasured retained; H4 0.120R attributed to the retired scalping experiment; retirement preserved; 2.07/0.53 corrected to ≈2.0667/≈0.5333 | `TREND_FAMILY_COMPARISON.md` §2, §3 |
| F4 | B3 §3 rewritten: OD-3 is complete with verdict `NO_PROTECTED_VERIFICATION_POPULATION_ESTABLISHED`; proposed partitions are source-plan proposals, not admitted populations; H4 exposure not extended to H1; `UNKNOWN != UNSEEN`; refreshed bytes do not restore unseen status; D16 not inherited; next work is population establishment then a separate OD-5 decision. B3 §8 split into report-only inspection and separately scoped drafting; document editing no longer called read-only; "list inputs the audit needs" replaced by follow-up on recorded unresolved requirements | `B3_TREND_CONTINUATION.md` §3, §8 |
| F5 | `cost_model_version` row states `spec_sha256` is also in the content identity; both formulas verified against code and stated; counting stated as `identity_of()` with explicit provenance and no inferred alias; all round-1 probe totals removed from the product document with a note saying why; unproven identities described as retaining a separate identity with an **unknown** relationship to later content rows; row-vs-identity, identity-vs-sample, `append()`-vs-caller suppression, missing Sharpe and reader dedup preserved; Sharpe completeness stated per reconciled identity with an observed finite value | `TRIAL_LEDGER.md` field table, Identity and counting, Reader deduplication, How scripts record trials |
| F6 | §5 now opens with reservation-time consumption; abandoned/blocked reservations keep their slot; the universal "slots can exceed identities and never the reverse" sentence is deleted and replaced by the scoped invariant that an evaluated child in the reservation-controlled workflow must link to a prior reservation, with totals comparable only at matching scope; replay keeps its original reservation and identity; parent baselines consume no child slot but stay in the search history; descriptive diagnostics consume nothing only when they create no evaluated variant; registry restated as proposal; four concepts restated as separate and none implying PASS; `trial_count()` described as distinct reconciled identities | `TREND_FAMILY_COMPARISON.md` §5, §5a |
| F7 | This handoff rewritten: authority table added, round-1 probes disclosed, refreshed totals acknowledged as a departure and removed, `git diff --name-only` limitation and `git status --short` requirement stated, byte-level limits stated, earlier broken-link failure preserved, round-2 output appended, disposition and closing line exact. Card updated with authority, rework history and the F-table | this handoff; `M-TFC-DOC-1.md` |

F7 also required the card to record the rework before substantive edits. The card
was updated first; the first product-document edit followed it.

## 5. Changed-path inventory (tracked and untracked)

### 5a. At round-2 start (state handed to me)

Source: `git status --short` (which includes untracked files) plus
`git diff --name-only` (which does not).

```
 M docs/03-methodology/TRIAL_LEDGER.md
 M docs/04-strategies/B1_TREND.md
 M docs/04-strategies/B3_TREND_CONTINUATION.md
 M docs/04-strategies/TREND_FAMILY_COMPARISON.md
 M docs/06-plans/cards/EDGE_DEV_CARDS.md
?? docs/06-plans/cards/M-TFC-DOC-1.md
?? docs/evidence/M-TFC-DOC-1_MAKER.md
```

Seven paths, all allowlisted. `git diff --name-only` alone shows only the five
tracked modifications; the two untracked files are the card and this handoff.
Nothing outside the allowlist is modified or added.

### 5b. At final verification — an owner commit appeared

Between my round-2 edits and the final verification, HEAD moved from `9276d2d` to
`54a1ac3b648b9dd11581075f3c1bebf55fa1c116`:

```
54a1ac3 Update EDGE_DEV_CARDS and add M-TFC-DOC-1 documentation corrections
author and committer: aungmyat1 <aung.pro1@gmail.com>
Thu Dec 3 22:00:24 2026 +0630
```

**I did not run `git commit`, and no commit is authorized by either task
instruction.** The commit was created externally by the repository owner while
this rework was in progress. It is recorded here because it changes the state of
the batch, not because this mission endorsed it.

Verification of that commit (`git show --name-only --format="" 54a1ac3`):

```
docs/03-methodology/TRIAL_LEDGER.md
docs/04-strategies/B1_TREND.md
docs/04-strategies/B3_TREND_CONTINUATION.md
docs/04-strategies/TREND_FAMILY_COMPARISON.md
docs/06-plans/cards/EDGE_DEV_CARDS.md
docs/06-plans/cards/M-TFC-DOC-1.md
docs/evidence/M-TFC-DOC-1_MAKER.md
```

Exactly the seven allowlisted paths, nothing else. `git status --porcelain` is
empty after it, so the committed tree equals the worked tree.

Consequence for the Checker: the `git status --short` inventory in §5a is the
round-2 **start** state and no longer describes the working tree. The authoritative
changed-path check is now `git diff --name-only 9276d2d 54a1ac3`, which returns the
seven paths above.

### 5c. Post-commit state at final verification

This handoff was corrected after the owner commit, because the commit made §5a and
§6 stale. The only file differing from HEAD is this handoff:

```
 M docs/evidence/M-TFC-DOC-1_MAKER.md
```

`git diff --name-only 9276d2d 54a1ac3` returns the seven allowlisted paths and
`git status --porcelain` returns one modified allowlisted path. No path outside the
allowlist is touched in either view.

Round-2 edits touched `TREND_FAMILY_COMPARISON.md`, `B3_TREND_CONTINUATION.md`,
`TRIAL_LEDGER.md`, `M-TFC-DOC-1.md` and this handoff. `B1_TREND.md` and
`EDGE_DEV_CARDS.md` were left as submitted in round 1; their changes passed review
and F2–F6 did not require touching them.

## 6. Protected-path check and its limits

Command: `git diff --stat 9276d2d -- <protected paths>` covering
`docs/01-charter`, `SCALPING_CLOSURE.md`, `OD3_EXPOSURE_AUDIT.md`,
`trials.jsonl`, `trial_provenance.jsonl`, `src`, `scripts`, `tests`, `specs`.
Result: empty output, exit 0. Re-run for the committed range
`git diff --stat 9276d2d 54a1ac3 -- <same paths>`: also empty, exit 0.

**Limits, stated plainly:**

- It compares commits with Git, so it shows no *tracked* change to those paths
  relative to the named baseline.
- It does **not** prove byte-identity. No byte-level comparison (working-file hash
  versus blob hash) was performed.
- It does not detect untracked additions under those paths. That case was checked
  with `git status --porcelain`, which was empty at final verification.
- It says nothing about Git-ignored files.

## 7. Validation

| Command | Output | Exit |
|---|---|---|
| round 1, `check_docs.py` before the handoff existed | `BROKEN docs\06-plans\cards\M-TFC-DOC-1.md: ../../evidence/M-TFC-DOC-1_MAKER.md` / `1 broken link(s), 0 orphan document(s)` | 1 |
| round 1, after the handoff | `0 broken link(s), 0 orphan document(s)` | 0 |
| round 2, after F1–F6, before the handoff rewrite | `ORPHAN docs\06-plans\cards\M-TFC-DOC-1.md`, `ORPHAN docs\evidence\M-TFC-DOC-1_MAKER.md`, `0 broken link(s), 2 orphan document(s)` | 0 |
| round 2, after the handoff rewrite | `0 broken link(s), 2 orphan document(s)` — the §9 rewrite had dropped the inbound card link | 0 |
| round 2, final, after restoring that link | `0 broken link(s), 0 orphan document(s)` | 0 |

The intermediate orphan lines are recorded rather than hidden. The card and the
handoff are only reachable through §9 of the comparison; when the file-writing
table was replaced, the reference went with it. `check_docs.py` fails on orphans
only with `--orphans`, which was not used, so the run still exited 0 — but the
regression was real and was fixed, not explained away.

No test suite was run, per both instructions. A passing documentation check is not
evidence of strategy correctness and is not Checker acceptance.

### 7a. Final round-2 validation

```
$ .venv\Scripts\python.exe scripts\check_docs.py
0 broken link(s), 0 orphan document(s)
exit=0
```

An intermediate round-2 run reported two orphans (the card and this handoff)
because §9 had lost its inbound link when the file-writing table was replaced.
The link was restored and the final run is clean. No orphan is outstanding.

The round-1 failure (`1 broken link(s)`, exit 1) is preserved in §7 and is not
erased by this clean run.

## 8. Cross-section contradiction check

Targeted text searches were used, not the link check alone:

| Search | Purpose | Result |
|---|---|---|
| `Active campaign` | R1 false-authority language | no match |
| `as wide as` / `M5 is worse` | F3 universal timeframe claim | no match |
| `well inside any plausible sampling error` | F3 significance claim | no match |
| `feed into OD-3` / `audit must decide` / `list the inputs` | F4 audit-as-pending wording | no match |
| `costs-v1 fill model` / `next-bar entry` | F2 fill-simulator wording | no match |
| `and never the reverse` | F6 removed universal ordering | no match |
| `121` / `49 distinct` / `94` rows | F5 refreshed totals | no product-level totals remain |

## 9. Remaining unresolved contract decisions (unchanged)

1. Which function is authoritative for B3 definitive cost admission when the cost
   exactly equals the cap: `v0_feasibility` accepts it, `check_stop_viability`
   rejects it, `evaluate` admits it on the fee floor but can still reject it on the
   separate net-EV test.
2. The eight causal requirements in B3 §1d: closed-bar retest completion, causal H4
   swing availability, trigger timing, initial stop and buffer, entry order and
   reference price, fill assumptions, gap handling, cost recheck timing.
3. Whether the proposed child-slot registry is the accepted mechanism, and which
   owner decision authorizes it.
4. The EMA pullback contract does not exist; its conditional 8 slots have no
   definition.
5. Whether deflation should be filterable per family/dataset instead of per rule.

## 10. Unchanged blockers

| Blocker | State |
|---|---|
| C-1 independent recheck of Rework 3 | not performed; C-1 stands FAIL on criterion 9 |
| DS-1 handoff, then C-2 | C-2 BLOCKED |
| DS-2 handoff, then C-3 | C-3 BLOCKED |
| OD-3 protected verification population | `NO_PROTECTED_VERIFICATION_POPULATION_ESTABLISHED` |
| OD-5 | deferred |
| E01 / E02 | not authorized |
| SMC family / E05 | closed / excluded |

C-1's failure remains historical evidence. Rework 3 is Maker evidence awaiting
independent acceptance. C-2/C-3 were not re-run and were not closed.

## 11. Follow-up findings (outside the allowlist, not edited)

1. `docs/STATUS.md` was not regenerated. A docs-only mission does not advance a
   phase.
2. `CHECK_C-2.md` / `CHECK_C-3.md` close their command list by citing C-1 for the
   docs-check result. Cosmetic.
3. `GATES.md` V0 wording and the three boundary behaviours recorded in B3 §1c are
   still not reconciled in the gate documentation itself.
4. Nothing in the repository derives the ledger totals that round 1 put into
   `TRIAL_LEDGER.md`. If a generator emits such totals, its owner should decide
   whether that is permitted.
5. **Commit `54a1ac3` was created outside this mission.** It is accurate in
   content (seven allowlisted paths, protected paths unchanged), but neither task
   instruction authorized a commit, and this Maker did not make it. The owner
   should confirm that the commit is intended, since the convention requires a
   scope-prefixed message and a co-author trailer that the commit does not carry.
6. Commit `54a1ac3` is now the comparison baseline for any later review; the
   mission baseline `9276d2d` still applies to scope checks.

## 12. Proposed narrow independent Checker recheck

1. Confirm the changed-path set with `git diff --name-only 9276d2d 54a1ac3`
   (the batch is committed) **and** `git status --porcelain` (should be empty).
2. `TREND_FAMILY_COMPARISON.md` §9: no deliverable attributed to M-TFC-0 requires a
   repository mutation; the future-scope table marks D35's EMA contract authority
   and marks the other five rows as not authorized.
3. `TREND_FAMILY_COMPARISON.md` §5: consumption opens at reservation time; the
   universal ordering sentence is absent; the scoped invariant is present.
4. `TREND_FAMILY_COMPARISON.md` §2/§3: no synthetic significance claim and no
   universal M5-vs-M15 claim survive; the conditional inference is worded as a
   condition that was not established.
5. `B3_TREND_CONTINUATION.md`: F0a/F0b split present; F7 is not the `costs-v1` fill
   model; the Adaptation table no longer treats M5 as measured or H4 scalping as B3
   proof; §1c states the exact three boundary behaviours including the separate
   net-EV condition; §3 and §8 treat the OD-3 audit as complete.
6. `TRIAL_LEDGER.md`: both formulas stated; `spec_sha256` in the content identity;
   no refreshed current totals; unproven identities described with an **unknown**
   relationship; Sharpe completeness per reconciled identity.
7. `check_docs.py` exit 0 with the two documented orphans, or an explanation of any
   new one.
8. Confirm no product document claims Checker PASS and that C-1/C-2/C-3 statuses are
   unchanged.

## 13. Disposition

**READY_FOR_CHECKER.** All seven rework items are complete, every edit is inside the
allowlist, protected tracked paths show no diff against the baseline (Git-level
only; no byte-level comparison was run), and validation output is recorded above.

Maker work for the Checker, not a PASS.