# M-DATA-01: research data ingestion and admission architecture (agent prompts)

> **Round 1 result (2026-12-03): Checker FAIL.** See [CHECK_M-DATA-01.md](../../evidence/CHECK_M-DATA-01.md). Use **Prompt 3** below for the revised report. The starting-points table was corrected after round 1: two inventory errors came from this table.

**Status: planning only.** The Maker writes a report in its reply, and the
Checker reviews it. Neither writes a repository file, downloads data or runs a
backtest.

Implementation sub-missions 01A to 01E each need a separate owner decision.
OD-3 is not resolved by this mission.

Source: an owner-supplied mission (2026-12-03), adapted:
- The existing components found in the repo are listed, so the Maker verifies
  them instead of rediscovering them.
- Overlaps with existing cards are named (T-I9, T-I7, DS-2 T-V1, OD-3 audit),
  so nothing is built twice.
- The schemas are cut to the ones that have a real consumer.
- The output is kept within the token policy.

## Known starting points (verify, do not assume)

| Area | Existing component | Known gap |
|---|---|---|
| Fetch | `scripts/fetch_bars.py`, `fetch_funding.py`, `refresh_bars.py` (Bybit v5 kline and funding). Refresh writes to staging, validates, then `os.replace` (atomic, T-S1). | Whether raw response bytes are kept as an immutable snapshot is unverified |
| Manifests | `data/*_manifest.json`: source URL, interval, rows, first and last bar; Bybit manifests record `raw_sha256` and `csv_sha256`; the Binance proxy records `csv_sha256` and `script_version` | No parser version in the identity, no lineage record. The Binance proxy source path is a local MT5 terminal folder. |
| Validation | `dataset.py`: `verify_bars`, outliers, `common_window`, `like_for_like` | Market-calendar and gap policy not stated as a contract |
| Holdout | `edgelab/holdout.py`: `HoldoutRegistry`, `HoldoutError` | Not wired to a claim-specific admission |
| Exposure | [OD3_EXPOSURE_AUDIT.md](../OD3_EXPOSURE_AUDIT.md): `NO_PROTECTED_VERIFICATION_POPULATION_ESTABLISHED` | No append-only exposure registry. `exposure.py` is *portfolio* exposure; do not reuse that name. |
| Identity | `ledger.identity_of()`, `runcache.py` keys (data hash, window digest, source hashes, params, cost, origin) | B1 quoted on 13,999 bars, manifest now 14,008 (T-I9). Window hash omits volume and funding. |
| Accounting | Ledger | Evaluations that bypass it (T-I7) |
| Purge/embargo | DS-2 T-V1 (D32) | Owned by DS-2. M-DATA-01 must not duplicate it. |

---

## Prompt 1: DeepSeek (Maker), read-only architecture proposal

You are the Maker for Bybit AI Exec. This is **planning only**:
- no file edits, commits or downloads;
- no backtests and no protected-result inspection;
- no `.env` or keys, no MT5, no orders.

Return your report in your reply.

**0. Admission.**
1. Read `AGENTS.md`, `docs/05-operations/TOKEN_POLICY.md`, `ROLES.md`,
   `DECISIONS.md` (D30-D35 and any newer), `docs/06-plans/OD3_EXPOSURE_AUDIT.md`,
   `docs/06-plans/cards/INTEGRATION_BATCHES.md`, `EDGE_DEV_CARDS.md` (DS-2,
   T-V1) and this file.
2. Record the branch, HEAD and `git status --short`.
3. Confirm that no decision authorizes implementation of this mission.

**1. Inventory.** Verify each row of the "Known starting points" table:
- path;
- what is implemented versus only documented;
- input and output;
- limits;
- whether to reuse it.

Add anything the table missed.

**2. Target modules.** Design these modules, reusing existing code wherever
possible:

| Module | Purpose |
|---|---|
| M1 source registry | where the data comes from |
| M2 immutable raw store | raw bytes + SHA-256; no overwrite |
| M3 canonical normalizer | UTC, Decimal, deterministic order, interval semantics, parser version |
| M4 quality validator | extends `verify_bars`; an unknown market calendar → unresolved, never assumed |
| M5 lineage registry | |
| M6 exposure registry | append-only; unknown ≠ unseen; renaming, a new broker or a new date boundary never makes data unseen |
| M7 admission engine | purposes DEVELOPMENT, ENGINEERING_ONLY, PROTECTED_VERIFICATION, REJECTED, BLOCKED/UNKNOWN; keep existing terms where they differ |
| M8 immutable admission receipt | |
| M9 read-only research data interface | verifies hash and purpose, refuses protected access to development code, never imports the order path |

For each module give inputs and outputs, failure behaviour, and the reused
code.

