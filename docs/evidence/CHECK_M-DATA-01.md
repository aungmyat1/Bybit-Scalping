# M-DATA-01 Checker result, round 1 (2026-12-03)

- **Verdict:** **FAIL.** The design needs revision before any owner
  implementation decision. AC-02 is BLOCKED (no execution evidence).
- **Checker:** Codex, read-only.
- **Reviewed against:** HEAD `d227757`.

This is a planner record of the Checker's reply. It authorizes no
implementation, and OD-3 remains unresolved.

| AC | Verdict | Finding (summary) |
|---|---|---|
| 01 | PASS | Governance and HEAD checked. No decision authorizes implementation. |
| 02 | BLOCKED | No command outputs or final status snapshot, so absence of network activity cannot be established |
| 03 | FAIL | The Binance manifest *has* `csv_sha256` and `script_version`; refresh is staged and atomic; the order-path importer list is incomplete; some paths are abbreviated |
| 04 | FAIL | Fields lack types, required/optional rules and failure behaviour; consumers are not mapped per field; no synthetic examples |
| 05 | FAIL | Serialization is incomplete (`1.0` vs `1.00`, encoding, framing, multi-page raw composition); parser version is missing from the hash payload |
| 06 | FAIL | Lineage cannot rebuild a dataset: no configuration identity, ordered raw pages, root-source rules or transformation steps |
| 07 | FAIL | No enforceable exposure inheritance across renames, slices, descendants or aliases; recycling is only constrained per spec and window |
| 08 | FAIL | Engineering-only restrictions, caller authority and the full access matrix are missing; a caller-supplied purpose is not isolation |
| 09 | PASS | Claim, freeze, authority and audit trail are required; no population was selected (design-level only) |
| 10 | FAIL | Missing tests: engineering isolation, authority and freeze, lineage and configuration, alias and slice inheritance, recycling across specs |
| 11 | PASS | Documentation-only diff; no change to B1, `identity_of()`, specs, gates or ledger |
| 12 | FAIL | No per-sub-mission acceptance criteria; ambiguous allowlists; no home for M1, M2 or M5; 01D and 01E dependencies incomplete; "01A resolves T-I9" overreaches |
| 13 | FAIL | Claims exceed the evidence (Binance hash, OD-3 "CONSUMED", parser-bump identity, unrecoverable bytes) |
| 14 | PASS | The Maker returned PARTIAL and did not self-PASS |

**Planner note.** The AC-03 manifest errors came partly from the prompt's own
starting table, which was corrected afterwards.

**Next step:** a revised Maker report via
[M-DATA-01_PROMPT.md](../06-plans/cards/M-DATA-01_PROMPT.md) Prompt 3, then a
second Checker round. Correcting a planning report needs no implementation
approval.

## Round 2 (Codex, 2026-12-03, HEAD `d227757`): FAIL

Passed: AC-01, 02, 07, 09, 10, 11, 14. Failed: AC-03, 04, 05, 06, 08, 12, 13.

| AC | Verdict | Remaining defect |
|---|---|---|
| 03 | FAIL | Calling manifest-first replacement the "worse direction" is unsupported; `scripts/refresh_bars.py:226` describes detecting that mismatch. Test paths are still abbreviated. |
| 04 | FAIL | Source-registry `licensed`/`notes` and exposure-group/alias fields have no types, validation or consumer. Receipt example uses `"<64hex>"`. Candle example omits `dataset_id`. No corrected manifest example. |
| 05 | FAIL | Quantize-then-check cannot detect excess precision (silent rounding). Serialization of nested transformation config is unspecified. Raw option A/B is undecided. |
| 06 | FAIL | Aggregation lacks bucket alignment and an incomplete-bucket policy; filter values are always Decimal strings for any field type. Rebuild is not guaranteed identical. |
| 08 | FAIL | "The process's running role" has no trusted issuer or enforcement boundary. ROLES.md assigns people and agents; it does not authenticate processes. |
| 12 | FAIL | `source_registry.py` and its tests are missing from an exact allowlist with acceptance criteria. 01F has no handoff scope or dependency contract. |
| 13 | FAIL | "Worse direction" and "examples self-consistent" are unsupported. Fields without consumers contradict the stated rule. |

