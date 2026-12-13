# CHECK TA2: B1 signal log and forward scanner

Checker: temporary CHECKER (D12), did not write the subject. Everything below was run, not read from summaries. Scratch logs and scripts were in the session scratchpad; nothing was written to `var/`, no git, no network, no orders.

Subject: `src/bybit_ai_exec/signal_log.py`, `scripts/b1_signal_scan.py`, `tests/test_b1_signal_log.py`, `tests/test_b1_signal_scan.py`, `docs/05-operations/B1_SIGNAL_SCAN.md`, `specs/b1-btcusdt-h4-v1.json` (+ `.sha256`).

## Verdict: FAIL on S5 (two defects, both fixable without touching the log format). S1, S2, S3, S4, S6, S7 PASS.

| Check | Result |
|---|---|
| S1 Tamper evidence | PASS |
| S2 Closed bars, no lookahead | PASS |
| S3 Equivalence with backtest | PASS |
| S4 Spec interop | PASS |
| S5 B1-L semantics | FAIL |
| S6 Fail-closed | PASS |
| S7 Docs and hygiene | PASS (one note) |

## S1 Tamper evidence: PASS

Own attack script on a 6-record chain. `append` was tried on every damaged file.

| Attack | verify_chain | append | file after append attempt |
|---|---|---|---|
| edit a payload field, hash not recomputed | broken at seq 3 (record_hash) | refused | unchanged |
| edit seq 3 and recompute its hash | broken at seq 4 (prev_hash) | refused | unchanged |
| delete seq 4 | seq 4 (expected 4, found 5) | refused | unchanged |
| delete seq 1 | seq 1 | refused | unchanged |
| reorder 4 and 5 | seq 4 | refused | unchanged |
| insert forged record, valid own hash | seq 4 | refused | unchanged |
| duplicate a record / duplicate seq field (hash recomputed) | seq 4 | refused | unchanged |
| partial last line (cut mid-record, with or without trailing complete lines) | seq 7 / seq 6 (partial write) | refused | unchanged |
| blank line in the middle | seq 3 (not valid JSON object) | refused | unchanged |
| extra key added | seq 3 | refused | unchanged |
| unknown event, hash recomputed | seq 6 | refused | unchanged |
| edit `written_utc` | seq 2 | refused | unchanged |
| `seq` as 3.0 with hash recomputed | seq 4 | refused | unchanged |
| truncate newest 2 records | NOT detected (valid chain) | appends, forking history | n/a |
| edit the newest record and recompute its hash | NOT detected | appends | n/a |
| rewrite whole file with all hashes recomputed | NOT detected | appends | n/a |
| CRLF line endings | accepted (content, not bytes, is hashed) | appends | benign |

- No update, delete, remove or rewrite function: public callables are `append`, `LogWriter`, `verify_chain`, `read_all`, `head_hash`, `compute_hash`, `canonical`.
- Documented limitation is accurate. The module says the chain detects change "anywhere before the last one", which matches the result for the newest-record edit. Tail truncation and full rewrite are both stated.
- Head-hash anchoring: adequate as a minimum and the only defence against all three undetected rows above, but it is manual. Weaknesses to know: the doc says "a later shorter or different log then shows up", yet there is no command that checks an anchor against a log (compare the anchor to every `record_hash`, not just the head). Truncation between two anchors is invisible, and `written_utc` is self-reported, so the anchor's own timestamp (commit date) is the only trusted time. Recommended, not blocking: an `--anchor <hash>` verify option and a routine that commits the head hash after each check-in.
- `LogWriter` guards against concurrent edits only by file size, not a lock. Two overlapping Task Scheduler runs could interleave; minor.

## S2 Closed bars only, no lookahead: PASS

- Code: `CsvBarSource(..., now=lambda: now)` drops any bar with `open + 4h > now`. Heartbeat, signal and outcome loops only see that list. `_donchian_series` window is `[i-lookback, i)`, excluding bar i, same definition as `trend_following.donchian`. Decisions at bar i use closes up to i only. Outcome for a signal uses only bars with index greater than the signal bar.
- Run: CSV extended with a breakout bar (open 2026-12-02T00:00, close 70000) followed by a crash bar (open 04:00) and later bars, against the real spec.
  - `--now 03:59:59` (one second before the 00:00 bar closes): 0 heartbeats, 0 signals, no log written.
  - `--now 04:00:00` (open+4h exactly) and `04:00:01`: exactly one SIGNAL and one heartbeat for the 00:00 bar (Buy 70000, stop 57257). The 04:00 bar, which would have signalled a short, and every later bar in the file were not scanned.
  - A bar opening at 20:00 on 2026-12-01 (before freeze) was not scanned.