**3. Schemas.** Use synthetic examples only. For each schema state the consumer
that needs each field; drop any field without one.
- dataset manifest (raw and canonical hash, parser version, lineage)
- canonical candle
- funding event
- exposure event
- admission request and receipt

**4. Hashing and identity.**
- Raw-byte hash versus canonical hash, and stable serialization.
- Lineage between datasets.
- How the cache key and the ledger identity stay compatible with
  `identity_of()` and existing rows. **Existing identities must not change.**
- How this resolves T-I9 (dataset pinning).

**5. Protection model, fail closed.**
- History is never erased.
- Protected access needs a frozen candidate, a specific claim, owner authority
  and an audit trail.
- A failed verification cannot be recycled.
- Reference T-V1 for purge and embargo; do not redesign it.
- **Do not select a protected population.** List the evidence and owner
  decisions OD-3 needs.

**6. Integration.** Cover B1's simulator, B3 (future), the funnel diagnostics,
the ledger, `gates.py`, the Checker and the Demo signal path (read-only). For
each, give the checks and the failure behaviour.

You must not alter B1's warm-up, grid, signals, fills or frozen rules, the
V0-V7 thresholds, or any existing ledger row.

**7. Test matrix (proposed only, synthetic fixtures, no network):**
- **Hashing:** identical bytes give the same hash; one changed byte changes it;
  canonical serialization is deterministic.
- **Data quality:** wrong order, duplicates, bad OHLC, invalid or non-finite
  values and incomplete candles are all caught; gaps are judged against the
  calendar, and an unknown calendar is unresolved.
- **Identity:** a parser change changes the identity.
- **Exposure:** exposed or unknown data → not admitted as protected; a
  development admission does not grant verification; a broker change does not
  create independence; the exposure log is append-only; missing evidence →
  BLOCKED, never ADMIT.
- **Integration:**
  - a hash mismatch is refused;
  - development code is refused protected data;
  - re-ingest is idempotent;
  - the cache never reuses a result across changed data, parser, cost or spec;
  - no credentials and no order path in the data modules;
  - no change to specs or ledger rows;
  - B1 gets identical bars under equivalent inputs.

**8. Decomposition.** Propose sub-missions 01A to 01E:

| Sub-mission | Content |
|---|---|
| 01A | schemas and hashing |
| 01B | normalization and quality |
| 01C | exposure registry |
| 01D | admission engine |
| 01E | read-only research interface |

For each, give the dependencies, the exact file allowlist, the forbidden files,
the tests, the acceptance criteria, the effort and the owner approval needed.
Mark any overlap with T-I7, T-I9, DS-2 or C-1, and sequence 01E after C-1
PASS.

**9. Report.**
- Use tables, with no restated docs.
- Mark implemented versus proposed for every claim.
- List open questions for the owner.
- Return one verdict:
  - `READY_FOR_INDEPENDENT_ARCHITECTURE_REVIEW`
  - `PARTIAL — EVIDENCE OR DESIGN GAPS`
  - `BLOCKED — GOVERNANCE OR DEPENDENCY CONFLICT`

  Then name the smallest next owner decision.

End with: **Maker planning work for the Checker, not a PASS. No files changed,
data ingested, research executed or trades placed.**

---

## Prompt 2: Codex (Checker), independent architecture review

Follow Prompt 6 in docs/06-plans/cards/M-DATA-01_PROMPT.md. Return the complete corrected round-5 design report, replacing earlier reports. Address AC-03, 04, 05, 06, 12 and 13; retain the accepted criteria. Include complete schemas, examples, exact hash commands and their outputs. Do not return a review or assign PASS labels. Remain read-only; no downloads, network calls, tests or backtests.

## Prompt 3: DeepSeek (Maker), revised planning report (round 2)

You are the Maker. Same rules as Prompt 1: planning only, no file edits,
downloads, backtests, `.env`, MT5 or orders. Your report goes in your reply.

Read `docs/evidence/CHECK_M-DATA-01.md` and the corrected "Known starting
points" table in this file. Revise only what failed. Do not restart the report.

**AC-02 (blocked).** At the start and at the end, paste:
- the raw output of `git status --short` and `git rev-parse HEAD`;
- the exact list of commands you ran;
- a statement that you made no network call.

**AC-03 (inventory).** Correct these points:
- The Binance manifest *has* `csv_sha256` and `script_version`.
- The Bybit manifests have `raw_sha256` and `csv_sha256`.
- Refresh is staging → validate → `os.replace`.

Also complete the list of modules that import the order path. Write every path
in full.

**AC-04 (schemas).** For every field give:
- its type;
- whether it is required or optional;
- the validation failure if it is wrong;
- the module that consumes it.

Drop any field with no consumer, including funding fields if nothing consumes
them yet; say so. Add one synthetic example record per schema.

