# B1 forward signal scan

Source of truth: `scripts/b1_signal_scan.py`, `src/bybit_ai_exec/signal_log.py`. Plan: Track A2 in [PROFIT_FIRST_PLAN.md](../06-plans/PROFIT_FIRST_PLAN.md). Pre-registration: [B1_FORWARD_PREREGISTRATION.md](../06-plans/B1_FORWARD_PREREGISTRATION.md). Journal comparison: [JOURNAL_SCHEMA.md](../07-reference/JOURNAL_SCHEMA.md) (the trade journal is mutable; this log is not).

**This makes no orders.** The scanner reads a local CSV, writes one log file and has no order path, network call or credential access. It exists to start the forward sample: every eligible B1 signal is logged whether or not anyone trades it.

## What it writes

One JSON-lines file, default `var/b1_signal_log.jsonl` (git-ignored). Each line is a record with `seq`, `prev_hash`, `record_hash`, `event`, `written_utc` and `payload`. `record_hash` is the sha256 of the canonical JSON of the record without `record_hash`, and `prev_hash` is the previous record's hash, so changing, deleting, inserting or reordering any record breaks the chain at a known sequence number.

| Event | When | Key payload |
|---|---|---|
| `SCAN_HEARTBEAT` | one per closed H4 bar scanned | `bar_open_utc`, `signal` true/false, `reason_code` (`SIGNAL`, `NO_BREAKOUT`, `AGAINST_EMA_FILTER`, `WARMUP`, `ZERO_STOP`) |
| `SIGNAL` | an eligible B1 signal | spec sha256, variants `B1-C` and `B1-L`, bar open, side, reference entry (signal bar close), stop, stop distance, `round_trip_cost_r` (costs-v1, maker both sides), price source path and sha256, `skipped_in_position` (true when an earlier B1-C paper trade has not exited on a bar strictly before this bar; spec `rules.skipped_in_position`) |
| `OUTCOME` | later, when closed bars resolve a signal | one per variant. `B1-C`: exit by stop or 20-bar channel exit, `net_r`. `B1-L`: `FILLED` only if the next closed bar trades strictly through the limit (the signal close: low < price < high, both sides), else `MISSED` with `hypothetical_net_r` recorded. Every B1-L outcome carries `touch_only`: true when the bar touched the limit price exactly without trading through it, false when the price was simply not reached |
| `BLOCKED` | any reason the scan could not run | `reason_code`, `detail` |

Rules the scanner follows: only closed bars (open time + 4h <= now); the forward start is the first bar opening after the spec's `freeze_utc`; the first 210 bars of the CSV count as indicator warmup (same as `scripts/backtest_trend.py`); re-running never duplicates a heartbeat, signal or outcome; open trades simply have no `OUTCOME` yet. Every signal is logged, including ones that overlap an open trade; the one-position rule is recorded as the `skipped_in_position` flag at logging time and re-derived from the log by `--report`. A skipped signal is not a trade in either variant. The strict touch rule is the owner-confirmed choice (project-added, not from the backtest).

## Run it

Refresh `data/BTCUSDT_240m_bars.csv` first. The Bybit public data host is geo-blocked from this network, so the file must be refreshed from a permitted network or copied in from a permitted machine. The scanner never fetches anything.

```powershell
.venv\Scripts\python scripts\b1_signal_scan.py --spec specs\b1-btcusdt-h4-v1.json
```

Options: `--bars` (default `data/BTCUSDT_240m_bars.csv`), `--log` (default `var/b1_signal_log.jsonl`), `--pin` (pin file; default is the `.sha256` beside the spec).

Run it shortly after each H4 boundary (00, 04, 08, 12, 16, 20 UTC) once the bars file holds the bar that just closed. Missing a run is recoverable (the next run scans every closed bar it finds), but a bars file that is not refreshed is a stale feed (below).

### Windows Task Scheduler

**The schedule is defined in UTC, not local time.** `New-ScheduledTaskTrigger -Daily -At` interprets its argument as local time, so the earlier example in this document (`-At "04:05"`) fired at 21:35 UTC the previous day on a machine set to Asia/Rangoon — not five minutes after an H4 close, and not even the same bar. Do not use a bare local `-At`.

Use the registration script, which converts the UTC schedule explicitly and prints what it registered:

```powershell
# Preview the triggers and the action without registering anything.
powershell -ExecutionPolicy Bypass -File scripts\register_b1_schedule.ps1 -WhatIf

# Register.
powershell -ExecutionPolicy Bypass -File scripts\register_b1_schedule.ps1
```

The schedule, in UTC and in Rangoon time (UTC+6:30):

