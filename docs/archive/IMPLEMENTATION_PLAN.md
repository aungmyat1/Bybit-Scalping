> **Superseded 2026-12-02.** Kept for history; do not follow it as current. This was the scalping-era phase plan. Current document: [ROADMAP.md](../06-plans/ROADMAP.md).

# Implementation Plan — Bybit AI Manual Scalping System

Companion to [OBJECTIVE.md](../01-charter/OBJECTIVE.md). Objective defines *what done means*; this file defines *what gets built, in what order, and when*.

Status is generated, not hand-edited. See [Live status](#live-status).

## 1. Timeline

Assumes one developer working part-time. Dates are targets, not commitments. Each phase ends at a gate that must pass before the next phase starts.

| Phase | Scope | Target | Gate to exit |
|---|---|---|---|
| **P0** | Baseline: commit, tests green, journal schema | Week 1 | `pytest` green, first commit exists |
| **P1** | Session object + watch list | Week 2 | Session row written and readable |
| **P2** | Scan → decision record | Week 3–4 | `NO_SETUP` recorded for every watched symbol |
| **P3** | Cost model | Week 5 | Setup rejected when gross < 3× cost |
| **P4** | Signal generation (one strategy) | Week 6–8 | 20 tickets at 100% rule agreement (R2) |
| **P5** | Alert surface | Week 9 | Alert delivered with time, pair, entry |
| **P6** | Decision-quality reporting | Week 10 | Report reproducible from journal alone |
| **P7** | R1 qualification run | Week 11–12 | 10 consecutive fault-free sessions |
| **P8** | Strategy viability verdict | Week 13+ | Every rule family measured out of sample, or the search formally closed |

P8 was not in the original plan. It exists because P4's exit gate (R2, 20
tickets at 100% agreement) proves a rule is *implemented faithfully*, not that it
has an edge. The walk-forward showed every family measured so far is negative out
of sample, so the plan needs a phase whose job is to say so and stop, rather than
to keep adding families.

P0 is not optional. Without a commit baseline there is no way to tell a regression from a rewrite.

## 2. Phase detail

### P0 — Baseline

- First commit of the current tree; `.env`, `*.db`, `*.jsonl` already ignored.
- Confirm `pytest tests -q` green on the pinned interpreter.
- Decide journal location: `BYBIT_JOURNAL_PATH` default `trades.db` is gitignored, which is correct for live data but means schema changes need a migration path.

**Exit:** commit exists, tests green, journal path decision recorded.

### P1 — Session object + watch list

New module `src/bybit_ai_exec/session.py`.

- `Session` dataclass: `session_id`, `started_utc`, `ended_utc`, `venue`, `account_alias`, `symbols`, `cards`, `windows`.
- `WatchItem`: `symbol`, `category`, `card`, `window_start_utc`, `window_end_utc`, `timeframe`.
- Journal table `sessions` and `watch_items`, written at session open.
- Session close writes `ended_utc` and a fault count.

**Exit:** a session can be opened, watched, and closed; both rows readable from SQLite.

### P2 — Scan → decision record

New module `src/bybit_ai_exec/scan.py`.

- `Decision` enum: `NO_SETUP`, `BLOCKED`, `TICKET`.
- `DecisionRecord`: `session_id`, `symbol`, `card`, `decided_utc`, `decision`, `reason_code`, `detail`.
- Journal table `decisions`, one row per watched symbol per scan cycle.
- Reason codes are a closed set; unknown codes raise.

**Exit:** a scan cycle over N watched symbols writes exactly N decision rows, including `NO_SETUP`.

This is the phase that makes R1 possible. A system that only records trades can never prove it was watching.

### P3 — Cost model

New module `src/bybit_ai_exec/costs.py`.

- `round_trip_cost(notional, maker_fee, taker_fee, entry_is_maker, exit_is_maker)`.
- `min_gross_move(notional, cost, multiple=3)`.
- Fee tier read from config, not hardcoded; re-verified against the live account before any cost claim.
- Funding and slippage as explicit optional inputs, defaulting to zero with a recorded assumption.

**Exit:** a setup whose expected gross move is below 3× round-trip cost is rejected with a `COST_TOO_HIGH` reason code.

### P4 — Signal generation (one strategy)

New module `src/bybit_ai_exec/strategy/`.