**Next step:** Prompt 4 in
[M-DATA-01_PROMPT.md](../06-plans/cards/M-DATA-01_PROMPT.md), then Checker
round 3 (Prompt 2). Raw option A/B is the owner's or Maker's choice to
propose, but choosing it alone closes nothing.

## Round 3 attempt (Codex, 2026-12-04, HEAD `d227757`): BLOCKED

The submission was a Maker self-review, not the consolidated Prompt 4 report.
Under [ROLES.md](../01-charter/ROLES.md) its PASS labels carry no weight. The
round-2 verdicts stand: AC-01, 02, 07, 09, 10, 11, 14 PASS; AC-03, 04, 05,
06, 08, 12, 13 FAIL.

Points the Prompt 4 report must carry:
- `src/bybit_ai_exec/bars.py:154` (`verify_manifest`) already checks CSV
  hashes; M9 should reuse it and add only the extra admission checks.
- `Bar` has no volume; a normalizer may still read it from raw input, but it
  needs a named consumer and ingestion contract.
- `spec.canonical()` keeps Decimal representation; that is not a defect. The
  dataset serializer defines its own normalization and leaves `spec` alone.
- AC-06 still needs bucket alignment, incomplete-bucket and gap policy, and
  typed filters.
- A *committed* C-1 verdict is not a requirement; valid independent
  acceptance and its scope are.
- Serialization is not complete until the precision-before-quantize and
  nested-configuration gaps are closed.

## Round 3, second attempt (Codex, 2026-12-04): BLOCKED

The submission was another status review, not the consolidated report. Its
change of AC-14 to BLOCKED does not override the earlier PASS. The verdicts
are unchanged.

## Round 3 (Codex, 2026-12-04, HEAD `d227757`): FAIL

PASS: AC-01, 07, 09, 11, 14. BLOCKED: AC-02. FAIL: AC-03, 04, 05, 06, 08,
10, 12, 13. AC-02 and AC-10 regressed: the consolidated report used
unshown helper scripts and dropped the test matrix.

| AC | Verdict | Remaining defect |
|---|---|---|
| 02 | BLOCKED | Three helper scripts were created and run outside the repo without contents or output; "all commands read-only" is inaccurate |
| 03 | FAIL | Inventory drops I/O, limits and reuse for accounting and validation; portfolio `exposure.DEFAULT_GROUPS` reused as research exposure without justification |
| 04 | FAIL | Manifest example: `pages` not `raw_pages`, flattened `window`, no `dataset_id`, `<64hex>`, one of two pages. No source, exposure or receipt examples. Nested lineage/config contracts incomplete. Funding schema missing or not deferred |
| 05 | FAIL | Identity payload ambiguous; `sha256(concat(pages))` does not change with page boundaries (claim false). Page hashes are independent of option A/B. (The three literal hashes reproduce.) |
| 06 | FAIL | Config hashes stored but where configs are retained and resolved is undefined; Decimal precision has no concrete value; option B cannot support rebuild |
| 08 | FAIL | `scope` allows several classes while isolation needs one; loaders check membership, schema requires equality; engineering output limits incomplete |
| 10 | FAIL | Matrix lost: engineering isolation, config mismatch, cross-spec recycling, idempotence, cache invalidation, B1 parity on equivalent input |
| 12 | FAIL | `dev_access.py`, `eng_access.py`, `verify_access.py`, M2 raw storage and M5 lineage storage have no allowlisted home; T-I7 omitted; 01E must depend on C-1 PASS, not "criterion-9 PASS" |
| 13 | FAIL | `verify_manifest()` checks only the CSV hash; candle copying not prevented by the stated mechanism; page-boundary claim false; "no bytes ever written" unsupported |

## Round 4 (Codex, 2026-12-04, HEAD `d227757`): FAIL

