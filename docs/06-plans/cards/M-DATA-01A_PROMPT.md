# M-DATA-01A: dataset identity and manifest (narrowed prompt pair)

The owner narrowed M-DATA-01 on 2026-12-04, after five Checker rounds on the
full design ([CHECK_M-DATA-01.md](../../evidence/CHECK_M-DATA-01.md)). This
card covers **01A only**: the manifest and the dataset identity.

- **Out of scope:** raw-page storage (01B), exposure (01C), admission
  receipts (01D), access separation (01E) and lineage (01F). Mention them
  only where 01A must leave a field or hook for them.
- **This is planning only.** A Checker PASS means the design is ready for an
  owner implementation decision. It authorizes nothing.

Full M-DATA-01 history: [M-DATA-01_PROMPT.md](M-DATA-01_PROMPT.md).

---

## Prompt A: DeepSeek (Maker), 01A design

```
You are the Maker for M-DATA-01A. This is READ-ONLY planning.

Do not review or grade anything. Write the design itself.

Rules:
- Edit, create or commit nothing. No network calls. Do not run any script in
  scripts/. Do not read .env or key material.
- Read files only. Compute hashes only with one-line `python -c` commands
  over literal values. Show each command and its exact output.
- Do not use helper scripts, piped multi-line scripts or brute-force searches.
- Start and end with `git rev-parse HEAD` and `git status --short`.
- List every command you ran. Do not label anything PASS.

Scope: the dataset manifest and its identity. Nothing else.

Known facts. Verify each one and cite path:line:
- `src/bybit_ai_exec/bars.py` `verify_manifest()` checks only the top-level
  `csv_sha256`. `src/bybit_ai_exec/operate.py` calls it.
- Bybit manifests record `raw_sha256` (a hash of the concatenated pages,
  blind to where the page boundaries fall) and `csv_sha256`. The Binance
  proxy records `csv_sha256` and `script_version`.
- `scripts/refresh_bars.py` writes a staging file, validates it, then calls
  `os.replace`, manifest first.
- `ledger.identity_of()` and `Trial.data_sha256` (which may be None) must
  keep working unchanged.
- `spec.canonical()` returns bytes. Leave it unchanged.
- `bars.INTERVAL_MINUTES` has string keys.
- T-I9: B1's quoted result used 13,999 bars; the manifest now has 14,008.

Deliver these sections, and only these:

1. Compatibility. The new manifest keeps a top-level `csv_sha256` so that
   `verify_manifest()` and `operate.py` work unchanged. List every existing
   reader of manifests, with path:line. State the migration rule for
   existing manifests: added fields only, nothing renamed or nested.
2. Schema. A table with one row per field: name, JSON type, required or
   optional, validation, failure behaviour, and the consumer that reads it.
   Drop any field that has no consumer.
3. Identity. Two separate hashes:
   (a) content: `csv_sha256` of the exact CSV bytes;
   (b) dataset identity: binds the content to provenance, meaning source
       id, venue, market category, symbol, interval, parser name and
       version, and the transformation configuration.
   Give the identity payload field by field, then its serialization:
   key order, separators, ensure_ascii, encoding, newline.
   Decimal rule: the number of decimal places is fixed per field, given as
   numbers; input is validated before conversion; excess places are
   rejected, never rounded; output is rendered in one canonical form, so
   that `1.0` and `1.00` cannot hash differently.
4. Examples. One complete synthetic manifest that validates against
   section 2. Every digest in it is computed by a shown command from a
   shown literal input (no made-up digests), and the identity is
   recomputed from the example as printed.
5. T-I9. How 01A detects that a result was computed on a different dataset
   than the current manifest describes (13,999 vs 14,008 bars). This is
   detection only: no re-runs and no ledger changes.
6. Tests (proposed, synthetic, no network). Cover at least:
   - `1.0` vs `1.00` give the same identity;
   - excess decimal places are rejected;
   - any provenance field change changes the identity;
   - a rename does not change the identity;
   - `verify_manifest()` still passes on old and new manifests;
   - bars-count drift is detected;
   - ledger `identity_of()` is unchanged.
7. File scope. Every file 01A may create or change, as full paths with no
   globs, plus the owner approval needed. Say which later sub-missions
   (01B-01F) depend on 01A and what each needs from it.
8. Claims. Every statement about existing code, with path:line, marked
   IMPLEMENTED or PROPOSED.

End with `READY FOR CHECK` and the sentence "This is not a PASS."
```

