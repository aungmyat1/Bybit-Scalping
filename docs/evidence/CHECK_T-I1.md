# CHECK T-I1-b1-adapter

Card: [T-I1_PROMPT.md](../06-plans/cards/T-I1_PROMPT.md). Authority: D38.
Maker: Claude Code (owner instruction). Checker: Codex.

## Round 1 (Codex, 2026-12-04, HEAD `b1badb0` + working tree): FAIL (T-04, T-05)

Maker report SHA-256 `caea74c4…76c4`. Full suite: 1717 passed. Docs
check: 0/0. T-01, T-02, T-03, T-06 and T-07 pass. trials.jsonl is
unchanged (`ae301c39…b8c2`).

| # | Defect |
|---|---|
| T-04 | The contract test catches every exception and accepts zero returned results; `vwap_bounce` raises on both fixtures (no `volume`), so its return contract was never checked |
| T-05 | The runner guard checks only `decision` and `reason_code`; an object carrying just those two passes the guard and then raises on the missing `detail` |

Disclosed limitation: a B1 TICKET records a TRANSPORT_ERROR fault because
alerts need a fixed target. Codex: no conflict with T-I1; out of scope.

Scratch cleanup refused by tool policy: `%TEMP%\T-I1-check-8uy7gxl2`.


## Round 2 (Codex, 2026-12-04, HEAD `b1badb0` + working tree): FAIL (T-05)

Read the Maker report in full before repository review. Its SHA-256 matches
`8746b212c1c5da6c7c18fddd4f86620919a91e3c6b250972d907b1a28abec19b`.
One Checker run, no sub-agents. No fixes, commits, network, arming, confirmation
or submission. All runner probes use synthetic fixtures and temporary SQLite stores.

| Criterion | Verdict | Repository evidence |
|---|---|---|
| T-01 | PASS | Full suite and docs check outputs below. |
| T-02 | PASS | Only implementation changes are operate.py, runner.py and the new tests/test_t_i1_b1_adapter.py; card and round-1 evidence are disclosed planner edits. Frozen strategy, specs, gates, data, ledger and order path unchanged against HEAD. |
| T-03 | PASS | Both real-registry Runner.run_cycle fixture tests pass: NO_SETUP and TICKET are recorded without exception. |
| T-04 | PASS | All eight registered rules return on at least one compatible fixture; vwap_bounce returns on VolumeBar fixtures. The real contract test rejects an in-memory always-raising vwap_bounce replacement. |
| T-05 | FAIL | The round-1 missing-detail probe is fixed, but malformed result attributes or a malformed TICKET setup can still raise outside the guard instead of recording BLOCKED + SPEC_MISMATCH. |
| T-06 | PASS | Fixture parity and verbatim reason tests pass; the trending walk compares nine actual setups. The test uses the same scan arguments and growing-prefix call shape as scripts/backtest_trend.py. |
| T-07 | PASS | HEAD remains b1badb0dc2a2f490afaca5787621c4b885981ca7; Maker report ends READY FOR CHECK / This is not a PASS. |

### Commands and output

`.venv\Scripts\python.exe -m pytest tests/test_t_i1_b1_adapter.py -q`

```text
.........................                                                [100%]
25 passed in 4.35s
```

`.venv\Scripts\python.exe scripts/check_docs.py`

```text
0 broken link(s), 0 orphan document(s)
```

Independent probes were run with PowerShell here-strings piped to
`.venv\Scripts\python.exe -`, importing test_runner.make_runner/watch and
calling runner.open(), runner.run_cycle(), runner.close() against scratch stores.
The following output is from the actual probes (not inferred from Maker tests):