PASS: AC-01, 02, 07, 08 (newly closed, code-path separation only), 09, 10,
11, 14. FAIL: AC-03, 04, 05, 06, 12, 13.

| AC | Remaining defect |
|---|---|
| 03 | Abbreviated paths; `common_window`/`like_for_like` and DS-2 missing; `calibrate_opening_range.load_bars()` reads `bar_open_utc_candidate`, bid fields and `ticks`, not the proposed candle |
| 04 | No source, research-group or alias examples; receipt given as digests, not a full record; exposure example uses `0000…`; event schema lacks its own `sha256`; funding deferred but still an accepted `kind` |
| 05 | Manifest identity does not reproduce: actual `34d3105a…0a96`, claimed `fd865ea1…3b88`. Boundary-insensitive raw storage lets page layouts share a directory |
| 06 | No storage or resolution for configuration hashes; filter `op` used for both transform name and comparison; Python version needed for rebuild but missing from schema |
| 12 | 01E depends on "criterion-9 PASS", not C-1 PASS; receipt lacks the accounting label T-I7 needs; refresh-as-01A-writer has no adapter or file scope |
| 13 | "Every hash computed" contradicted by AC-05; loaders called existing; "no bytes written" unsupported |

## Round 5 (Codex, 2026-12-04, HEAD `d227757`): FAIL

PASS: AC-01, 02, 07, 09, 11, 14. FAIL: AC-03, 04, 05, 06, 08, 10, 12, 13.

**Planner note: report mismatch.** Codex says §4 (access matrix) and §5
(failure matrix) are absent, and reports a source hash of `86fdf373…` and a
manifest window ending `18:00`. The round-5 report the planner pre-checked
contains §4 and §5, and its source command reproduces `9b892f81…`. The
AC-08 and AC-10 "regressions" are therefore likely a paste or version
difference, not design changes.

Defects that stand regardless of that mismatch:
- AC-03: order-path importer list omits `operate.py`, `orderpath.py`,
  `preflight.py`, `runner.py` and scripts; `spec.canonical()` returns bytes;
  `bars.INTERVAL_MINUTES` keys are strings.
- AC-05: canonical Decimal rendering is unspecified (`1.0` vs `1.00`);
  digests over invented strings have no preimages.
- AC-06: lineage parent/source contract and transformation schemas are
  incomplete; "option B cannot rebuild" is overstated.
- AC-12: a nested `csv.sha256` breaks `verify_manifest()` (top-level
  `csv_sha256`), which `operate.py` calls; 01D must depend on 01C; globs and
  short paths remain.
- AC-13: `data_sha256` may be `None` in code; directory absence is not shown
  by `git status`.
- Identity: content-only is not enough; source, category and
  transformation configuration must stay bound to the identity.

**`34d3105a…` resolved:** it is the round-4 synthetic manifest minus
`dataset_id`, `identity_sha256`, `lineage` and `rebuildable`, serialized
`sort_keys=True, separators=(",",":"), ensure_ascii=True`, UTF-8, no
newline. It was never about `data/BTCUSDT_15m_manifest.json`.

## M-DATA-01A round 1 (Codex, 2026-12-04, HEAD `d227757`): FAIL

Narrowed card: [M-DATA-01A_PROMPT.md](../06-plans/cards/M-DATA-01A_PROMPT.md).
PASS: A-01, 03, 05, 08, 09, 12. FAIL: A-02, 04, 06, 07, 10, 11.

| AC | Defect |
|---|---|
| A-02 | Command list gives descriptions, not full commands; failures summarized, not reproduced; real data hashed despite the literals-only rule |
| A-04 | `transform` lacks validation for allowed/duplicate columns, place bounds, extra keys, JSON types; `raw_sha256` "validated" but failure "ignored"; legacy fields need an explicit contract |
| A-06 | Finite values, signed zero (`-0` survives `format(d,"f")`) and Decimal context unspecified |
| A-07 | Commands missing. Codex rebuilt the CSV as 230 bytes (`428e666a…`), identity `201a05a6…`, versus the reported 216 bytes (`70c3f9c1…`) |
| A-10 | Fixed-place rendering needs `scripts/fetch_bars.py` `write_csv()` (line 119), which is outside scope; 01E/01F labels wrong (01E = access separation, 01F = lineage) |
| A-11 | Reader key lists omit hash echo keys; "every CSV hash" skips funding; one BTC conversion does not prove `.gitattributes` for all datasets; funding-never-verified is not proven repo-wide |