---

## Prompt B: Codex (Checker), 01A review

```
You are the Checker for M-DATA-01A. This is read-only: no edits, downloads,
network calls, tests or backtests. Record HEAD and `git status --short` at
the start and the end.

Verify against the repository, not the Maker's summary. Recompute every hash
from its printed command. Return PASS, FAIL (name the criterion and the
defect) or BLOCKED for each item:

| # | Criterion |
|---|---|
| A-01 | Governance read; no decision authorizes implementation; HEAD recorded |
| A-02 | The Maker changed no file, made no network call, ran no script and used no helper scripts; every command is listed |
| A-03 | Manifest readers are listed completely; `verify_manifest()` and `operate.py` work unchanged; migration adds fields only |
| A-04 | Every schema field has a type, requiredness, validation, failure behaviour and a named consumer |
| A-05 | Content hash and dataset identity are distinct; identity binds source, venue, category, symbol, interval, parser and configuration; serialization is exact |
| A-06 | Decimal places fixed per field; validated before conversion; excess rejected; one canonical rendering |
| A-07 | The example validates against the schema; every digest has a shown preimage and reproduces |
| A-08 | T-I9 drift detection is specified, detection only |
| A-09 | Proposed tests cover the seven required cases; synthetic, no network |
| A-10 | File scope uses full paths with no globs; owner approval stated; dependencies of 01B-01F identified; no change to `identity_of()`, ledger rows, specs or gates |
| A-11 | Every claim about existing code is supported by path:line, or marked PROPOSED |
| A-12 | The Maker did not self-PASS |

Items outside 01A (storage, exposure, receipts, access, lineage) are not
judged here. Do not fix anything you fail.
A PASS means the 01A design is ready for an owner implementation decision.
It does not authorize implementation or resolve OD-3.

--- MAKER REPORT ---
```

---

## Prompt C: DeepSeek (Maker), 01A revision (round 2)

