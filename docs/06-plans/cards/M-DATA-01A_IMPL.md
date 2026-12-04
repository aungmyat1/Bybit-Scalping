# M-DATA-01A implementation: dataset identity (card and prompts)

**Authority:** D37 (2026-12-04).
**Design (binding):** [M-DATA-01A_DESIGN_v4.md](../../evidence/M-DATA-01A_DESIGN_v4.md),
Codex PASS ([CHECK_M-DATA-01.md](../../evidence/CHECK_M-DATA-01.md)).
**Roles:** DeepSeek is Maker; Codex is Checker (one round, plus reworks if
it fails).

**Already done by the planner (decision 5).** `.gitattributes` contains
`data/*USDT_[0-9]*m_bars.csv text eol=crlf`. After adding it, `git status`
showed no CSV changes and all 8 bar manifests still verified. The Maker must
not edit `.gitattributes`.

## Decisions the code must follow (D37)

| # | Decision |
|---|---|
| 1 | Add `raw_pages_sha256` alongside `raw_sha256`; never remove or redefine `raw_sha256` |
| 2 | One common manifest core plus source-family extras |
| 3 | Keep per-source timestamp formats (CSV ISO-8601 `Z`; manifest epoch-ms); timestamps are outside the identity |
| 4 | Do **not** write `dataset_identity` into `Trial.data_sha256`; `ledger.py` is unchanged |
| 5 | `.gitattributes` (done; see above) |
| 6 | `write_csv()` renders fixed decimal places for **new fetches only**; `parser_version` becomes `"2"` |

---

## Prompt 1: DeepSeek (Maker)

```
You are the Maker for M-DATA-01A implementation (authority D37). Read first:
AGENTS.md, docs/05-operations/TOKEN_POLICY.md, decision D37 in
docs/01-charter/DECISIONS.md, docs/06-plans/cards/M-DATA-01A_IMPL.md and the
binding design docs/evidence/M-DATA-01A_DESIGN_v4.md (sections 1-7). Build
exactly that design. Where the design and D37 differ, D37 wins.

Rules:
- Demo only. Never arm, confirm or submit anything. Never read .env or keys.
- No network calls. Do not run fetch_bars.py or refresh_bars.py against the
  exchange. Do not rewrite or re-fetch anything under data/.
- Do not edit: specs/, gates, docs/evidence/trials.jsonl, .gitattributes,
  or the design's "must not change" list (bars.py, operate.py, spec.py,
  ledger.py, fetch_funding.py, build_m5_from_binance.py, three_methods_v0.py).
- Do not commit. Report test output as it is. Do not mark your work checked.

Build (file scope from design section 7, full paths only):
1. Create src/bybit_ai_exec/dataset_identity.py:
   - the identity payload projection (12 keys, design 3b);
   - raw_pages_sha256 (ordered page hashes, boundary-sensitive);
   - Decimal validation, normalisation and rendering (design 3d): string
     input; reject NaN and Infinity; reject excess places, never round;
     -0 becomes 0; quantize in a local context sized
     max(28, digits_before_point + DP + 1);
   - identity_of(manifest), verify_identity(manifest), IdentityError;
   - the legacy-field rule: type check only, never in the identity;
   - the transform contract (allowed columns, no duplicates, decimal_places
     an int 0-18, no extra keys);
   - T-I9 detection, detection only, with the verdicts UNPINNED,
     PINNED_MATCH, PINNED_DRIFT and TAMPERED.
   Reuse spec.canonical/spec.digest by import; do not modify them.
2. scripts/fetch_bars.py:
   - write_csv(): fixed-place rendering and the rejections above, for new
     writes only;
   - write_manifest(): add identity_schema, source_id, venue,
     market_category, parser_name, parser_version "2", transform,
     raw_pages_sha256 and dataset_identity, flat at the top level.
   Keep every existing key and its meaning (top-level csv_sha256 stays).
3. scripts/refresh_bars.py build_manifest(): the same additions. Do not
   change the staging, validate, os.replace order.
4. tests/test_dataset_identity.py: tests T1-T24 from design section 6,
   synthetic fixtures only. T5 must call the real verify_manifest, and T7
   the real Ledger.identity_of; any test that reads a real file reads it
   only and says so.
5. docs/07-reference/DATA_DICTIONARY.md: add rows for the new keys; do not
   reword existing rows.

Prove compatibility without network or data changes:
- every existing data/*_manifest.json still passes bars.verify_manifest;
- `git status --short -- data/` is empty;
- trials.jsonl hash is unchanged.

Report (save as a file outside the repo and give its path):
- start and end `git rev-parse HEAD` and `git status --short`;
- files changed, with the reason for each;
- the test names, each mapped to T1-T24;
- full output of `.venv\Scripts\python -m pytest tests -q`;
- full output of `python scripts/check_docs.py`;
- the compatibility proofs above, with commands and outputs;
- anything left undone or any deviation from the design, and why.
End with READY FOR CHECK and "This is not a PASS."
```

---

## Prompt 2: Codex (Checker)

```
You are the Checker for M-DATA-01A implementation (D37). Verify from the
repository, not the Maker's report. Read the Maker report file in full
first: <PATH>

Rules: no fixes and no commits. Scratch goes to a temp directory, deleted
at the end (if deletion is refused, say so and give the path). No network,
MT5, arming or submitting. Hash docs/evidence/trials.jsonl and record HEAD
and `git status --short` at the start and the end.

Binding references: D37, docs/06-plans/cards/M-DATA-01A_IMPL.md and
docs/evidence/M-DATA-01A_DESIGN_v4.md.

| # | Criterion |
|---|---|
| I-01 | Full suite and docs check pass; output reported as printed |
| I-02 | Only files in the design's section-7 scope changed; the "must not change" list, .gitattributes, specs, gates and trials.jsonl are unchanged; nothing under data/ changed |
| I-03 | Every existing data/*_manifest.json still passes the real bars.verify_manifest; csv_sha256 stays top-level; migration is additive only |
| I-04 | identity_of reproduces the design's examples: 216-byte CSV 70c3f9c1… with identity 21aec7c7…, and 230-byte ISO CSV 428e666a… with identity 7a317e94… |
| I-05 | Decimal rules: NaN, Infinity and non-numeric rejected; excess places rejected, never rounded; -0 normalised; context sized (12345678901.0 at DP 18 succeeds); the ambient context is not relied on |
| I-06 | Transform contract and legacy-field rule enforced as designed (type-only, never in the identity) |
| I-07 | raw_pages_sha256 is boundary-sensitive; raw_sha256 is unchanged in meaning |
| I-08 | T-I9 detection is detection-only: 13,999 vs 14,008 gives DRIFT; nothing is re-run and no ledger is written |
| I-09 | D37 respected: dataset_identity is not written to Trial.data_sha256; ledger.py and identity_of are unchanged; parser_version is "2" for new writes; existing files are not rewritten |
| I-10 | Tests T1-T24 exist and test the real functions where the design requires it; synthetic fixtures; no network |
| I-11 | The Maker did not self-PASS and did not commit |

PASS accepts the 01A implementation only. It does not authorize a re-fetch,
01B-01F, or OD-3.
```

Checker results go in [CHECK_M-DATA-01.md](../../evidence/CHECK_M-DATA-01.md).
