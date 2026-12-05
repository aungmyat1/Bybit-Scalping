# D41 batch: T-T1c, T-I7/T-I8 (+ T-F5b preparation), FD-1b (prepared)

**Authority:** D41 (2026-12-05). **Roles:** DeepSeek is Maker; Codex is
Checker, one round per card plus reworks if it fails. Claude plans and
records verdicts.

**Order:** Card A (T-T1c), then Card B (T-I7/T-I8). Card C (FD-1b) does not
start until Card B passes the Checker **and** the owner approves the ledger
additions Card B proposes. T-T1d/T-T1e are a review document only:
[T-T1D_E_REVIEW.md](T-T1D_E_REVIEW.md).

Standing rules for every prompt below: demo only; never arm, confirm or
submit; never read `.env` or keys; no network; do not edit `specs/`, gate
thresholds or existing rows of `docs/evidence/trials.jsonl`; do not append
to the trial ledger; do not commit; report test output as printed; do not
mark your own work checked.

---

## Card A: T-T1c-journal-required

`submit()` (`src/bybit_ai_exec/submit.py:177`) accepts `journal=None`, and
`check_not_already_submitted` (line 153) then skips the duplicate lookup, so
the duplicate guard fails open. Only tests pass `None` today.

| # | Acceptance |
|---|---|
| A-1 | `submit(journal=None)` raises a named refusal before any client call (margin read, position-mode read or POST) |
| A-2 | Test with a recording fake transport: zero calls when the journal is absent |
| A-3 | `check_not_already_submitted(plan, None)` also refuses (fail closed) |
| A-4 | Existing tests that passed `None` now pass a real or temporary journal; no test is deleted to make the suite pass |
| A-5 | Reverting the check makes the new test fail (state how this was shown) |
| A-6 | Scope: `submit.py`, its tests, and test fixtures only; no change to arming, confirmation, the demo guard or the CLI |

### Prompt A1: DeepSeek (Maker)

```
You are the Maker for T-T1c (authority D41). Read AGENTS.md,
docs/05-operations/TOKEN_POLICY.md, D41 in docs/01-charter/DECISIONS.md and
Card A in docs/06-plans/cards/D41_CARDS.md. Build exactly Card A (A-1 to
A-6). Standing rules are in the card header.

Report (file outside the repo, give its path): start and end HEAD and
`git status --short`; the diff; how A-5 was shown; full output of
`.venv\Scripts\python -m pytest tests -q` and `python scripts/check_docs.py`;
the trials.jsonl SHA-256 at start and end. End with READY FOR CHECK and
"This is not a PASS."
```

### Prompt A2: Codex (Checker)

```
You are the Checker for T-T1c (D41). Read the Maker report in full first:
<PATH>. Verify from the repository against Card A (A-1 to A-6) in
docs/06-plans/cards/D41_CARDS.md. No fixes, no commits, no writes to the
repository; scratch in a temp directory, deleted at the end (say so if
refused). Record HEAD, `git status --short` and the trials.jsonl SHA-256 at
start and end. Run the full suite in the real working tree. Try to make a
journal-less submit reach the fake transport by any public path. Return
PASS, FAIL (criterion) or BLOCKED per criterion, with commands and output.
```

---

## Card B: T-I7-accounting-inventory + T-I8-v2-caller-stress (+ T-F5b preparation)

Starts after Card A passes.

**T-I7.** Every evaluation entry point must either write a trial row or be
explicitly labelled non-trial. Known gaps (audit M-EDGE-SOP-OPT-01):
`b1_walkforward._choose_cell` scores 27 cells per train window with no
ledger row; the walk-forward CLI has no accounting hook;
`backtest_trend.py`, `scalping_feasibility.py` and `three_methods_v0.py`
expose `--no-ledger`.

**T-I8.** `backtest_trend.py:411` passes the unstressed mean and bootstrap
bound into `gates.v2_net_expectancy`. The gate validates
`cost_multiplier` but never applies it to the numbers it receives (its
docstring says the multiplier applies to measured cost). Fix the caller so
V2 judges per-trade R recomputed at 1.5x the round-trip cost. The gate's
thresholds and `V2_COST_MULTIPLIER` stay unchanged. Record in the report
output that B1 results omit funding.

**T-F5b preparation.** The fix will produce trial rows that do not yet
exist. The Maker writes them to a **proposal file**, not the ledger.