```
Revise your M-DATA-01A report. Do not review or grade anything. Codex round 1
failed A-02, 04, 06, 07, 10 and 11; A-01, 03, 05, 08, 09 and 12 passed, so
keep those parts unchanged. Same rules as Prompt A. Return the full report.

1. A-02 / A-07 (commands). For every hash and every measurement, paste the
   exact full command, exactly as run, followed by its exact output. Do not
   give descriptions. Paste every failed command with its error. Hash
   real-data files only where a fact about real data is the claim, and label
   those commands "reads real data (read-only)".
2. A-07 (CSV). State the CSV format exactly: header row yes/no, timestamp
   format (epoch-ms string), column order, line terminator. Codex rebuilt it
   as 230 bytes (`428e666a…`); the planner reproduced your 216 bytes
   (`70c3f9c1…`) using epoch-ms timestamps with a header. Show the command
   that builds the 216-byte CSV from literals.
3. A-04. Specify `transform` fully:
   - the allowed column names and their order;
   - duplicate columns rejected;
   - decimal_places as an int in 0..18, and the timestamp column excluded;
   - extra keys rejected, wrong JSON types rejected.
   Make `raw_sha256` consistent: validated when present, malformed raises.
   Add one explicit contract for legacy fields: kept, never in the identity,
   never validated beyond type.
4. A-06. Decimal:
   - reject NaN, Infinity and non-numeric input;
   - normalize -0 to 0 before rendering;
   - name the context (precision and rounding unused, because excess places
     are rejected, never rounded);
   - give a test for each.
5. A-10. Add `scripts/fetch_bars.py` `write_csv()` (around line 119) and any
   refresh_bars.py writer to the file scope, for new fetches only. Rename
   the dependents to match the card:
   - 01B raw storage
   - 01C exposure
   - 01D receipts
   - 01E access separation
   - 01F lineage
6. A-11.
   - List every key each reader echoes, including hash keys.
   - Restrict "every CSV hash" to the 7 tracked bar CSVs, and say the 3
     funding manifests have no csv key.
   - For `.gitattributes`, use `data/*_bars.csv text eol=crlf` and show one
     command that converts the HEAD blob LF→CRLF for all 7 tracked bar CSVs
     and compares each with its manifest. Note that
     `BTCUSDT_BINANCE_5m_bars.csv` is gitignored (`.gitignore:46`) and LF,
     and that the rule must exclude it (for example `!` or a narrower
     pattern), with evidence.
   - Replace "funding never reaches verify_manifest" with a repo-wide search
     result, or drop it.

End with READY FOR CHECK and "This is not a PASS."
```

Then the owner sends the revised report to Codex with Prompt B.

---

## Prompt D: DeepSeek (Maker), 01A final fixes (round 3)

```
Edit your Prompt C v2 report. Change only what is listed below, and keep
everything else exactly as it is. Codex round 2 passed A-01, 03, 05, 07,
08, 09, 10 and 12. Save the result as a new file and give its path.

1. A-02.
   - Remove C12. Write no file anywhere, temp included. If you need an
     attribute check, use only commands that do not write, or drop it and
     rely on C10.
   - In "Failed commands", paste each failed command in full, followed by
     its complete error output.
   - Say that the earlier temp files were created and then deleted.
2. A-04. Make one rule for legacy fields (`first_bar_utc`, `last_bar_utc`,
   `csv`, `fetched_utc`, `note`, `raw_sha256`), and use it in both the
   schema table and the legacy contract. Recommended rule: type check only
   (str, or null where an existing manifest has null), never in the
   identity, and no format checks. List which existing manifests hold null
   or lack each field.
3. A-06. Remove the claim at line 178. Run quantize in a local context
   whose precision is sized to the value:
       localcontext(prec = max(28, digits_before_point + DP + 1))
   or reject values whose coefficient would exceed a stated maximum.
   Add a test for `12345678901.0` at DP 18, with a one-line command and its
   output showing it succeeds under the rule.
4. A-11.
   (a) Four manifests lack `raw_sha256`: the three funding manifests and
       the Binance one. Fix the count.
   (b) Replace "no narrower pattern" with the single rule
       `data/*USDT_[0-9]*m_bars.csv text eol=crlf`, which excludes
       `BTCUSDT_BINANCE_5m_bars.csv`. Show a non-writing command that lists
       which tracked and on-disk bar CSVs match the pattern (for example
       Python fnmatch).
   (c) Withdraw "empty git status proves unchanged bytes"; C10's
       in-memory hash comparison is the evidence.

End with READY FOR CHECK and "This is not a PASS."
```

Then send Codex Prompt B with the new file path.

---

## Prompt E: DeepSeek (Maker), 01A last two fixes (round 4)

```
Edit your Prompt D v3 report. Change only these two things and keep
everything else exactly as it is. Save the result as a new file and give
its path.

1. A-02, failed commands. Your F-records were rebuilt from memory, and
   several do not match: F2 runs successfully when replayed, and F8, F9
   and F14 show errors from other commands. Do not reconstruct any more.
   Replace the whole "Failed commands" section with:
   - one honest statement: the exact text and output of the failed
     attempts were not retained;
   - a one-line note for each failure, saying what it tried and that no
     reported result depends on it;
   - the confirmation that every result in the report comes from a
     successful command printed with its own output.
   Remove every F-record whose command and error are not an exact,
   reproducible pair.
2. A-11, precision.
   - Line 208: 11 integer digits plus DP 18 means 29 coefficient digits;
     precision 30 includes one guard digit. Say exactly that.
   - Replace C31 with a one-line command that actually calls `quantize`:
     at the default precision 28 it raises InvalidOperation, and in the
     sized local context it succeeds. Print both outcomes.
   - Mark the claims-table row IMPLEMENTED (measured) only if it cites
     the new C31.

End with READY FOR CHECK and "This is not a PASS."
```

Then send Codex Prompt B with the new file path, and ask it to read the
file in full.
