# M-TFC-DOC-1 Maker handoff

Mission: governed trend-family documentation correction (rounds 1, 2 and 3).
Documentation only. Card: [M-TFC-DOC-1.md](../06-plans/cards/M-TFC-DOC-1.md).
Date: 2026-12-03. Role: Maker. This is **not** a Checker verdict and grants no
research, campaign, gate or trading authority.

Maker work for the Checker, not a PASS.

**Round-3 note:** repository state matched the M-TFC-DOC-1-R2 instruction's
expected start. The instruction expected HEAD `54a1ac3` with one modified file
(`M-TFC-DOC-1_MAKER.md`). Verified start state was exactly that: HEAD `54a1ac3`,
and `git status --short` showing only ` M docs/evidence/M-TFC-DOC-1_MAKER.md`.
The original mission baseline remains `9276d2d`. State was preserved, nothing was
reset, stashed or discarded.

## 1. Authority

| Source | What it authorizes |
|---|---|
| Owner task instruction for M-TFC-DOC-1 (round 1, Phase 2 allowlist, R1–R8) | the scoped documentation edits in the seven-path allowlist |
| Owner task instruction for M-TFC-DOC-1-R1 (round 2, F1–F7, same allowlist) | the round-2 narrow corrections |
| Owner task instruction for M-TFC-DOC-1-R2 (round 3, corrections 1–6, four-path scope) | the round-3 corrections recorded here |
| D31 | which work items exist and are scoped (C-1, DS-1, OD-3 audit, DS-2 tooling); no campaign, evaluation or implementation |
| D35 | planning-only acceptance of this comparison, 8/8/8 slot plan, and drafting of the EMA pullback contract only |

D31 and D35 are the governing constraints. They are **not** by themselves blanket
authority for documentation corrections; the owner task instructions are the
authority for the edits. No instruction in this list grants research, evaluation,
gate, promotion or trading authority.

## 2. Starting state

| Item | Value |
|---|---|
| Branch | `master` |
| HEAD at round 1 | `9276d2dcb190c686d7c6877485348691f737a054` |
| HEAD at round 2 start | `9276d2dcb190c686d7c6877485348691f737a054` |
| HEAD at round 3 start | `54a1ac3b648b9dd11581075f3c1bebf55fa1c116` |
| Original mission baseline | `9276d2d`, still the allowlist comparison point |
| Working tree at round 1 start | clean |
| Working tree at round 2 start | five modified + two untracked documentation files: the round-1 batch, preserved |
| Working tree at round 3 start | one modified file: `docs/evidence/M-TFC-DOC-1_MAKER.md` |
| Branch switch / pull / merge / rebase / reset / stash | none performed |

Round 3 did not restart the mission. Passing material from rounds 1 and 2 was
kept; only the four in-scope files were touched.

Budget statement (token policy rule 9): one Maker run per instruction in this
sequence — round 1, round 2 (F1–F7), and round 3 (this rework) — each followed by a
separate independent Checker review. No full test suite, no ledger probe, no cost
probe, no strategy script in rounds 2 and 3.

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
here rather than omitted, and this disclosure is preserved through rounds 2 and 3.

No probe in any round wrote to the ledger, the provenance file, a spec, a source
file or an evidence report. Both round-1 probes were read-only. No probe has been
run since round 1; rounds 2 and 3 run none.

### Round 2 (F1–F7 rework)

| Command class | What ran |
|---|---|
| Git inspection | `git rev-parse HEAD`, `git status --short`, `git diff --name-only`, `git diff --stat <baseline> -- <protected paths>` |
| Documentation check | `.venv\Scripts\python.exe scripts\check_docs.py` |
| File removal | `Remove-Item` on this handoff before rewriting it, because the create tool refuses to overwrite |
| Text search | `Select-String`, `view` (pattern construction later found unreliable — see §8a) |

### Round 3 (this rework)

| Command class | What ran |
|---|---|
| Git inspection | `git rev-parse HEAD`, `git status --short`, `git status --porcelain`, `git diff --name-only 9276d2d HEAD`, `git show --name-only --format="" 54a1ac3`, `git diff --quiet 9276d2d -- <protected paths>` |
| Documentation check | `.venv\Scripts\python.exe scripts\check_docs.py` |
| Text search | `Select-String -SimpleMatch` with unescaped literals, `view` |

