# CHECK T-T1b-expiry (D17 ticket expiry)

**Verdict: PASS with findings (no check FAILED; two non-blocking findings F1, F2 for the owner/Builder).**

Checker: temporary stand-in (D10/D12). I did not write the work. Date: 2026-12-02. Subject: working-tree diff on branch `restructure` over HEAD e42917c, plus the new `tests/test_ticket_expiry.py`. No git writes, no `.env` read, no network, no orders.

| Check | Result |
|---|---|
| E1 Rule correctness vs D17 | PASS |
| E2 Timestamp integrity | PASS, findings F1 and F2 |
| E3 Changed existing tests | PASS |
| E4 Dry run skips expiry | PASS (acceptable) |
| E5 Mutations | PASS (6 of 6 killed, control green) |
| E6 orderpath / suite / docs | PASS |

## E1 Rule correctness: PASS
- Age rule `ticket.check_ticket_fresh` refuses when `age > max_age_seconds`. Tests: 4:59 passes, **5:00 passes**, 5:01 is refused. D17 says "maximum age 5 minutes", so a ticket exactly 5:00 old is at the maximum and has not exceeded it. Allowing it matches the wording.
- H4 rule: `next_h4_open` converts to UTC (`astimezone(timezone.utc)`) and floors the hour to a multiple of 4, so opens fall at 00/04/08/12/16/20 UTC. The plan is refused when `now >= boundary`. A ticket created at 03:58 passes at 03:59:59 and is refused at 04:00:01. A ticket created exactly at 04:00 belongs to that bar and expires at 08:00 (`test_next_h4_open`). 23:59 rolls over to 00:00 the next day.
- A `created_utc` in the future is refused (`age < 0`). A naive `now` raises an error, and a missing or naive `created_utc` is refused.
- No default anywhere: `grep 300 src` finds only a docstring in limits.py and an unrelated HTTP status in alert.py. `parse_ticket_max_age` refuses unset, empty, whitespace, `0`, `-5`, `abc`, `5m`, `300.5` and `1e3`. `check_ticket_fresh` refuses None, 0, -1, `"300"` and `True`. On both CLI routes, `_read_ticket_max_age` runs right after limits load, before `resolve_environment`, the transport and any exchange call. `test_missing_or_invalid_parameter_refuses[ticket|confirm]` checks for None, `""`, `abc` and `0` that the command returns 2 with zero posts.
- Minor: `str.isdigit()` accepts Unicode digits. `'²'` passes isdigit, but `int()` then raises a ValueError instead of a LimitsError, so the CLI would crash with a traceback; this still happens before any exchange call, so it fails closed. `'٣'` is accepted as 3. Not a safety gap. A cosmetic fix would be `text.isascii() and text.isdigit()`.

## E2 Timestamp integrity: PASS with findings
- No CLI argument sets `created_utc`. On the ticket route, `build_plan` stamps the process clock, and plumbing stamps `datetime.now`. On the confirm route, `created_utc` now comes from `alerts.alerted_utc`, which the runner writes (`runner._alert`, `alerted_utc=moment`). Re-running confirm therefore cannot refresh the age. The M6 mutation, which drops this, is killed by `test_confirm_route_ages_from_the_runner_timestamp`.
- **F1 (finding, not FAIL):** if `alerted_utc` is missing or empty, `created` stays None and `build_plan` falls back to the build time, which refreshes the ticket on every confirm run. This cannot happen in real use: the `alerts` table schema (alert.py:196) declares `alerted_utc TEXT NOT NULL`, and the runner always writes it. It is still a fail-open fallback. Recommendation: refuse on the confirm route when `alerted_utc` is missing rather than falling back.
- **F2 (by design, noted):** on the ticket route, the age starts at the moment the operator runs the command with hand-typed levels. Re-running the command makes a "new" ticket, so D17 there limits the time between build and submit within one invocation, not the age of a market signal. This matches the card scope. The owner should know the expiry rule does not bind hand-entered levels to any bar.
- orderLinkId: `make_order_link_id(created_utc, fields)` with fields symbol, category, side, qty, price, stop, target, equity and leverage. With `created_utc` taken from `alerted_utc`, confirm retries now produce the same link id. T-T1a still refuses duplicates: `check_not_already_submitted` runs before Gate 4, and `test_cli_duplicate_submission` passes (73/73 in the four target files). Two genuinely different tickets would differ in `alerted_utc` (each runner alert has its own moment) or in some field (for example, a new equity changes qty), so they do not collide. A collision requires the same alert moment and identical fields, which is the same ticket.

