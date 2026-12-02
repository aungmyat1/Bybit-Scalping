# Order path

Status: current; controls listed are implemented unless marked as a gap.
Source of truth: `orderpath.py`, `submit.py`, `workflow.py`, `capability.py`, `transport.py`, `preflight.py`, `cli.py`.

Every order reaches the exchange through one chain. This page lists the gates in
the order they run, where each lives, and which tests cover it. Limit values are
owner-managed and are not restated here; see [LIMITS_ENFORCEMENT.md](LIMITS_ENFORCEMENT.md),
[ACCOUNT_GUARDS.md](ACCOUNT_GUARDS.md), [ENVIRONMENT.md](ENVIRONMENT.md),
[SUBMISSION.md](SUBMISSION.md) and [TICKET_CONFIRM.md](TICKET_CONFIRM.md).

## 1. The sequence

The entry points are `cli ticket --card plumbing --submit` and `cli confirm --submit`.
Both call `submit.submit`.

| # | Gate | Where | Behaviour on failure |
|---|---|---|---|
| 0 | Environment resolves; unknown `BYBIT_ENV` rejected; demo key vs mainnet and live key vs demo rejected; UID pin required | `environment.resolve_environment`, `transport.resolve_base_url` | Raises; CLI exits 2 |
| 1 | Preflight pass file current, same limits hash, same UID tail | `preflight.read_pass`, called in `cli._cmd_ticket` only | `PreflightError`; exit 2 |
| 2 | Demo-only lock | `orderpath.assert_demo_environment` (in `order_path_checks`) | `OrderPathError` |
| 3 | Account UID equals pin | `account.verify_account` | `OrderPathError` |
| 4 | Symbol on allowlist | `account.check_symbol` | `OrderPathError` |
| 5 | Leverage positive and at or below cap | `order_path_checks`; again in `workflow.prepare` via `sizing.assert_leverage` | Raises |
| 6 | Daily loss cap not reached (lower of USDT and percent cap) | `order_path_checks` using the closed-trade sequence | Raises |
| 7 | Open positions below cap | `account.check_open_positions` | Verdict not allowed, then `SubmitError` |
| 8 | Order notional and quantity within caps | `account.check_order_size` | Verdict not allowed, then `SubmitError` |
| 9 | Risk budget (stop required; refuses if stop missing) | `order_path_checks` | Verdict not allowed, then `SubmitError` |
| 10 | Literal `CONFIRM` and plan fingerprint equals reviewed plan | `ticket.confirm` | `TicketError` |
| 11 | `DRY_RUN` short-circuit (first in `ticket.confirm`, second in `submit` before the workflow exists) | `ticket.confirm`, `submit.submit` | Returns not submitted |
| 12 | Stop and target both present; isolated margin verified | `workflow.prepare`, `client.verify_margin_mode` | `WorkflowError` |
| 13 | Four staged checks in order (session, bias, setup, risk) | `workflow.prepare` | `WorkflowError` |
| 14 | `CONFIRM` checked again | `workflow.execute` | `WorkflowError` |
| 15 | Exactly three callable final checks present: kill switch (`HALT` file exists means refuse), daily loss, open positions; each must return literally `True`; `None`, truthy values and exceptions refuse | `workflow.execute`, `submit.make_*_check` | `WorkflowError` |
| 16 | Instrument validation (tick, step, min notional) | `submit.make_validator` -> `validate.validate_order` | Refuses |
| 17 | Capability minted for the exact payload (30 s TTL), consumed by transport; no capability, wrong payload or expired means no order | `capability.mint`, `transport.call` | `ValueError` ("order creation refused") |
| 18 | `orderLinkId` derived from plan fields and timestamp; format 1-36 chars `[A-Za-z0-9_-]` | `workflow.OrderPlan`, `transport.make_order_link_id` | `ValueError` |
| 19 | POST to `/v5/order/create` as PostOnly limit; MarkPrice stop trigger | `workflow.execute` | Exchange error propagates |
| 20 | `after_accept_hook` (drills only), then journal write; journal absent or write failure raises with the `orderLinkId` to reconcile | `workflow.execute` | `WorkflowError` after the order exists |
| 21 | Unique `order_link_id` in the journal (UNIQUE index) | `journal.py` | Second insert raises |