```text
CONTRACT ema_pullback breakout=ScanResult/NO_SETUP, flat=ScanResult/NO_SETUP, volume_bars=ScanResult/NO_SETUP
CONTRACT failed_daily_level breakout=ScanResult/NO_SETUP, flat=ScanResult/NO_SETUP, volume_bars=ScanResult/NO_SETUP
CONTRACT hourly_box_sweep breakout=ScanResult/BLOCKED, flat=ScanResult/BLOCKED, volume_bars=ScanResult/BLOCKED
CONTRACT opening_range_fade breakout=ScanResult/NO_SETUP, flat=ScanResult/NO_SETUP, volume_bars=ScanResult/NO_SETUP
CONTRACT reversal_zone breakout=ScanResult/NO_SETUP, flat=ScanResult/NO_SETUP, volume_bars=ScanResult/NO_SETUP
CONTRACT sweep_continuation breakout=ScanResult/NO_SETUP, flat=ScanResult/NO_SETUP, volume_bars=ScanResult/NO_SETUP
CONTRACT trend_following breakout=ScanResult/TICKET, flat=ScanResult/NO_SETUP, volume_bars=ScanResult/NO_SETUP
CONTRACT vwap_bounce breakout=raises AttributeError, flat=raises AttributeError, volume_bars=ScanResult/NO_SETUP
MUTATION: rejected: vwap_bounce raised on every fixture; contract unchecked
PROBE round1 BLOCKED ['spec_mismatch']
PROBE detail_none BLOCKED ['spec_mismatch']
PROBE missing_setup BLOCKED ['spec_mismatch']
PROBE string_decision BLOCKED ['spec_mismatch']
PROBE string_reason BLOCKED ['spec_mismatch']
PROBE ticket_missing_setup BLOCKED ['spec_mismatch']
PROBE ticket_invalid_setup EXCEPTION AttributeError 'object' object has no attribute 'entry'
PROBE raising_detail EXCEPTION ValueError malformed result detail
PARITY flat signals 0
PARITY breakout signals 0
PARITY trending signals 9
```

Reproduction of the two T-05 failures, using the same runner helpers:

```python
from types import SimpleNamespace
from bybit_ai_exec.scan import Decision, ReasonCode

bad = SimpleNamespace(decision=Decision.TICKET,
    reason_code=ReasonCode.SETUP_FOUND, detail="bad setup", setup=object())
runner, _ = make_runner(tmp_path, rule=lambda bars: bad)
runner.open(watch_items=[watch()])
runner.run_cycle()  # AttributeError: 'object' object has no attribute 'entry'

class BrokenDetail:
    decision = Decision.NO_SETUP
    reason_code = ReasonCode.NO_SETUP
    setup = None
    @property
    def detail(self):
        raise ValueError("malformed result detail")

runner, _ = make_runner(other_tmp_path, rule=lambda bars: BrokenDetail())
runner.open(watch_items=[watch()])
runner.run_cycle()  # ValueError: malformed result detail
```

The guard at runner.py:262-265 evaluates attributes outside exception handling;
its setup check only checks attribute presence. A TICKET with setup=object()
passes it, then runner.py:285 dereferences setup.entry. The second reproduction
uses SETUP_FOUND as the reason and independently confirms the same exception.
The Maker report mentions additional missing-field test cases, but the actual
new test file's wrong-type parametrization contains only tuple, None, string,
list and dict cases; the missing-field cases above were independently exercised.

Generated-doc verification: loaded scripts/update_status.py with importlib,
called render(), wrote its result only under scratch, and used
 difflib.unified_diff against docs/STATUS.md. Output:

```diff
--- working STATUS
+++ scratch regenerated STATUS
@@ -2,9 +2,9 @@
 
 Generated by `scripts/update_status.py`. Do not hand-edit.
 
-- Generated: 2026-12-04 13:12 UTC
-- Git HEAD: `62fbfb6` (dirty)
-- Tests collected: 1689
+- Generated: 2026-12-04 16:10 UTC
+- Git HEAD: `b1badb0` (dirty)
+- Tests collected: 1717
 - Journal: `trades.db` - tables: preflight_probe, trades
 - Last read-only verification: 2026-11-30 12:36 UTC
```

Working-tree STATUS was not regenerated, per the owner instruction.
Main scratch `C:\Users\aungp\AppData\Local\Temp\T-I1-R2-check-vgnr46v5`
was deleted successfully. The second reproduction printed the expected
AttributeError, then exited 1 during cleanup with PermissionError / WinError 32
for its still-open s.db. A native PowerShell cleanup retry was rejected by tool
policy (blocked by policy). Residual scratch:
`C:\Users\aungp\AppData\Local\Temp\T-I1-R2-repro-8viumhqr`.

This FAIL does not accept T-I1 and authorizes no session, arming or order-path change.


