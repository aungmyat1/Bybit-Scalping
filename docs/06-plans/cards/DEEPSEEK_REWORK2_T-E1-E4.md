# DeepSeek rework prompt, round 2: T-E1 and T-E3 after Codex recheck FAIL

Paste the block into DeepSeek, opened in `d:\Bybit Scalping`. Same hard rules as [DEEPSEEK_PROMPT_T-E1-E4.md](./DEEPSEEK_PROMPT_T-E1-E4.md). T-E4 passed the recheck; do not touch it.

```text
ROLE: MAKER on Bybit AI Exec. The narrow recheck in docs/evidence/CHECK_TE1_TE4.md
(top section, checks 2 and 3) FAILED. Read that section, AGENTS.md and
docs/05-operations/TOKEN_POLICY.md. Re-verify each finding yourself first.

FIX 1 - one identity policy for every statistical reader (T-E1, ledger.py).
  Design decision (do not substitute your own):
  a. Delete the stem-based inference in _replay_aliases(). A content row may alias a
     legacy row ONLY through an explicit provenance record that states, for that
     legacy_key, the data_sha256 and cost_model_version the legacy row was produced
     under. Put these records in a NEW append-only file
     docs/evidence/trial_provenance.jsonl (one JSON object per line: legacy_key,
     data_sha256, cost_model_version, source = the file/commit that proves the hash).
     Add a record only where the repo proves it (e.g. a hash in DATASET.md or a
     manifest committed at the time of the legacy row). If no proof exists, write no
     record; list those legacy keys in the report as "unproven".
  b. Alias only when content row's data_sha256 AND cost_model_version equal the
     provenance record. Different data or cost => distinct trial.
  c. trial_count(), sharpes(), expectancies() must all dedupe by identity_of().
     No reader may use raw trial.key().
  d. Callers that append (b1_grid, backtest_trend, walk-forward) must skip the
     append when identity_of(new trial) is already in identities().
  Acceptance: on a scratch copy of the real ledger, cold and warm grid replays give
  identical (rows, distinct, trend count, trend Sharpe count, Sharpe variance) to the
  original, OR - for unproven legacy keys - the report states the exact increase and
  why. Tests: the Checker's probe (legacy row, replay, changed data hash, changed cost
  version), with a provenance record for the legacy row, must give counts 1,1,2,3;
  without that record, 1,2,3,4. In both cases sharpes() length equals the count.

FIX 2 - finish cache integration (T-E3).
  a. Grid result cache stores canonical per-trade records (not only summary stats);
     summaries are derived from them.
  b. b1_walkforward.py (including PBO) and scripts/b1_edgelab_report.py read those
     per-trade records through RunCache. Report cold/warm hit counts for each.
  c. Remove the CACHE_MAX_SERIES=4000 bypass or raise it so full BTC history
     (13,999 bars) is cached; test: two EMA(200) requests on full BTC => 1 miss, 1 hit.
  d. SEARCH_SIZE: add a test that runs an actual grid subset and asserts the ledger
     search size used for deflation equals the cells actually run.

Then: per-trade digest identical to HEAD (27 cells x BTC/ETH/SOL, folds, pooled);
existing rows of trials.jsonl unchanged (byte-compare); targeted tests while working,
full suite once at the end; check_docs. No commit, merge or push.
FINAL REPORT (max 15 lines): provenance records added and unproven keys; replay table;
cache hits per consumer; digest; test totals including failures.
"Maker work for the Checker, not a PASS."
```

After the rework: Codex runs a narrow recheck of checks 2 and 3 only.