Gates 2 to 9 run before the CONFIRM gate on purpose, so a refusal does not depend
on the owner having typed the word first.

## 2. Fail-closed behaviour

| Condition | Result |
|---|---|
| `BYBIT_ENV` unset | Demo (default never reaches mainnet) |
| `BYBIT_ENV` unrecognised | Raises |
| UID pin missing | Raises |
| `submit` called without `environment` or `limits` | `SubmitError` |
| Stop price missing at the risk-budget gate | Refuses |
| Final check returns `None`, truthy non-`True`, or raises | Refuses |
| Kill switch file exists, even if empty | Refuses |
| Open-position count unreadable | Refuses |
| Journal missing after accept | `WorkflowError` naming the `orderLinkId` (order already on the exchange) |

## 3. Controls and test coverage

| Control | Tests |
|---|---|
| Demo-only lock | `test_orderpath.py`: mainnet refused, unknown name refused, lock runs before any exchange call, lock applied only in the shared checks; `test_submit.py::test_submit_refuses_a_mainnet_environment` |
| Environment resolution | `test_environment.py` (truth table, key/endpoint mismatches, missing UID); `test_transport_endpoint.py` |
| Account UID pin | `test_account.py` (accept, reject, missing); `test_orderpath.py::test_a_wrong_uid_is_refused`; `test_submit.py::test_submit_refuses_a_wrong_uid_before_the_confirm_gate` |
| Symbol allowlist | `test_account.py`; `test_orderpath.py`; `test_submit.py::test_submit_refuses_a_symbol_outside_the_allowlist` |
| Leverage cap | `test_orderpath.py` (above, at, zero); `test_sizing.py` |
| Daily loss cap | `test_orderpath.py` (at cap, below, percent binds, USDT binds); `test_submit.py`; `test_guard.py` |
| Open positions and size caps | `test_account.py`; `test_orderpath.py`; `test_submit.py` |
| Risk budget | `test_orderpath.py` (within, over, on the budget, missing stop) |
| HALT kill switch | `test_submit.py` (file present, absent, empty file halts); `test_preflight.py` (engaged halt fails) |
| Preflight pass file | `test_preflight.py` (written only on success, missing, expired, different limits, different account, TTL, survives `DRY_RUN` flip) |
| CONFIRM literal and fingerprint | `test_ticket.py`; `test_workflow.py::test_confirmation_exact_and_protected_order`, `::test_confirmation_rejects_whitespace`; `test_submit.py` (wrong word, changed plan) |
| `DRY_RUN` | `test_ticket.py`; `test_submit.py::test_submit_short_circuits_under_dry_run`; parsing (closed set, typo refuses): `test_dryrun_parse.py` |
| Final checks fail closed | `test_workflow.py` (none, truthy non-True, raises, blocks post); `test_submit.py::test_submit_refuses_when_a_final_risk_check_returns_none` |
| Capability | `test_capability.py` (bound to payload, expiry, no capability refused, only `submit` mints, mints only after CONFIRM check) |
| `after_accept_hook` / journal window | `test_workflow.py::test_the_after_accept_hook_runs_between_accept_and_journal`; drill evidence in `docs/evidence/` (kill drills) |
| `orderLinkId` uniqueness in journal | `test_journal.py::test_order_link_id_persisted_and_unique` |
| `orderLinkId` stable per plan, distinct per plan | `test_workflow.py::test_stable_plan_link_id_and_distinct_plan` |
| Every `submit` caller also calls the shared checks | `test_orderpath.py::test_every_module_that_calls_submit_also_calls_the_shared_checks` |
| Lost response recovered by `orderLinkId` lookup | `test_transport.py::test_a_lost_response_is_recovered_by_looking_up_the_order_link_id` |

