# Limits enforcement

Source: the Stage 1 readiness task, T1. The rule this document exists to
satisfy: **no documented limit without enforcement.** A limit that is declared
and never checked is worse than a duplicate, because it reads as protection.

Every row names where the limit is declared, the function that refuses when it
is breached, and the test that proves the refusal. A row with no enforcing call
site is deleted from `limits.py` and from the docs, not left in place.

## The essential limits

These are the ones the readiness task names as mandatory. All are enforced.

| Limit | Declared in | Enforced at | Test |
|---|---|---|---|
| Demo only | `environment.resolve_environment` | `orderpath.assert_demo_environment` (called by `orderpath.order_path_checks`, which `submit.submit` requires); also runs before any exchange call in `cli._cmd_ticket` | `test_orderpath.py::test_a_mainnet_environment_is_refused`, `::test_the_checks_refuse_a_mainnet_environment`, `::test_the_demo_lock_runs_before_any_exchange_call` |
| Literal CONFIRM as a barrier | `capability.py` | `transport.call` refuses `POST /v5/order/create` without a capability minted by `workflow.execute` after the CONFIRM check | `test_capability.py::test_order_creation_without_a_capability_is_refused`, `::test_only_submit_mints_a_capability`, `::test_the_workflow_mints_only_after_the_confirm_check` |
| Risk budget 0.5% | `limits.Limits.risk_frac` | `orderpath.order_path_checks` (`risk_budget`), which needs the stop price and refuses without it | `test_orderpath.py::test_a_size_over_the_budget_is_refused`, `::test_a_missing_stop_refuses_rather_than_passing` |
| Preflight is a requirement | `preflight.py` | `preflight.write_pass` on success; `cli._cmd_ticket` calls `read_pass` before submitting | `test_preflight.py::test_a_missing_pass_is_refused`, `::test_an_expired_pass_is_refused`, `::test_a_pass_taken_under_different_limits_is_refused` |
| Journal is required | `workflow.py` | `workflow.execute` refuses to submit without a journal, so no order can become an orphan | `test_submit.py::test_submit_reaches_the_workflow_and_sends_the_expected_parameters` |
| Account UID pin | `limits.Limits.expected_uid` | `account.verify_account` via `orderpath.order_path_checks` | `test_orderpath.py::test_a_wrong_uid_is_refused`, `::test_a_missing_uid_is_refused` |
| Symbol allowlist | `limits.Limits.allowed_symbols` | `account.check_symbol` via `orderpath.order_path_checks` | `test_orderpath.py::test_a_symbol_outside_the_allowlist_is_refused` |
| Risk per trade 0.5% | `limits.Limits.risk_frac` | `ticket.size_ticket` (quantity is derived, never passed) | `test_ticket.py`, `test_sizing.py` |
| Stop distance defines size | — | `ticket.size_ticket` divides by `ticket.stop_distance` | `test_ticket.py::test_size_is_derived_from_the_risk_budget` |
| 1 open position | `limits.Limits.max_open_positions` | `account.check_open_positions` via `orderpath.order_path_checks`; also `operate.make_session_guard` per cycle | `test_orderpath.py::test_an_open_position_at_the_cap_is_refused`, `test_operate.py` |
| Max order notional | `limits.Limits.max_order_usdt` | `account.check_order_size` via `orderpath.order_path_checks` | `test_orderpath.py::test_an_order_above_the_notional_cap_is_refused` |
| Max order quantity | `limits.Limits.max_order_qty` | `account.check_order_size` via `orderpath.order_path_checks` | `test_orderpath.py::test_an_order_above_the_quantity_cap_is_refused` |
| Daily realised loss cap | `limits.Limits.max_daily_loss_usdt` + `max_daily_loss_pct` | `limits.Limits.effective_daily_loss_usdt` (lower of the two) via `orderpath.order_path_checks`; also `submit.make_daily_loss_check` and `operate.make_session_guard`. The manual paths read the realised loss from the journal via `cli._closed_trades_today`, so the cap is not inert | `test_orderpath.py::test_the_percentage_cap_binds_before_the_usdt_cap`, `::test_a_larger_account_makes_the_usdt_cap_bind`, `test_lifecycle.py::test_the_daily_loss_cap_refuses` |
| Leverage ≤ 10x, isolated | `limits.Limits.max_leverage` | `sizing.assert_leverage` via `orderpath.order_path_checks`, `workflow.prepare`, `transport.set_isolated` | `test_orderpath.py::test_leverage_above_the_cap_is_refused`, `test_sizing.py` |
| HALT kill switch | `submit.kill_switch_path` | `submit.make_kill_switch_check` (existence, not content) | `test_submit.py::test_the_kill_switch_refuses_while_the_file_exists`, `::test_an_empty_kill_switch_file_still_halts` |
| Literal CONFIRM | `workflow` | `ticket.confirm` then `workflow.execute` | `test_submit.py::test_submit_refuses_a_wrong_confirmation_word` |