No `Ledger` import, no `round_trip_cost()` call, no `gates` import, no `pytest`, no
backtest, grid, parity replay, MT5 launch, order action or network call in rounds 2
or 3.

One script under `scripts/` **is** run in every round, including rounds 2 and 3:
`scripts/check_docs.py`, the read-only documentation validator. It writes no file.
The correct statement is therefore "no script under `scripts/` except
`scripts/check_docs.py`", not "no script under `scripts/`".

## 4. Correction matrix

### 4a. Round 3 (this rework, corrections 1–6)

| # | Correction | File / section | Status |
|---|---|---|---|
| 1 | Limits bullet no longer says unproven history is "asserted by record rather than proven by content"; now says unproven legacy identities retain separate identities whose relationship to later content rows is unknown. Rest of the document re-checked for equivalent contradictions | `TRIAL_LEDGER.md` Limits | done |
| 2 | "M5 retest-low stops are usually far below 2%" replaced with an evidence-limited statement; "the cost-floor stage F0 stays in place" replaced with the F0a/F0b split; §1 heading and §7 dropped-item bullet corrected for the same categorical claim | `B3_TREND_CONTINUATION.md` §1, §1 heading, §7 | done |
| 3 | Handoff execution and state claims corrected: `scripts/check_docs.py` exception stated, round-1 probe disclosure preserved, earlier failed checks preserved, stale clean-tree expectation removed, stale two-orphan claim replaced with current zero-orphan status, historical/committed/working-tree states separated | this handoff | done |
| 4 | Round-2 sweep limitation (`[regex]::Escape()` with `-SimpleMatch`) acknowledged in §8a; searches rerun correctly in §8b with per-match assessment, including two additional B3 defects found and fixed | this handoff §8 | done |
| 5 | Commit attribution qualified: hash and verified changed paths preserved; initiator unverified; no confirmation requested; not amended or recreated | this handoff §5b, §11 | done |
| 6 | Card and handoff updated; passing findings F1, F2, F3, F4, F6 explicitly preserved, not re-edited | card; this handoff | done |

### 4b. Round 2 (F1–F7)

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

### 5b. HEAD moved during the run

Between the round-2 edits and the final verification, HEAD moved from `9276d2d` to
`54a1ac3b648b9dd11581075f3c1bebf55fa1c116`:

```
54a1ac3 Update EDGE_DEV_CARDS and add M-TFC-DOC-1 documentation corrections
author and committer: aungmyat1 <aung.pro1@gmail.com>
Thu Dec 3 22:00:24 2026 +0630
```

**No commit command appears in the supplied Maker transcript. The initiator is
unverified; Git author and committer metadata do not establish who initiated the
action.** This Maker did not run `git commit`, and neither task instruction
authorizes a commit. The commit is recorded because it changed the state of the
batch, not because this mission endorses it, and it is neither Checker acceptance
nor research authority.

Verified facts about that commit (`git show --name-only --format="" 54a1ac3`):

```
docs/03-methodology/TRIAL_LEDGER.md
docs/04-strategies/B1_TREND.md
docs/04-strategies/B3_TREND_CONTINUATION.md
docs/04-strategies/TREND_FAMILY_COMPARISON.md
docs/06-plans/cards/EDGE_DEV_CARDS.md
docs/06-plans/cards/M-TFC-DOC-1.md
docs/evidence/M-TFC-DOC-1_MAKER.md
```

Exactly the seven allowlisted paths, nothing else. `git status --porcelain` was
empty immediately after it.

### 5c. Three states, kept distinct

| State | What it is | How to read it |
|---|---|---|
| Historical (round 1) | the batch as first submitted, plus the two read-only probes and the failed `check_docs` run | superseded; recorded for truthfulness only |
| Committed batch (`54a1ac3`) | the round-2 corrections as committed | the reviewed artifact for scope checks: `git diff --name-only 9276d2d 54a1ac3` returns the seven allowlisted paths |
| Current working tree | this round-3 correction to the handoff and two product documents | `git status --short` |

At the end of round 3 the working tree shows exactly the four round-3 files:

```
 M docs/03-methodology/TRIAL_LEDGER.md
 M docs/04-strategies/B3_TREND_CONTINUATION.md
 M docs/06-plans/cards/M-TFC-DOC-1.md
 M docs/evidence/M-TFC-DOC-1_MAKER.md
```

