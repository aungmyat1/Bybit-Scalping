**Verdict: PASS. T-F2 (D22) is accepted. There are no blocking findings and three non-blocking observations (O1 to O3).**

# Check: T-F2, the preflight gate in `_cmd_confirm`

Checker: temporary stand-in checker (D10/D12, ROLES.md section 2). I did not write this work.
Date: 2026-12-02. Branch `restructure`. HEAD is 62d93f0.
What I checked: the uncommitted change to `src/bybit_ai_exec/cli.py` and the untracked file `tests/test_submission_routes_preflight.py` (11 tests).
How I worked: no git write commands, no network calls, no orders, and I did not read `.env`. Mutations ran only on scratch copies (`chk_tf2/` in the session scratchpad).

## P1: Where the gate sits and how it behaves. PASS
- `git diff` changes `cli.py` in one place only: 10 added lines inside `_cmd_confirm`. Nothing else in the file changed.
- `git diff --quiet HEAD -- src/bybit_ai_exec/orderpath.py` exits 0, so `orderpath.py` matches HEAD.
- The gate is reached on every `--submit` path. Inside `_cmd_confirm` the order is:
  1. `if not args.submit` returns earlier, but that branch never submits.
  2. The account read, which returns 2 if it raises.
  3. `order_path_checks`.
  4. `read_pass`.
  5. The journal and the final checks.
  6. `submit_order`.
- No early return, exception handler or flag lets a run reach `submit_order` without passing `read_pass`.
- The error handling matches `_cmd_ticket` line for line: `except PreflightError`, then `refused: ...`, then the `limits sha256` and `uid_tail` lines, then `return 2`.
- **Difference from `_cmd_ticket` (acceptable):** in `_cmd_confirm` the gate runs *after* `order_path_checks`, while in `_cmd_ticket` it runs right after the imports. Both orders are fail-closed.
- T-F1 and T-F4 (62d93f0) are intact:
  - The card's `resolve_environment()` / `UNRESOLVED` block is unchanged.
  - `--submit` still calls `resolve_environment()` again inside the guarded block.
  - The full suite passes.

## P2: The account read before the refusal. PASS, recorded as observation O1
- `_read_account` (`cli.py` line 87) makes two calls:
  - `GET /v5/user/query-api`
  - `GET /v5/account/wallet-balance`
- Both are private reads. Neither can place, cancel or change an order, a position or a setting.
- `_cmd_ticket` makes the same read before its gate, and the gate needs `live_uid` to bind the pass to the account.
- So "refuse before any network call" is relaxed to "refuse before any write call".
- **Judgement:** acceptable. This is an observation, not a finding.
- **O1:** `_cmd_confirm` also makes an earlier public read (`_read_qty_step`) and calls `sync_clock`. Both existed before this change.

## P3: The tests. PASS, with observations O2 and O3
- **Route enumeration:** the AST scan finds every `_cmd_*` handler that calls `submit_order`, and the result is exactly `(_cmd_confirm, _cmd_ticket)`. A new route that submits would make this test fail.
- **Refusal tests:** they cover a missing pass, an expired pass and a pass for another UID, on both routes. Each asserts:
  - exit code 2
  - "preflight pass" in the error output
  - `reached == []`, meaning no submit happened
  - `FakeTransport.calls == []`
- **Valid pass:** reaches the stubbed `submit`, and the stubbed submit is called exactly once.
- **What the stubs hide:**
  - **O2:** `_read_account` is stubbed. So "zero transport calls" proves that no *order or other transport* call happens after the account read. It does not prove that no network call happens at all. That is consistent with P2.
  - `order_path_checks` is stubbed to allow, so the tests do not exercise how it interacts with the preflight gate. That is acceptable, because `orderpath` has its own tests and is unchanged.
  - Stubbing `submit.submit` hides nothing relevant. The gate under test sits before it.
- **O3:** the test file starts with a UTF-8 BOM (`EF BB BF`). It does not matter:
  - Python decodes source files as utf-8-sig.
  - `inspect.getsource` is only used on `cli`, not on this file.
  - All 11 tests pass.

  Removing the BOM is optional tidying.

## P4: Mutations on scratch copies. PASS

| Mutation | Result |
|---|---|
| Control (unmodified copy) | 11 passed |
| M1: remove `read_pass` from `_cmd_confirm` | 4 failed (source-order test plus 3 confirm refusals) |
| M2: remove `read_pass` from `_cmd_ticket` | 4 failed (source-order test plus 3 ticket refusals) |
| M3: move the confirm gate to after `submit_order` | 4 failed (source-order test plus 3 confirm refusals) |
| M4 (mine): keep the gate in confirm but swallow the error (drop `return 2`) | 3 failed (3 confirm refusals) |

Every mutation was checked with `diff`, and each one really changed the copy.

## P5: The full suite and the docs check. PASS
- `.venv\Scripts\python -m pytest tests -q`: 1249 passed.
- `scripts/check_docs.py`: 0 broken links, 0 orphan documents.