**AC-05 (hashing).** Specify the exact serialization:
- UTF-8, field order and delimiter/framing;
- a fixed Decimal format, so `1.0` and `1.00` hash the same: normalized, with a
  stated precision per field;
- how a raw snapshot made of several pages is composed (page order, page
  hashes, then the composite);
- **the parser version included in the canonical identity payload.**

**AC-06 (lineage).** For each derived dataset record:
- the root source;
- the ordered raw-page references;
- the parser version;
- a configuration hash;
- the transformation steps (filter, slice, aggregate).

It must be possible to rebuild the dataset from these.

**AC-07 (exposure inheritance).**
- Exposure is inherited by renamed copies, slices, descendants and broker or
  venue aliases of the same market and period.
- Recycling is refused across specs, not only for the same spec and window.
  Note that `edgelab/holdout.py` already refuses any opened window regardless
  of spec; keep that behaviour.

**AC-08 (admission isolation).**
- Give a full purpose × caller × data-class access matrix, covering
  DEVELOPMENT, ENGINEERING_ONLY and PROTECTED_VERIFICATION.
- State the engineering-only restrictions.
- Authority comes from a recorded admission receipt, **never from a purpose the
  caller supplies.**

**AC-10 (tests).** Add tests for:
- engineering isolation;
- missing or invalid authority, and a missing freeze;
- lineage or configuration mismatch;
- exposure inheritance through an alias or a slice;
- recycling across specs.

**AC-12 (decomposition).** For each of 01A to 01E give:
- its own acceptance criteria and the tests it owns;
- an explicit file allowlist with no shorthand;
- a home for M1, M2 and M5.

Also:
- 01D depends on 01B (quality);
- 01E depends on 01B and 01D;
- 01A only *enables* T-I9; pinning every quoted result stays in T-I9.

**AC-13 (claims).** Correct or qualify these claims:
- that the Binance manifest lacks `csv_sha256`;
- that OD-3 labels the proxy CONSUMED (quote the line, or withdraw the claim);
- that a parser bump necessarily changes identity (true only once the parser
  version is in the payload);
- that historical bytes are permanently unrecoverable (say what is unverified
  instead).

Then give a verdict, as in Prompt 1. End with: **Maker planning work for the
Checker, not a PASS. No files changed, data ingested, research executed or
trades placed.**

Then Codex re-runs Prompt 2 on the revised report. AC-01, AC-09, AC-11 and
AC-14 only need to be re-confirmed.

---

## Prompt 4: DeepSeek (Maker), planning corrections (round 3)

Round 2 FAILED AC-03, 04, 05, 06, 08, 12 and 13
([CHECK_M-DATA-01.md](../../evidence/CHECK_M-DATA-01.md)). AC-01, 02, 07, 09,
10, 11 and 14 passed; do not reopen them. Same rules as Prompt 1: read-only,
no file edits, no network, nothing run on real data. Start and end with
`git status --short` and HEAD.

**Round-3 attempt was BLOCKED** because a self-review was submitted instead of
this report. A self-review is not acceptable: return the consolidated report
itself, fixing items 1-7, and include the Checker's notes recorded in
[CHECK_M-DATA-01.md](../../evidence/CHECK_M-DATA-01.md) (round 3 attempt):
reuse `bars.verify_manifest`, a named consumer for volume, leave
`spec.canonical()` unchanged, and do not require a committed C-1 verdict.
Do not label your own items PASS.

Return **one consolidated report** that replaces your earlier reports (no
amendments-on-amendments). Fix only these:

1. **AC-03.** Withdraw "worse direction" or support it from
   `scripts/refresh_bars.py` (around line 226, which describes mismatch
   detection). Give every test path in full.
2. **AC-04.** For every field in every schema (manifest, source registry,
   exposure group, alias, receipt, candle): type, required/optional,
   validation, failure behaviour, named consumer. Delete any field with no
   consumer (e.g. `licensed`, `notes`, unless you name one). Give complete
   synthetic examples that validate against the schemas: real-format 64-hex
   values, candle with `dataset_id`, and a corrected manifest example.
3. **AC-05.** Validate decimal precision **before** quantizing; reject excess
   places, never round. Specify canonical serialization for nested
   configuration (key order, types, encoding). Present raw option A vs B
   with a recommendation; the owner chooses.
4. **AC-06.** Aggregation: bucket alignment (epoch/UTC anchor), the
   incomplete-bucket policy, and gap handling. Filters: typed values per
   field type. State the condition under which a rebuild is byte-identical,
   and add a synthetic rebuild test.
5. **AC-08.** Do not rely on a "running role". Either name a concrete trust
   boundary that exists in this repo (e.g. separate entry points or CLI
   commands that each load only their own receipt class, with tests showing
   a cross-class load is refused), or state plainly that runtime
   authentication is out of scope and the isolation is a code-path
   separation, not a security control. Do not cite ROLES.md as an
   authenticator.