## The session-level limits

These bound a session rather than a single order. All are enforced in
`guard.evaluate`, which `operate.make_session_guard` calls every cycle with the
values from the full `Limits` object.

| Limit | Declared in | Enforced at | Test |
|---|---|---|---|
| Consecutive losses → halt | `limits.Limits.max_consecutive_losses` | `guard.evaluate` (`HaltReason.CONSECUTIVE_LOSSES`) | `test_guard.py`, `test_operate.py` |
| Loss-halt cooldown | `limits.Limits.loss_halt_hours` | `guard.evaluate` (measured from the last loss; fails closed without a clock) | `test_guard.py` |
| Consecutive violations → halt | `limits.Limits.max_consecutive_violations` | `guard.evaluate` (`HaltReason.CONSECUTIVE_VIOLATIONS`) | `test_guard.py`, `test_operate.py` |
| Trades per session | `limits.Limits.max_trades` | `guard.evaluate` (`HaltReason.MAX_TRADES`) | `test_guard.py`, `test_operate.py` |
| DRY_RUN | `limits.Limits.dry_run` | `ticket.confirm` and `submit.submit` (two independent gates) | `test_submit.py`, `test_ticket.py` |

## The cost limits

These are properties of a setup, not of the account, so they are enforced where
a setup is evaluated.

| Limit | Declared in | Enforced at | Test |
|---|---|---|---|
| Minimum stop width | `limits.Limits.min_stop_frac` | `runner.Runner._scan_one` (blocks `COST_TOO_HIGH`); `spec.Spec` refuses a spec whose floor is below the cost model's requirement | `test_runner.py`, `test_spec.py` |
| Maximum cost in R | `limits.Limits.max_cost_r` | `costs.check_stop_viability` via `runner.Runner._scan_one` | `test_runner.py`, `test_costs.py` |

## What was fixed to make this table true

The audit found four limits with no enforcing call site and one that was never
read from the `Limits` object at all:

| Limit | State before | Fix |
|---|---|---|
| `max_consecutive_losses` | declared, documented in README, never checked | implemented in `guard.evaluate` with a cooldown; threaded through `make_session_guard` |
| `max_consecutive_violations` | declared, never checked | threaded through `make_session_guard` |
| `max_trades` | declared, never checked | threaded through `make_session_guard` |
| `max_daily_loss_pct` | declared, never checked | `effective_daily_loss_usdt` takes the lower of it and the USDT cap |
| `max_leverage` | declared, never read from `Limits` | passed from `submit` → `workflow.prepare` → `assert_leverage` |

And one structural defect, which is the reason this document exists:

| Defect | State before | Fix |
|---|---|---|
| The `confirm --submit` path enforced none of the demo lock, the account pin, the symbol allowlist, the leverage cap or the daily-loss cap | the session path enforced all five; the path that could actually submit enforced none | `orderpath.order_path_checks` is now required by `submit.submit`, and `test_orderpath.py` scans the package for a submit call site that does not import it |

## How to keep this table true

`tests/test_orderpath.py::test_every_module_that_calls_submit_also_calls_the_shared_checks`
fails if a new module reaches `submit` without the shared checks. That is the
guard against the defect recurring, and it is a structural test rather than a
behavioural one because the defect was a missing call, not a wrong answer.