**Planner checks (2026-12-04):**
- The 216-byte CSV reproduces (`70c3f9c1…`) with epoch-ms timestamps, a header row and CRLF. Codex's 230 bytes most likely used ISO timestamps. The difference comes from the timestamp format, which the report never specified; it does not show the design is wrong.
- `text eol=crlf`: the HEAD blob converted LF→CRLF matches `csv_sha256` for all 7 tracked bar CSVs (BTC 15m/60m/240m, ETH 60m/240m, SOL 60m/240m). `BTCUSDT_BINANCE_5m_bars.csv` is gitignored (`.gitignore:46`) and stored with LF; its manifest matches the LF bytes, so a `data/*.csv` rule would misdescribe it if it were ever tracked.

## M-DATA-01A round 2 (Codex, 2026-12-04, HEAD `d227757`): FAIL

Report: Prompt C v2 (Maker file outside the repo). PASS: A-01, 03, 05, 07,
08, 09, 10, 12. FAIL: A-02, 04, 06, 11. All printed hashes reproduced,
including `70c3f9c1…`/`21aec7c7…` (216-byte) and `428e666a…`/`7a317e94…`
(230-byte ISO); all 7 tracked bar blobs match their manifests after CRLF
conversion.

| AC | Defect |
|---|---|
| A-02 | C12 creates and deletes temp files; failed commands summarized, not pasted in full |
| A-04 | Schema table (timestamp family, `csv` basename, `fetched_utc` format, non-null strings) contradicts the legacy contract (type-only, some nulls) |
| A-06 | DP <= 18 does not bound coefficient length: `12345678901.0` at DP 18 needs 29 digits and fails `quantize` at prec 28 (planner confirmed) |
| A-11 | Four manifests lack `raw_sha256`, not three (Binance too); `data/*USDT_[0-9]*m_bars.csv` does exclude Binance; empty `git status` does not prove unchanged bytes |

## M-DATA-01A round 3 (Codex, 2026-12-04, HEAD `d227757`): FAIL

Report: Prompt D v3 (SHA-256 `82cf3a90…`). PASS: A-01, 03-10, 12. FAIL:
A-02, A-11. A-04 and A-06 are closed. C30-C33 reproduce; the pattern
`data/*USDT_[0-9]*m_bars.csv` matches all 7 tracked bar CSVs and excludes
Binance.

| AC | Defect |
|---|---|
| A-02 | Failed-command records do not pair: F2 replays successfully; F8, F9 and F14 show error lines from commands other than the one printed. The failures were reconstructed, not captured |
| A-11 | Line 208 says 30 coefficient digits (29 plus a guard digit); C31 prints arithmetic and never calls `quantize`, yet the claims table calls the failure measured |

## M-DATA-01A round 4 (Codex, 2026-12-04, HEAD `d227757`): **PASS**

Report: Prompt E v4, SHA-256
`faa09bad770f295af1e02c17f38e60f8b5da8627c316367254e4d3193338421e`, kept
in the repo as [M-DATA-01A_DESIGN_v4.md](M-DATA-01A_DESIGN_v4.md).
A-01 to A-12 all PASS. All printed hashes reproduced; C31 replayed
(`InvalidOperation` at prec 28, success at prec 30); all 7 tracked bar
blobs match their manifests after LF→CRLF conversion.

A-02 passed as Prompt E allowed: the reconstructed failure transcripts were
removed and their absence disclosed. This does not validate the earlier
attempts.

**Scope of this PASS:** the 01A design is ready for an owner implementation
decision. It authorizes no implementation and does not resolve OD-3.
01B-01F remain unplanned.