6. **AC-12.** One table for 01A-01F: exact file allowlist (include
   `source_registry.py` and its test file, or drop the registry), acceptance
   criteria, dependencies, owner approval needed. Give 01F a concrete scope
   and dependency contract, or remove it.
7. **AC-13.** List each implemented-versus-proposed claim with its repo
   evidence (path:line) or mark it PROPOSED. Remove unsupported claims.

End with `PARTIAL` or `READY FOR CHECK` and the statement "This is not a
PASS." Then the owner gives the report to Codex with Prompt 2.

---

## Prompt 5: DeepSeek (Maker), consolidated report, round 4

Do not review or grade anything. Write the corrected design. Start from your
round-3 consolidated report and keep everything Codex accepted (AC-01, 07,
09, 11, 14). Round-3 findings are in
[CHECK_M-DATA-01.md](../../evidence/CHECK_M-DATA-01.md). Fix:

1. **AC-02.** Run only commands typed in full in your report, inside the
   repo, read-only. No helper scripts. If you compute a hash, show the exact
   one-line command and its output. Start and end with `git status --short`
   and HEAD.
2. **AC-03.** For every starting point (including accounting and
   validation): inputs, outputs, limits, reuse decision. Do not reuse
   `exposure.DEFAULT_GROUPS` (portfolio exposure); define research exposure
   groups separately.
3. **AC-04.** One complete example per schema (manifest with `raw_pages` for
   both pages, nested `window`, `dataset_id`; source; exposure group; alias;
   receipt; candle). Real 64-hex values only, each one reproduced by a shown
   command. Full contracts for nested lineage and configuration fields.
   Funding: give a schema or state it is deferred out of M-DATA-01.
4. **AC-05.** State the identity payload field by field. Make raw identity
   sensitive to page boundaries (e.g. hash an ordered list of per-page hashes
   with page boundaries), and drop the false claim. Note that page hashes do
   not depend on option A or B.
5. **AC-06.** Say where each configuration is stored and how a hash resolves
   to it. Give concrete Decimal precision per field. Recommend option A, or
   state that option B gives up the rebuild guarantee.
6. **AC-08.** Each receipt has exactly one class. The loader checks equality.
   List the engineering-only output restrictions.
7. **AC-10.** Restore the full synthetic failure matrix, adding: engineering
   isolation, configuration mismatch, cross-spec recycling, idempotence,
   cache invalidation, and B1 parity on equivalent input.
8. **AC-12.** Every new file (`dev_access.py`, `eng_access.py`,
   `verify_access.py`, raw storage, lineage storage) belongs to exactly one
   sub-mission allowlist. Include the T-I7 overlap. 01E depends on a C-1 PASS.
9. **AC-13.** `verify_manifest()` checks the CSV hash only; say so. Remove
   or support the candle-copying, page-boundary and "no bytes ever written"
   claims.

End with `READY FOR CHECK` and "This is not a PASS." Then the owner gives
the report to Codex with Prompt 2.

---

## Prompt 6: DeepSeek (Maker), final punch list, round 5

Do not review or grade anything. Edit your round-4 report and return it in
full. Only AC-03, 04, 05, 06, 12 and 13 are open; leave the rest unchanged.
Each item below is a concrete defect from
[CHECK_M-DATA-01.md](../../evidence/CHECK_M-DATA-01.md) round 4.

1. Write every path in full. Add `common_window`, `like_for_like` and DS-2 to
   the inventory. Remove `calibrate_opening_range.load_bars()` as a candle
   consumer (it reads `bar_open_utc_candidate`, bid fields and `ticks`).
2. Add complete examples for source, research group and alias, and a full
   receipt record. Replace `0000…` with a real computed hash. Add the event's
   own `sha256` field to the exposure event schema. Remove `funding` from the
   accepted `kind` values while it is deferred.
3. Recompute the manifest identity using the stated exclusion rule, and show
   the exact command and its output. Codex got
   `34d3105a6f9420ec480c325860dc295d06c6d1c3b2b24a44b355a572c1390a96`.
   Key the raw storage directory by a hash of the ordered page hashes, so
   page boundaries matter.
4. Name where configurations are stored and how a hash resolves to one.
   Split the filter's `op` into `transform` and `comparator`. Add the Python
   version to the rebuild schema.
5. 01E depends on **C-1 PASS**. Add the accounting label T-I7 needs to the
   receipt schema. Give the 01A writer's adapter and its file scope.
6. Correct the claims: not every hash was computed until item 3 is done; the
   loader modules are PROPOSED; drop "no bytes were written".

End with `READY FOR CHECK` and "This is not a PASS."

> **2026-12-04: narrowed.** Continue with [M-DATA-01A_PROMPT.md](M-DATA-01A_PROMPT.md) (01A only).
