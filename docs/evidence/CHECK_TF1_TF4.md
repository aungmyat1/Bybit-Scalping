# Checker report: T-F1-dryrun and T-F4-card-label

**Verdict: FAIL (K3). K1, K2, K4, K5 PASS. Do not accept T-F4 until the `_cmd_confirm` defect below is fixed and a CLI-level test covers it.**

Checker: temporary stand-in (D10/D12), did not write the work. Date: 2026-12-02. Subject: uncommitted diff on branch `restructure` over HEAD `e783608`. No orders, no network, `.env` not read, no git writes.

## K1 T-F1 DRY_RUN parsing: PASS
- `limits.parse_dry_run`: `None` (and empty/whitespace, which `_env` treats as unset) -> True; `strip().lower()` in `1/true/yes` -> True, in `0/false/no` -> False; anything else raises `LimitsError` naming `DRY_RUN`.
- `Limits.from_env` is the only parser: `grep DRY_RUN src scripts` finds no other parse (remaining hits are messages/docstrings and `submit.py`/`ticket.py` reading `limits.dry_run`). All CLI limit loads (`cli.py:141, 270, 481, 599`) and `account.AccountLimits.from_env` go through `Limits.from_env`.
- `tests/test_dryrun_parse.py` covers true/false sets with case and whitespace, unset/empty, 17 invalid values.

## K2 T-F4 card label: PASS (logic)
- `workflow.environment_label` uses `Environment.name`: demo `[DEMO]`, mainnet `[MAINNET - WARNING: REAL FUNDS, LIVE ACCOUNT]`, dry run prefix `[DRY RUN - no order will be sent]`, `None` -> `[ENVIRONMENT UNRESOLVED ...]`, other names -> `[UNKNOWN ENVIRONMENT ...]`.
- `grep "\[MAINNET\]" src` finds no hard-coded label. Demo card tests assert `MAINNET` absent, dry and non-dry.
- Note: `test_label_follows_the_real_resolver` may `skip` if the fixture is incomplete; it is not a strong check.

## K3 Side effects: FAIL
**Defect:** `_cmd_confirm` calls `resolve_environment()` at `cli.py:314`, but the same function also has `from .environment import resolve_environment` at `cli.py:363`. That later import makes `resolve_environment` a local name for the whole function, so line 314 raises `UnboundLocalError` (a `NameError`). The `except EnvironmentError` and `except TicketError` handlers do not catch it.
Evidence: `'resolve_environment' in cli._cmd_confirm.__code__.co_varnames` -> `True`.
Effect: `confirm` crashes with a traceback every time it gets as far as printing the card. It fails closed (no `--submit` gets further than before), but the command is broken. No test runs `_cmd_confirm` up to the card, so the suite does not catch this.
Fix (Maker): remove the redundant local import at `cli.py:363` (the module already imports it at line 17), and add a test that runs `_cmd_confirm` through the card.
- No network: `resolve_environment` only reads the environment mapping (no transport/HTTP).
- Cannot widen `--submit`: the `--submit` path still resolves again and runs `order_path_checks`; only the display uses `card_env`.
- `test_workflow.py` changes (2): `[MAINNET]` -> `[ENVIRONMENT UNRESOLVED`. This is justified because `prepare()` is called without an environment and the old label was the G8 defect. The assertions are just as strict.
- `orderpath.py`: `git diff --quiet HEAD -- src/bybit_ai_exec/orderpath.py` -> unchanged (D18 holds).

## K4 Mutations (scratch copies; tests: dryrun_parse, card_label, workflow, ticket)
| Mutation | Result |
|---|---|
| Control (unmodified) | 96 passed |
| M1 restore old `DRY_RUN` parse | 17 failed |
| M2 restore hard-coded `[MAINNET]` card | 10 failed |
| M3 (own) add `off` to false set | 2 failed |
| M4 (own) demo label -> `[MAINNET]` | 4 failed |

All mutants were caught. PASS.

## K5 Docs and suite: PASS
- `ORDER_PATH.md` `DRY_RUN` row and G8 row, and `CONFIG_ENV.md` rule 8, match the code. G8 says "pending Checker", which is still true.
- `.venv\Scripts\python -m pytest tests -q`: 1 failed, 1238 passed. The only failure is `test_submission_routes_preflight.py::test_route_reads_pass_before_submit[_cmd_confirm]` (T-F2, expected).
- `scripts/check_docs.py`: 0 broken links, 0 orphans.

## Round 2 (after the Maker's fix)

**Verdict: PASS. The K3 defect is fixed, and K1, K2, K4 and K5 still pass.**

1. **No UnboundLocalError.** The local import is gone from `_cmd_confirm`, and `'resolve_environment' in cli._cmd_confirm.__code__.co_varnames` is now `False`. The other local imports, at `cli.py:470` and `:577`, are in `_cmd_preflight` and `_cmd_ticket`, where they do no harm.
2. **The new test covers the defect.** `test_card_label.py::test_cmd_confirm_renders_the_resolved_label` runs `cli._cmd_confirm` with a test database. `BybitTransport` is patched to raise, so there is no network, and the environment comes from monkeypatched env vars. The test asserts `rc == 0` and that the expected label line is printed, for both dry and non-dry runs.
   - Scratch copy `r2_M0_localimport` (the local import restored): the test fails 2 of 2 parametrizations, with `UnboundLocalError` at `cli.py:314`.
3. **Re-run of the earlier checks.** With the new test included:

   | Run | Result |
   |---|---|
   | Control | 98 passed |
   | M1 (old parse restored) | 17 failed |
   | M2 (hard-coded `[MAINNET]` restored) | 12 failed |
   | M3 (`off` added to the false set) | 2 failed |
   | M4 (demo label changed to `[MAINNET]`) | 6 failed |

   No `[MAINNET]` or second `DRY_RUN` parser was reintroduced. `orderpath.py` is unchanged from HEAD.
4. **Full suite and docs check.**
   - Full suite: 1 failed, 1240 passed. The one failure is the expected T-F2 test, `test_submission_routes_preflight.py::test_route_reads_pass_before_submit[_cmd_confirm]`.
   - `check_docs.py`: 0 broken links and 1 orphan. The orphan is this report, which nothing links to yet. A docs owner needs to link it from the evidence index (the Checker may only create this file).