A clean tree is **not** a requirement: the instruction forbids committing, so these
uncommitted modifications are the correct state. `B1_TREND.md`,
`TREND_FAMILY_COMPARISON.md` and `EDGE_DEV_CARDS.md` remain exactly as committed,
which is also correct — they are the passing documents this rework must not change.

Round-2 edits touched `TREND_FAMILY_COMPARISON.md`, `B3_TREND_CONTINUATION.md`,
`TRIAL_LEDGER.md`, `M-TFC-DOC-1.md` and this handoff. `B1_TREND.md` and
`EDGE_DEV_CARDS.md` were left as submitted in round 1; their changes passed review
and F2–F6 did not require touching them.

## 6. Protected-path check and its limits

Command: `git diff --quiet 9276d2d -- src scripts tests specs docs/01-charter docs/evidence/trials.jsonl docs/evidence/trial_provenance.jsonl docs/04-strategies/SCALPING_CLOSURE.md docs/06-plans/OD3_EXPOSURE_AUDIT.md`

**Result: exit code 0**, meaning no difference was found on those tracked paths
between the working tree and the baseline `9276d2d`. `git diff --stat` on the same
set produced empty output in round 2, consistent with this.

**Limits, stated plainly:**

- `git diff --quiet` compares tracked content at the Git level. It shows no
  *tracked* change to those paths relative to the named baseline.
- It does **not** prove byte-identity. No byte-level comparison (working-file hash
  versus blob hash) was performed in any round.
- `git diff` does not include untracked files. That case was checked separately with
  `git status --short`, which listed only the four modified allowlisted documents.
- It says nothing about Git-ignored files.

`scripts/check_docs.py` is under `scripts/`. It was executed but not modified: the
protected-path check is a content comparison, and the file is unchanged.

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

No test suite was run, per every instruction in this sequence. A passing
documentation check is not evidence of strategy correctness and is not Checker
acceptance.

### 7a. Round-3 validation (current)

```
$ .venv\Scripts\python.exe scripts\check_docs.py
0 broken link(s), 0 orphan document(s)
exit=0
```

Earlier rounds' results, including the round-1 broken-link failure and the
intermediate round-2 orphan regression, are preserved in §7 above and are not
erased by this clean run. As of the last independent check and this round's own
run, **no orphan is outstanding**; the earlier two-orphan state was fixed by
restoring the inbound link and must not be reported as current.

## 8. Cross-section contradiction check

### 8a. Why the round-2 sweep was unreliable