- One strategy only. Pick the simplest that has a frozen rule spec.
- Pure function: `(bars, watch_item, cost) -> DecisionRecord`.
- No I/O inside the strategy; bars are passed in.
- Rule spec frozen in a doc before implementation; 20-ticket conformance is the exit gate.

**Exit:** R2 — 20 tickets at 100% agreement on direction, location, closed-bar trigger, entry, stop, target.

### P5 — Alert surface

New module `src/bybit_ai_exec/alert.py`.

- `Alert`: `session_id`, `symbol`, `card`, `alerted_utc`, `entry`, `stop`, `target`, `expires_utc`, `reason`.
- Delivery is a pluggable sink; console sink first, external sink later.
- An alert is **not** a ticket. It carries no order authority.

**Exit:** an alert is delivered containing time, pair, and entry, and is journaled.

### P6 — Decision-quality reporting

New module `src/bybit_ai_exec/report.py`.

- Reads journal only; no exchange calls.
- Per strategy / window / symbol: decision counts by reason code, hit rate, average R, cost drag.
- Output is Markdown, deterministic ordering.

**Exit:** report regenerates identically from the same journal.

### P7 — R1 qualification run

- Ten consecutive sessions, zero operational faults.
- A fault resets the count to zero; prior sessions preserved.
- `NO_SETUP` is a valid session; skipped coverage is not.

**Exit:** R1 holds and the record is reproducible from the journal.

### P8 - Strategy viability verdict

Not a build phase. Its deliverable is a decision, recorded.

- Every rule family is scored by the same walk-forward harness, on the same
  bars, with the same cost arithmetic. A family scored by a different method is
  not comparable and does not count.
- The sign is tested, not assumed: a `flip` control inverts only the side and
  keeps every other input identical. If the flip is not strongly positive, the
  edge is absent rather than inverted.
- The gross/net decomposition is reported. A negative net result with a positive
  gross result is a cost problem; negative gross is an edge problem. They have
  different remedies and must not be conflated.
- The phase closes when either a family shows positive net out-of-sample
  expectancy, or the search is formally closed with the evidence recorded.

**Exit:** [SCALPING_REALITY.md](SCALPING_REALITY.md) states which families were
measured, what each returned, and whether the search continues.

**Current state: closed on the evidence.** Six families measured, all negative
net and all negative gross. See section 11 of that document.

## 2a. The two-stage plan

The project also follows the two-stage plan of 1 Dec 2026, which splits the work
into a strategy-agnostic **trade foundation** and a separate **strategy method**.
Its tasks, gates, and defect list are tracked in
[TWO_STAGE_STATUS.md](TWO_STAGE_STATUS.md); its strategy verdict is in
[METHOD_DECISION.md](../04-strategies/METHOD_DECISION.md).

The two plans are compatible: P0-P7 here are Stage 1's construction, and P8 is
Stage 2's verdict. Where they differ, the two-stage plan is more specific about
*evidence* ? a gate needs a recorded measurement, not a passing test ? and that
specificity is the one being followed.

## 3. Live status

`docs/STATUS.md` is generated by `scripts/update_status.py`. Do not hand-edit it.

The generator reads only local state:

| Signal | Source |
|---|---|
| Test count and result | `pytest --collect-only -q` and last run summary |
| Module presence | filesystem check per phase deliverable |
| Journal tables | SQLite `sqlite_master` |
| Session / decision counts | SQLite row counts |
| Git baseline | `git rev-parse --short HEAD` |
| Last verification | `live-verification.jsonl` mtime |

It writes a phase table with `DONE` / `PARTIAL` / `MISSING` per phase, plus a timestamp. It never contacts the exchange and never reads `.env`.

Run it manually, or wire it to a VS Code task. It is deliberately not a daemon: a status file that updates itself while nobody is looking is a status file nobody trusts.

## 4. Risks

| Risk | Mitigation |
|---|---|
| Scope creep into autonomous trading | Objective §2 "is / is not" table; `CONFIRM` gate is code-enforced |
| Strategy tuning disguised as bug fixing | R2 conformance gate; disagreement means REWORK |
| Cost model drift from real fees | Fee tier in config, re-verified before any cost claim |
| Journal schema churn | Migration path decided in P0 |
| Status doc going stale | Generated, not hand-edited; timestamp visible |

## 5. Out of scope

Unchanged from [OBJECTIVE.md](../01-charter/OBJECTIVE.md) §7: no autonomous trading, no profit target, no leverage above 10x, no transfers or withdrawals, no multi-exchange, no live promotion on R1/R2 alone.