## S3 Equivalence with the backtest: PASS

- Repo test `tests/test_b1_signal_scan.py::test_scanner_reproduces_the_backtest_trade_list_on_real_bars` passed (it ran inside the full suite, 1160 passed).
- Independent comparison (own code, scanner run through the CLI with a scratch spec whose freeze precedes the data, `data/BTCUSDT_240m_bars.csv`, 13999 bars):
  - scanner logged 13999 heartbeats, 638 signals, 638 B1-C and 638 B1-L outcomes (every signal logged, one-position rule not applied at logging).
  - After applying one-position-at-a-time in my own summarising loop (a signal counts only if its bar is after the previous trade's exit bar, final bar never an entry): 149 trades, matching `backtest_trend.backtest()` 149 trades one-for-one on entry timestamp, side, stop (stop taken from `trend_following.scan` on `bars[:i+1]`), `bars_held`, and net R to the full Decimal.
  - Mean net R 0.2210113263665109141569338903 for both, +0.221. 0 differences, 0 trades open at data end.
  - B1-L on this history: 631 FILLED, 7 MISSED of 638.

## S4 Spec interop: PASS

- The real spec loads: sha256 of the canonical form is `7ca1542f...a016e`, equal to the `.sha256` pin (the pin is of the canonical form, not the pretty-printed file bytes, whose sha256 is `51a7d7ef...`; a whitespace-only edit would not trip the pin, but it also cannot change any rule).
- `freeze_utc` read as 2026-12-01T20:40:03Z. Only bars opening strictly after it are forward: with the extended CSV, the 20:00 bar is excluded and 00:00 on 12-02 is the first scanned. A scratch spec with freeze exactly equal to a bar open (2026-12-02T00:00:00Z) excluded that bar and scanned from 04:00.
- Real CSV (last bar 2026-12-01T04:00Z), real spec:
  - `--now 2026-12-01T20:00:00Z`, `20:41:00Z`, `2026-12-02T05:00:00Z`: each exit 2, `BLOCKED STALE_FEED` ("newest closed bar is 2026-12-01T04:00:00Z, expected 2026-12-01T16:00:00Z", then expected 2026-12-02T00:00:00Z at 05:00). The repeated 05:00 run did not write a second record (dedup key `STALE_FEED:<expected bar>`); a different expected bar writes a new record, so one record per missed slot.
  - Zero forward bars, feed fresh enough (`--now 2026-12-01T08:00:00Z`): exit 0, "0 heartbeat(s)", no log file created, head hash is the genesis zeros, `--report` says "No heartbeats yet". A forward start state is therefore an absent or empty log, with no positive record that the scanner ran. Note: a stale-feed BLOCKED can be logged before the freeze (the 20:00 run above), which is noise in the evidence log but harmless.

## S5 B1-L semantics: FAIL

Passing parts:
- Fill rule in code is strict, `low < price < high`. Touch-only bar (high exactly 70000, limit 70000) gave `B1-L MISSED`, `net_r` null, `hypothetical_net_r` recorded (-1.0044, equal to the B1-C result). Gap-away bar covered by the repo test. Fill bar counts as the first bar for stop and exit checks (outcome checks start at signal index + 1).
- Idempotency: three runs on the same scratch log. Run 1 wrote 4 heartbeats, 2 signals, 2 outcomes; runs 2 and 3 wrote nothing (size and sha256 identical).

Failures:
1. The frozen spec text contradicts the code. `specs/b1-btcusdt-h4-v1.json` variants[B1-L].order_semantics says the order is "Filled if that bar trades through the price (long: low <= price; short: high >= price)", i.e. a touch fills. The scanner (and its doc, and the stated check criterion) treats a touch as MISSED. The spec is pinned and never edited, so the only legal fix is a written decision that the stricter rule is the pre-registered one, or a new spec id. Until then B1-L outcomes are not measured against the text they are pinned to. (B1-C is unaffected.)
2. `SKIPPED_IN_POSITION` is not implemented. `docs/06-plans/B1_FORWARD_PREREGISTRATION.md` line 70 says a signal arriving while a B1-L position is open "is logged `SKIPPED_IN_POSITION` for B1-L". The scanner logs every signal with the same variants and never writes that status; `unresolved_earlier_signal_seqs` only lists earlier signals that are still unresolved at signal time. A signal on the exit bar of the previous trade (seen in my run: the signal on 2026-12-02T04:00 is the bar where the previous long was stopped) carries no flag, although the spec says the next signal is eligible from the bar after the exit bar. The doc discloses that the one-position rule is applied "when results are summarised", but there is no summariser in the repo, and B1-L position state (a MISSED limit is not a position) differs from B1-C and is not recorded. All inputs are derivable from the log, so this is a documentation and definition gap rather than lost data, but it does not match the pre-registration as written.

## S6 Fail-closed behaviour: PASS

All exit codes as documented, each on a fresh scratch log:

| Condition | Exit | Logged |
|---|---|---|
| spec missing | 4 | BLOCKED SPEC_REFUSED; repeat run did not add a record (dedup) |
| pin file missing | 4 | SPEC_REFUSED |
| pin mismatch (param edited) | 4 | SPEC_REFUSED, "spec hash mismatch", nothing scanned |
| no `freeze_utc` | 4 | NO_FREEZE_UTC |
| `freeze_utc` "not a date" or without timezone | 4 | BAD_FREEZE_UTC |
| bars file missing | 4 | BARS_MISSING |
| a bar deleted from history | 4 | BAR_GAP_OR_DUPLICATE (names the two bars) |
| duplicate bar | 4 | BAR_GAP_OR_DUPLICATE |
| off-grid timestamps | 4 | BAR_GAP_OR_DUPLICATE / BARS_MISALIGNED (contiguous series shifted 1 hour) |
| stale feed | 2 | STALE_FEED, bars that exist are still scanned first |
| chain broken (line deleted) | 3 | nothing written (file sha unchanged); `--report` also exit 3 |
| fast indicators disagree with `trend_following.scan` | 4 | INDICATOR_MISMATCH |

The INDICATOR_MISMATCH check was forced by patching the scanner's donchian series so the newest signal bar disagreed; the scan stopped before writing any heartbeat or signal, and logged one BLOCKED record naming bar 2026-12-02T04:00Z. Unpatched, the cross-check against `trend_following.scan` on the newest bars passes (the S3 run exercised it on every bar's outcome indirectly).