## 4. Gaps noticed (not fixed here)

| # | Gap | Evidence |
|---|---|---|
| G1 | Closed by T-T1b (Maker, pending Checker; D17): `submit.submit` Gate 4 calls `ticket.check_ticket_fresh` after the DRY_RUN gates and the T-T1a duplicate lookup, before the workflow makes any exchange call (margin read, position-mode read, POST). It raises `TicketExpiredError` ("ticket expired (max age)" / "ticket expired (H4 open)") when `now - plan.created_utc` exceeds `TICKET_MAX_AGE_SECONDS` or `now` is at or past the first UTC H4 open (00/04/08/12/16/20) after `created_utc`. The parameter has no default: `cli._read_ticket_max_age` refuses `ticket --submit` and `confirm --submit` before any exchange call when it is unset or not a positive whole number, and `submit.submit` refuses when it is None. Age origin: `created_utc` stamped from the process clock by `build_plumbing_card` (ticket route) or the runner's `alerts.alerted_utc` (confirm route); no CLI argument sets it. `plan_fingerprint` unchanged. Stale entry price relative to market is not checked | `test_ticket_expiry.py` (both routes, zero POSTs on refusal); clock injected via `cli._utcnow` |
| G2 | Preflight pass is enforced only in `cli._cmd_ticket` (the plumbing path). `cli._cmd_confirm --submit` and `submit.submit` do not call `read_pass`. `LIMITS_ENFORCEMENT.md` names only `_cmd_ticket`, so the doc is accurate, but the claim "the order paths refuse without a current pass" in `preflight.py` is broader than the code | `grep read_pass src`: one call site, `cli.py:696` |
| G3 | The kill switch, daily-loss and position checks passed as `final_risk_checks` are supplied by the caller. `workflow.execute` requires three callables but cannot tell whether they are the real ones. Shared checks (`order_path_checks`) cover daily loss and positions, but the kill switch is only in this injected set | `workflow.py:69`, `cli.py` builds them |
| G4 | Closed for journalled orders (T-T1a, 2026-12-02): `submit.check_not_already_submitted` looks up the `orderLinkId` in the journal after the DRY_RUN gates and before the workflow makes any exchange call (margin read, position-mode read, POST), raising `DuplicateSubmissionError`. Both `ticket --submit` and `confirm --submit` go through `submit.submit`. The UNIQUE index remains the second line of defence. Still open: an order in the G6 window (accepted, not journalled) is not in the journal, so the lookup cannot see it; the exchange's own duplicate rejection is not tested | `test_submit.py` duplicate-submission tests (fake transport records zero calls); `test_journal.py` uniqueness |
| G5 | No test that `confirm --submit` calls `order_path_checks` in the CLI (the test covers modules that call `submit`, by source inspection) | `test_orderpath.py:219` |
| G6 | Journal write happens after the exchange accepts; a crash in that window leaves an unrecorded order. Mitigated by reconcile and the drill hook, not prevented | `workflow.py` comments; kill-drill evidence |
| G7 | Staged checks in the CLI paths are `lambda p: True` (session, bias, setup, risk), so `workflow.prepare` stages 1 to 4 do not add checks on these paths; the real checks are the shared ones | `cli.py:722-723` |
| G8 | Closed by T-F4 (Maker, pending Checker): the card label comes from `workflow.environment_label` using the resolved `Environment`: `[DEMO]`, `[MAINNET - WARNING: REAL FUNDS, LIVE ACCOUNT]`, prefixed by `[DRY RUN - no order will be sent]` under `DRY_RUN`, and `[ENVIRONMENT UNRESOLVED ...]` when no environment is passed (`Workflow.prepare` without one, or `confirm` when resolution fails). No hard-coded label | `workflow.py` `environment_label`, `ticket.review`, `test_card_label.py` |

Last verified against code: 2026-12-02