| H4 close (UTC) | Scan (UTC) | Scan (Asia/Rangoon) |
|---|---|---|
| 00:00 | 00:05 | 06:35 |
| 04:00 | 04:05 | 10:35 |
| 08:00 | 08:05 | 14:35 |
| 12:00 | 12:05 | 18:35 |
| 16:00 | 16:05 | 22:35 |
| 20:00 | 20:05 | 02:35 (next day) |

The conversion is in `src/bybit_ai_exec/schedule.py` and is tested against a DST zone, because a fixed offset would be an hour wrong for half the year. A UTC instant with no unambiguous local time (the spring-forward gap, the autumn-back overlap) is reported rather than guessed.

One task runs both steps: `refresh_bars.py` then `b1_signal_scan.py`. The refresh is allowed to fail — a failed refresh must still produce a visible `BLOCKED` result through the scanner's stale-feed path, so the scan runs regardless and the task's exit code is the scan's. A non-zero exit code is visible in Task Scheduler's last run result.

## Read the report

```powershell
.venv\Scripts\python scripts\b1_signal_scan.py --spec specs\b1-btcusdt-h4-v1.json --report
```

Read-only. It prints the chain status and head hash, counts per event type, and a summary derived from the log alone under the one-position rule: signals logged, taken, closed, open and skipped, then one line per open `B1-C` paper trade (signal bar open time, side, entry, stop, bars held up to the newest heartbeat; never marked to market and never in the closed-trade mean); `B1-C` closed trade count and mean net R; `B1-L` FILLED / MISSED / SKIPPED_IN_POSITION counts, mean net R per filled trade, per-signal mean with MISSED as 0R and with MISSED at its hypothetical outcome; and the number of touch-only misses with the `B1-L` per-signal result if they had been fills (analysis only, the registered rule stays strict). A warning appears if the logged `skipped_in_position` flags disagree with the derived list. Everything is descriptive only; the pre-registration, not these lines, decides anything. It also prints scans per day over the covered period, days with fewer heartbeats than bars (a gap means scans were missed), and the latest `BLOCKED` records. It also warns if the newest heartbeat is behind the newest closed bar.

## Verify the chain

```powershell
.venv\Scripts\python -c "import sys; sys.path.insert(0,'src'); from bybit_ai_exec.signal_log import verify_chain; print(verify_chain('var/b1_signal_log.jsonl'))"
```

Returns `(True, None, 'ok')` or `(False, seq, reason)`. The chain cannot detect deleted newest records, and it cannot stop someone rewriting the whole file with recomputed hashes. Copy the head hash printed by `--report` somewhere the file's owner cannot rewrite (a commit message, an email) after each check-in; a later shorter or different log then shows up.

### Anchoring practice and `--verify-anchor`

At each check-in, copy `SEQ:HASH` (the newest record's `seq` and `record_hash`, shown by `--report`) into a place the log's owner cannot rewrite, for example a git commit message or an email. The commit date, not the log's own `written_utc`, is the trusted time. Later, check it:

```powershell
.venv\Scripts\python scripts\b1_signal_scan.py --verify-anchor 120:<record_hash>
```

Exit 0 if the record at that seq has that hash and the chain verifies through it (a break later in the file is mentioned but does not invalidate the anchor); exit 5 if the log is shorter or has a different record there (truncation or rewrite); exit 3 if the chain is broken at or before the anchor. Truncation between two anchors is invisible, so anchor often.

## Fail-closed behaviour

| Condition | Result | Exit |
|---|---|---|
| spec file missing, invalid, or sha256 does not match its pin | `BLOCKED SPEC_REFUSED`, nothing scanned | 4 |
| spec has no `freeze_utc` (or it is not a UTC timestamp) | `BLOCKED NO_FREEZE_UTC` / `BAD_FREEZE_UTC`, nothing scanned | 4 |
| bars file missing or empty, a gap or duplicate between bars | `BLOCKED`, nothing scanned (a gap would silently shift every indicator) | 4 |
| newest closed bar is older than the one that should just have closed | bars that exist are scanned, then `BLOCKED STALE_FEED` | 2 |
| fast indicator series disagree with `trend_following.scan` on the newest bars | `BLOCKED INDICATOR_MISMATCH` | 4 |
| log chain does not verify | nothing is written, message on stderr | 3 |

A repeated identical `BLOCKED` condition is logged once, so a retry loop does not flood the log. If the chain is broken, do not repair or recreate the file: keep it, record what happened, and start the explanation from `verify_chain`'s `seq`. Nothing in the code edits or deletes a record.