Full suite command: `.venv\Scripts\python.exe -m pytest tests -q` (exit 0).
Output below joins the streamed progress chunks into their original lines:

```text
........................................................................ [  4%]
........................................................................ [  8%]
........................................................................ [ 12%]
........................................................................ [ 16%]
........................................................................ [ 20%]
........................................................................ [ 25%]
........................................................................ [ 29%]
........................................................................ [ 33%]
........................................................................ [ 37%]
........................................................................ [ 41%]
........................................................................ [ 46%]
........................................................................ [ 50%]
........................................................................ [ 54%]
........................................................................ [ 58%]
........................................................................ [ 62%]
........................................................................ [ 67%]
........................................................................ [ 71%]
........................................................................ [ 75%]
........................................................................ [ 79%]
........................................................................ [ 83%]
........................................................................ [ 88%]
........................................................................ [ 92%]
........................................................................ [ 96%]
.............................................................            [100%]
1717 passed in 336.23s (0:05:36)
```

Start and end command: `git rev-parse HEAD; git status --short;
Get-FileHash docs/evidence/trials.jsonl -Algorithm SHA256`.
Both start and end report:

```text
b1badb0dc2a2f490afaca5787621c4b885981ca7
 M docs/06-plans/cards/T-I1_PROMPT.md
 M src/bybit_ai_exec/operate.py
 M src/bybit_ai_exec/runner.py
?? docs/evidence/CHECK_T-I1.md
?? tests/test_t_i1_b1_adapter.py
SHA256 AE301C399C50633B88083C95E47DD04FDE32ADF058D2C1AEF8FF6F5E57A9B8C2 docs/evidence/trials.jsonl
```

`git diff --name-only HEAD -- src` lists only operate.py and runner.py.
`git diff --cached --name-only` is empty. `git diff --exit-code HEAD --
specs data docs/evidence/trials.jsonl src/bybit_ai_exec/strategy/trend_following.py`
exits 0 with no differences. Git emitted routine LF-to-CRLF warnings for the
card and operate.py during diff commands.

`Get-FileHash docs/STATUS.md -Algorithm SHA256` before and after scratch rendering:
`BA27B316C9C092C1F54F24CED7A80AAD20DFF1975FEF2E55F4C5E0D6E0080D77`.
Docs check after adding Checker evidence again printed
`0 broken link(s), 0 orphan document(s)` (exit 0).

Checker changed only this evidence file, appending round 2 and retaining the
planner's round-1 record. Final verdict: **FAIL (T-05)**.

## Round 3 (Codex, 2026-12-04, HEAD `b1badb0` + working tree): FAIL (T-05)

Maker report SHA-256 `06af827f…5e63d`. Full suite: 1722 passed. Docs
check: 0/0. T-01 to T-04, T-06 and T-07 pass. Both round-2 reproductions
are fixed. trials.jsonl and STATUS.md are unchanged.

| # | Defect |
|---|---|
| T-05 | The guard checks the Decimal type but not finiteness: a TICKET setup with stop `NaN` or entry `Infinity` raises `CostError` in `check_stop_viability`. `_CheckedResult` keeps the original setup, and entry/stop are read again after the guard, so a property that raises on a later read escapes (`runner.py:313`) |

Codex returned the report in its reply, as asked; the planner recorded it here.

## Round 4 (Codex, 2026-12-05, HEAD `b1badb0` + working tree): **PASS**

Maker report SHA-256 `f2cab288…247c7`. All of T-01 to T-07 pass. Full
suite: 1726 passed. Docs check: 0/0. All probes from rounds 1-3 end in
BLOCKED + SPEC_MISMATCH, as do further probes (sNaN stop, zero entry,
negative stop, equal entry and stop), with no exception escaping
`run_cycle`. The changing-entry case gives TICKET with a contained
TRANSPORT_ERROR fault (alerts need a target). Exposure and size callback
failures are contained as RISK_CHECK_ERROR. trials.jsonl is unchanged
(`ae301c39…b8c2`).

**T-I1 is accepted.** This authorizes no session arming, confirmation or
order-path change. Open item (its own card if wanted): alerts and position
management for trailing-exit (B1) setups.

Scratch cleanup refused by tool policy:
`%TEMP%\T-I1-R4-check-718952e2e9df4e78bc5b71514ade2129`.