## M-DATA-01A implementation, round 1 (Codex, 2026-12-04, HEAD `62fbfb6` + working tree): FAIL (I-02, I-05, I-08)

Maker report SHA-256 `b799dd2e…bed3`. Full suite: 1673 passed. Docs check:
0/0. All 11 manifests pass the real `verify_manifest`, and all 22 files
under `data/` are unchanged. The design examples reproduce (`21aec7c7…`,
`7a317e94…`, and `92e9df09…` with parser "2"). Both real callers use the
fixed-place transform; omitting it reproduces the HEAD bytes.
trials.jsonl is unchanged.

| # | Defect |
|---|---|
| I-02 | `docs/STATUS.md` changed outside the section-7 scope. **Planner ruling:** STATUS.md is generated by `scripts/update_status.py`, and regenerating it is accepted project practice; the card now allows it. Not a design defect |
| I-05 | `render_cell()` (`scripts/fetch_bars.py:156`) coerces with `str(value)`, so JSON numbers are accepted despite the string-input rule. `render_decimal()` (`dataset_identity.py:326`) relies on the ambient exponent limits: the DP-18 example raises with ambient `Emax=9` |
| I-08 | `detect_identity_state()` (`dataset_identity.py:498`) validates the pin's format but never compares it with the content; a wrong pin returns `PINNED_MATCH` |
| Schema (also noted) | `verify_identity()` accepts interval `"nonsense"`, parser name `"not_dotted"`, and `rows` of `-1`, `True` or `"two"`, or a missing `rows`, contrary to design section 2 |

Scratch cleanup refused by tool policy:
`%TEMP%\codex-mdata01a-b7749bb6a4244cb9b2ee6c7f6a39ad1a` and the pointer
file `%TEMP%\codex-mdata01a-current-path.txt`.

## M-DATA-01A implementation, round 2 (Codex, 2026-12-04, HEAD `62fbfb6` + working tree): FAIL (I-08)

Maker report SHA-256 `bd35fe7f…bcf1`. Full suite: 1689 passed. Docs check:
0/0. I-01 to I-07 and I-09 to I-11 pass. All round-1 fixes are verified:
non-string cells are rejected, the decimal context sets its limits
explicitly, the quantum is exact (18 places, not 14), the schema rejections
work, and a wrong pin gives `PINNED_DRIFT`. trials.jsonl is unchanged
(`ae301c39…b8c2`).

| # | Defect |
|---|---|
| I-08 | `detect_identity_state()` (`dataset_identity.py:577`) accepts a missing or null `dataset_identity` as `PINNED_MATCH` when the content pin is equal. Design 5d step 4 requires the recomputed identity to be compared with the recorded one. **Planner ruling:** fail closed. With a pin present, a missing or null `dataset_identity` gives `TAMPERED`. No result is pinned today (C09: 0 of 121 rows), so no existing result changes |

Scratch cleanup refused by tool policy:
`%TEMP%\codex-mdata-repeat-sw34hh8m`.

## M-DATA-01A implementation, round 3 (Codex, 2026-12-04, HEAD `62fbfb6` + working tree): **PASS**

Maker report SHA-256 `4297853f…907b`. I-08 PASS: with a matching pin, a
missing, null or wrong `dataset_identity` gives `TAMPERED`, and so does an
`IdentityError`; `PINNED_MATCH` is returned only for an equal recorded
identity; detection only (0 file, subprocess or ledger attempts). The
regression check passed: only the detection function, its docstring and
three tests changed since round 2. Full suite: 1692 passed. Docs check:
0/0. All 22 data files are unchanged, and trials.jsonl is unchanged
(`ae301c39…b8c2`).

**With rounds 1-2, all of I-01 to I-11 pass. The 01A implementation is
accepted.** This authorizes no re-fetch, no 01B-01F work, and does not
resolve OD-3.

Scratch cleanup refused by tool policy: `%TEMP%\codex-mdata-r3-a3yxv8wd`.