| # | Acceptance |
|---|---|
| B-1 | An inventory table (in the report and in `docs/evidence/ACCOUNTING_INVENTORY.md`) lists every script and library entry point that evaluates a strategy, with: counted / non-trial label / gap |
| B-2 | Every gap is closed: either a ledger hook (writing to a path the caller passes, default the real ledger) or a `NON_TRIAL` label printed in the output with the reason. `--no-ledger` runs print `NON_TRIAL: not counted` in the report header |
| B-3 | Walk-forward cell selection is countable: `_choose_cell` evaluations can be emitted as trial records (one per cell per train window) through the same hook; the selection rule and result are unchanged (trade-identical on BTC/ETH/SOL, shown by test or by comparing outputs) |
| B-4 | V2 receives stressed inputs: mean and bootstrap lower bound recomputed from per-trade R at `V2_COST_MULTIPLIER` x round-trip cost. A test shows a candidate that passes at 1.0x and fails at 1.5x is rejected |
| B-5 | `gates.py` thresholds, `V2_COST_MULTIPLIER`, `specs/` and existing `trials.jsonl` rows are unchanged; trials.jsonl hash identical at start and end |
| B-6 | T-F5b proposal: `docs/evidence/T-F5B_PROPOSED_ROWS.jsonl` (rows in the ledger's exact schema, generated by code from stored data, not hand-written) plus `docs/evidence/T-F5B_PROPOSAL.md` stating how many rows, which runs, the effect on the trial count N used by the DSR, and the command that would append them. Nothing is appended |
| B-7 | Funding omission is stated in the B1 report output |
| B-8 | Tests for B-2, B-3, B-4, B-6 use synthetic fixtures or temporary ledgers only |

### Prompt B1: DeepSeek (Maker)

```
You are the Maker for T-I7/T-I8 with T-F5b preparation (authority D41).
Start only after T-T1c has a Codex PASS. Read AGENTS.md,
docs/05-operations/TOKEN_POLICY.md, D41, Card B in
docs/06-plans/cards/D41_CARDS.md and docs/evidence/AUDIT_M-EDGE-SOP-OPT-01.md.
Build Card B (B-1 to B-8). Standing rules are in the card header; in
particular never append to docs/evidence/trials.jsonl, only write the
proposal file.

Report (file outside the repo, give its path): start and end HEAD and
status; files changed with reasons; the inventory table; the B-3
trade-identity evidence; the B-4 test; the B-6 proposal summary (row count,
N before and after); full pytest and check_docs output; trials.jsonl
SHA-256 at start and end. End with READY FOR CHECK and "This is not a PASS."
```

### Prompt B2: Codex (Checker)

```
You are the Checker for T-I7/T-I8 (D41). Read the Maker report in full
first: <PATH>. Verify from the repository against Card B (B-1 to B-8) in
docs/06-plans/cards/D41_CARDS.md. No fixes, no commits, no repository
writes; temp scratch deleted at the end. Record HEAD, status and the
trials.jsonl SHA-256 at start and end. Search independently for evaluation
entry points the inventory missed. Regenerate the T-F5b proposal file from
the stated command into scratch and diff it. Confirm V2 thresholds and
V2_COST_MULTIPLIER are unchanged. Run the full suite in the real working
tree. Return PASS, FAIL (criterion) or BLOCKED per criterion. PASS does not
approve appending the proposed rows; that is the owner's decision.
```

---

## Card C: FD-1b, BTC B1 only (prepared; not started)

**Start condition (all required):** Card B Codex PASS; owner approval of
the T-F5b rows; owner "go FD-1b". Refresh and forward testing are not part
of this card.

**Scope.** Real-data development run of the funnel (FD-1a tooling, D34) on
**BTCUSDT H4 B1 only**, development data before the D39 seal cut-off.
Stage 1 currently reports `trades_n = None`; FD-1b supplies per-trade
results so the D39 floor (30 trades) and the D39 descriptive metrics can be
computed.

| # | Acceptance |
|---|---|
| C-1 | Per-trade records (entry/exit time, side, gross R, cost R, net R, bars held) for every evaluated cell, written to a run output file with its 01A dataset identity and code revision |
| C-2 | Stage 1 `trades_n` is the count of those records; the 30-trade floor is applied from config v2; cells below it report INSUFFICIENT_SAMPLE |
| C-3 | Descriptive PF / WFE / MC drawdown are computed from the per-trade R and labelled not-gates (D39) |
| C-4 | Every evaluated cell is a ledger trial through the Card B hook (rows appended only as the owner approved) |
| C-5 | No sealed bar is read (`refuse_sealed` holds); no ETH/SOL, no other family, no parameter outside the frozen 27-cell grid |
| C-6 | Funding omission stated; no verdict beyond the gate outputs; no verification (T-X9) run |

Prompts for Card C are written when its start condition is met.