Notes, not failures: the scanner does not check the spec's `symbol` or `timeframe` against the CSV (the CSV has no symbol column), so an ETH file would be scanned as BTC. EMA(200) is seeded with the first CSV row, so trimming the start of the bars file would change indicators; the SIGNAL record stores the file sha256 which helps after the fact.

## S7 Docs and hygiene: PASS (one note)

- `python -m pytest tests -q`: 1160 passed in 166 s. Working tree and `var/` unchanged by the run.
- `scripts/check_docs.py`: 0 broken links, exit 0. It reports 3 orphan documents: `docs/05-operations/B1_SIGNAL_SCAN.md`, `docs/06-plans/B1_FORWARD_PREREGISTRATION.md`, `docs/evidence/CHECK_TA1_B1_SPEC.md` (none are linked from an index yet; not a failure).
- Doc commands run as written: scan, `--report` and the `verify_chain` one-liner (returned `(True, None, 'ok')` on a scratch log). The Task Scheduler block parses with the PowerShell parser with 0 errors, the cmdlets exist, trigger times evaluate to 00:05, 04:05 ... 20:05. Not registered (no side effects). Geo-block caveat and "no orders" statements are present and true.
- Imports: `signal_log.py` imports only hashlib, json, datetime, pathlib and `.spec`. The scanner imports signal_log, b1_walkforward, bars, costs, spec, trend_following. Loading it pulls in no `orderpath`, `submit`, `transport`, `execution` or credential module. `bars.py` does import `urllib.request` (for `BybitBarSource`), so socket and http modules are loaded, but the scanner only uses `CsvBarSource`; no network call is made.
- Doc claim "first 210 bars are indicator warmup" matches `WARMUP_BARS = 200 + 10`.
