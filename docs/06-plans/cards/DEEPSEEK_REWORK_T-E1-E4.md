# DeepSeek rework prompt: T-E1 to T-E4 after Codex FAIL

Paste the block into DeepSeek, opened in `d:\Bybit Scalping`. Same hard rules as [DEEPSEEK_PROMPT_T-E1-E4.md](./DEEPSEEK_PROMPT_T-E1-E4.md).

```text
ROLE: MAKER on Bybit AI Exec. Your T-E1..T-E4 batch FAILED the Checker. Read
docs/evidence/CHECK_TE1_TE4.md in full, then AGENTS.md and docs/05-operations/TOKEN_POLICY.md.
Re-verify each finding yourself before changing anything; if you disagree, say why instead.
Decision D27 approves the new trial key; it does not approve inflating counts.

FIX ONLY THESE:
1. Trial-count inflation (T-E1): replaying already-recorded trials raises the trend trial count
   from 29 to 56. Old rows (old key) and new rows (new key) for the same trial must count once.
   Count distinct trials by an identity that maps old rows to the same trial (or migrate the key
   when reading, never by editing rows). Acceptance: replaying the existing B1 grid and backtests
   leaves the trend count at 29 and the Deflated Sharpe inputs unchanged; a real change of costs,
   data or parameters still adds a trial. Add a test that replays known trials and asserts 29.
2. Result cache not connected (T-E3): wire runcache into b1_grid, b1_walkforward and
   b1_edgelab_report (or state explicitly that T-E3 stays a component and move wiring to a new
   card - choose wiring if it is small). Acceptance: a second identical grid run shows cache hits
   (report the hit count) and appends no ledger row; per-trade results identical.
3. CSV load-once (T-E4): verification must not repeat per call, and a same-size replacement
   of a CSV must not return stale data. Key the in-process cache on content (sha256 or
   mtime+size+hash), not size alone. Acceptance: a test that rewrites a CSV with same-size
   different content and gets the new bars.
4. Test gap: the deliberate cache-key defect the Checker planted was not caught by the loader
   tests. Add a test that fails when the cache key omits the content identity.

Then: per-trade digest identical to HEAD for 27 cells x BTC, ETH, SOL plus folds and pooled
(report the digest); trials.jsonl unchanged; full suite and check_docs. No commit, merge or push.
FINAL REPORT (max 15 lines): each fix, the trend trial count after replay, cache hit count,
digest, test count. "Maker work for the Checker, not a PASS."
```

After the rework: re-run [CODEX_CHECK_T-E1-E4.md](./CODEX_CHECK_T-E1-E4.md) as a narrow round 2 on the four findings.

Round 2 rework prompt: [DEEPSEEK_REWORK2_T-E1-E4.md](./DEEPSEEK_REWORK2_T-E1-E4.md).