The round-2 sweep used `[regex]::Escape()` on each pattern together with
`Select-String -SimpleMatch`. `-SimpleMatch` treats the pattern as a literal
string, so the escape characters (`[`, `]`, `` ` ``, etc.) that `[regex]::Escape()`
inserts became part of the searched text. Several patterns therefore could not
match even where the literal existed, which makes the round-2 blanket "no match"
column unreliable. That limitation is stated here rather than hidden.

### 8b. Round-3 sweep, executed correctly

Method: `Select-String -SimpleMatch` with the **original unescaped** literal, over
the seven product/handoff documents.

| Literal | Where it was found | Assessment |
|---|---|---|
| `Active campaign` | card R1 row (quoting the rejected phrase); handoff §8 table row | both are quotations of the defect being fixed, not product text. **Not a defect.** No occurrence in any strategy or methodology document. |
| `M5 is worse` | handoff §8 row only | historical quotation. No product occurrence. **Not a defect.** |
| `well inside any plausible` | handoff §4 and §8 rows | historical quotation of the removed claim. No product occurrence. **Not a defect.** |
| `audit must decide` | handoff §8 row | historical quotation. No product occurrence. **Not a defect.** |
| `list the inputs` | handoff §8 row | historical quotation. No product occurrence. **Not a defect.** |
| `costs-v1 fill model` | handoff §8 row | historical quotation. No product occurrence. **Not a defect.** |
| `and never the reverse` | handoff §4 and §8 rows | historical quotation of the deleted sentence. No product occurrence. **Not a defect.** |
| `asserted by record` | `TRIAL_LEDGER.md` Limits (before the fix); card round-3 row | **real defect, now corrected**: the Limits bullet was rewritten. The card hit is the row describing the fix. |
| `usually far below` | `B3_TREND_CONTINUATION.md` §1 (before the fix); card round-3 row | **real defect, now corrected**: the sentence was replaced. The card hit is the row describing the fix. |
| `stage F0 stays in place` | `B3_TREND_CONTINUATION.md` §1 (before the fix); card round-3 row | **real defect, now corrected**: replaced with the F0a/F0b split. The card hit is the row describing the fix. |

Additional categorical M5-cost wording found during this sweep and corrected in the
same pass, since it carried the identical unsupported claim:

| Location | Before | After |
|---|---|---|
| `B3_TREND_CONTINUATION.md` §1 heading | "the plan's M5 taker baseline fails before any backtest" | "demands a stop width the plan's own example does not meet" |
| `B3_TREND_CONTINUATION.md` §7 | "the taker/taker baseline (fails the cost check, §1)" | states that the plan's own 0.5% example fails V0 and the required 2.0667% stop is not established for M5 |

Post-fix verification: `usually far below`, `stage F0 stays`, `cost-floor stage F0`
and `M5 is worse` return **no match** in `B3_TREND_CONTINUATION.md` and
`TREND_FAMILY_COMPARISON.md`; `asserted by record` and `proven by content` return
**no match** in `TRIAL_LEDGER.md`. The one remaining `asserts that relationship`
hit in `TRIAL_LEDGER.md` line 62 is a negation ("nothing establishes or asserts
that relationship"), which is consistent with the corrected identity section.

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
5. **HEAD moved to `54a1ac3` during the run.** No commit command appears in the
   supplied Maker transcript; the initiator is unverified, and Git author/committer
   metadata do not establish who initiated it. Recorded for state accuracy only — it
   is not Checker acceptance and confers no research authority. Not amended,
   reverted, reset or recreated by this mission.
6. `54a1ac3` is the reviewed commit for scope checks; the mission baseline
   `9276d2d` still applies to the allowlist comparison.

## 12. Proposed narrow independent Checker recheck

1. Confirm the changed-path set with `git diff --name-only 9276d2d 54a1ac3` for the
   committed batch, plus `git status --short` for the uncommitted round-3
   corrections. The working tree is expected to be **dirty** with allowlisted
   documentation edits, not clean.
2. `TREND_FAMILY_COMPARISON.md` §9: no deliverable attributed to M-TFC-0 requires a
   repository mutation; the future-scope table marks D35's EMA contract authority
   and marks the other five rows as not authorized.
3. `TREND_FAMILY_COMPARISON.md` §5: consumption opens at reservation time; the
   universal ordering sentence is absent; the scoped invariant is present.
4. `TREND_FAMILY_COMPARISON.md` §2/§3: no synthetic significance claim and no
   universal M5-vs-M15 claim survive; the conditional inference is worded as a
   condition that was not established.
5. `B3_TREND_CONTINUATION.md`: F0a/F0b split present; F7 is not the `costs-v1` fill
   model; the Adaptation table and §1 no longer treat M5 as measured or H4 scalping
   as B3 proof; §1c states the exact three boundary behaviours including the
   separate net-EV condition; §3 and §8 treat the OD-3 audit as complete.
6. `TRIAL_LEDGER.md`: both formulas stated; `spec_sha256` in the content identity;
   no refreshed current totals; unproven identities described with an **unknown**
   relationship in both the identity section and the Limits section; Sharpe
   completeness per reconciled identity.
7. `check_docs.py` exit 0 with 0 broken links and 0 orphans. Zero orphans is the
   current expected state; if a run reports any, treat it as a new regression.
8. Confirm no product document claims Checker PASS and that C-1/C-2/C-3 statuses are
   unchanged.

## 13. Disposition

**READY_FOR_CHECKER.** All round-3 corrections are complete, every edit is inside
the four-file round-3 scope and inside the seven-path mission allowlist, and
validation output is recorded above. Protected tracked paths are compared at the
Git level only; no byte-level comparison was performed.

This is a Maker disposition for the remaining F5/F7 items and the B3 wording
correction. It is not a claim that the whole batch passed independent review: F1,
F2, F3, F4 and F6 remain as submitted for the Checker to assess.

Maker work for the Checker, not a PASS.