## E3 Changed existing tests: PASS
Each diff only adds required inputs, and no assertion is changed or removed:
- `test_cli_duplicate_submission.py` adds `TICKET_MAX_AGE_SECONDS=300` and `cli._utcnow` set 30 s after the plan.
- `test_submission_routes_preflight.py` adds `"TICKET_MAX_AGE_SECONDS": "300"` to the env dict.
- `test_submit.py` adds `path_inputs` with `ticket_max_age_seconds=300, now=CREATED.replace(second=30)`.

## E4 Dry run skips expiry: PASS (acceptable)
In `submit()`, the DRY_RUN returns come before Gate 4, and the CLI reads the max age only under `--submit`. A dry run never posts, so skipping expiry there cannot send a stale order. Any real post must pass Gate 4.

## E5 Mutations: PASS
Each mutation was applied to a scratch copy (with PYTHONPATH set to the copy) and run against the four target test files.

| Mutation | Result |
|---|---|
| M1 remove the age check | 3 failed |
| M2 remove the H4 check | 4 failed |
| M3 default 300 when unset or empty | 8 failed |
| M4 H4 in local time (UTC+6:30) instead of UTC | 5 failed |
| M5 (own) drop the future-created refusal | 1 failed (`test_plan_from_the_future_refused`) |
| M6 (own) confirm ignores `alerted_utc` | 1 failed (`test_confirm_route_ages_from_the_runner_timestamp`) |
| CONTROL (no mutation) | 73 passed |

## E6: PASS
- `git diff --stat HEAD -- src/bybit_ai_exec/orderpath.py` is empty, so the file is identical to HEAD.
- Full suite under `.venv`: **1309 passed**.
- `scripts/check_docs.py`: 0 broken links, 0 orphan documents.

## Round 2 (re-check of the Maker's fixes for F1 and the `'²'` value)

**Verdict: PASS. Finding R2-1 is a note, not a failure. R2-2 needs one link from the coordinator.**

- **F1 fixed.** `cli._cmd_confirm` now raises `TicketError("ticket expiry refused: ... no alerted_utc ...")` when `--submit` is set and `alerted_utc` is missing or blank. The command then returns 2. Without `--submit`, the preview still renders from build time.
  - New test: `test_confirm_route_without_alerted_utc_refuses["" and "   "]`, which asserts zero posts.
  - Mutation on a fresh scratch copy: changing `elif getattr(args,"submit",False)` to `elif False` restores the fallback. 2 tests fail, so the mutation is caught.
- **R2-1 (note).** The F1 refusal happens after the existing read-only qtyStep probe (`sync_clock` plus an instruments GET). It still happens before any order call or any write. The CLI's missing-or-invalid `TICKET_MAX_AGE_SECONDS` refusal does happen before any exchange call at all.
- **Digits fixed.** `parse_ticket_max_age` now requires `text.isascii() and text.isdigit()`. Both `'²'` and `'٣'` now raise a named `LimitsError`. This check runs in `_read_ticket_max_age`, before any exchange call.
- **Fixtures weaken nothing.** `test_cli_duplicate_submission.py` and `test_submission_routes_preflight.py` only add an `alerted_utc` column and value to the alerts table. The removed (`-`) diff lines are only the old CREATE/INSERT text. No assertion changed.
- **Nothing else changed.** The `cli.py` diff adds only the F1 branch. The `limits.py` diff changes only the isascii condition. `orderpath.py` is still identical to HEAD.
- **Suite and docs.** Full suite: **1312 passed**. `check_docs`: 0 broken links, but 1 orphan, and that orphan is this file. **R2-2:** the coordinator needs to link this file from the evidence index. I am limited to this one file, so I cannot add the link myself.
