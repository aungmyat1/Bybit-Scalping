# Merge readiness: branch `restructure`

Status: assessment of 2026-12-02 by the PM and Planner. Nothing was merged or pushed. Demo only.

## 1. Verified facts

| Check | Result |
|---|---|
| Branch | `restructure` |
| Head at start of this work | `5fd3525` ("backtest(): O(n) rewrite with the original kept as a test-only reference"); working tree clean |
| Relation to `master` | `master` is `e66bf3f`, an ancestor; `restructure` is 10 commits ahead and 0 behind; a fast-forward is possible |
| Conflicts | `git merge-tree --write-tree master restructure` reports none |
| Size | 163 files, 8794 insertions, 385 deletions (mostly documents, specs, scripts and tests) |
| Tests | `python -m pytest tests -q`: **1182 passed in 57.49 s** |
| Documentation check | `python scripts/check_docs.py --orphans` run after the last commit: 0 broken links, 0 orphans (re-run after this work, see the commit message of the commit that adds this file) |
| Order path touched? | No. Changed `src/` files are `b1_walkforward.py`, `signal_log.py` (new), `gates.py` (report-only PBO added), docstring path updates in `execution.py`, `guard.py`, `management.py`, `session.py`, `sizing.py`, `windows.py` and `strategy/*.py`. `orderpath.py`, `workflow.py`, `submit.py`, `cli.py`, `ticket.py`, `account.py`, `limits.py` are unchanged |
| Frozen artefacts | `specs/b1-btcusdt-h4-v1.json` pin `d84db3b4...1dae` matches its `.sha256`; `docs/evidence/trials.jsonl` has 121 rows and was only appended to |
| Preflight and exchange | Not run in this assessment (no credentials read, no network). The branch changes no connectivity or order code |

## 2. Recommendation

**Ready to merge as a documentation, tooling and evidence release, by fast-forward, after the owner reviews it.** It
adds the restructure, the reference docs, the three-methods evidence, the B1 forward machinery and the faster
backtest. It does not change what the order path does, so it neither fixes nor worsens the gaps below.

Do not read "ready to merge" as "ready to trade". B1 is `INSUFFICIENT_EVIDENCE`; no strategy is approved; live is not authorized.

## 3. Unresolved findings that remain after the merge

| Finding | Severity | Card |
|---|---|---|
| `DRY_RUN` typo fails open | safety | T-F1-dryrun |
| `confirm --submit` preflight gate is untested (the check exists at `cli.py:696`) | test gap | T-F2-confirm-pass |
| No ticket expiry; duplicate `orderLinkId` not tested before the exchange call | safety | T-T1-tests |
| Demo confirmation card labelled `[MAINNET]` | clarity | T-F4-card-label |
| V2 cost stress not applied (`cost_multiplier` is validated then only printed); V6/V7 not called; ledger key and DSR trial filter; 94 of 121 rows lack `sharpe_r` | evidence quality | T-F5a, T-F5b |
| `verify_data.py` BTC-only, no manifest hashes; stale `DATASET.md` | evidence quality | T-F6-data |
| First-scan-index off-by-one not caught by tests | test gap | T-P2 |
| No fresh H4 bars; Bybit data host blocked from this network | blocks forward test | owner access |
| B1 thresholds unapproved; D14 proposed | blocks forward test | [OWNER_DECISION_SHEET.md](./OWNER_DECISION_SHEET.md) |
| Fee measurement at 16 of 50 fills (2 maker, 14 taker) | evidence quality | T-B-fills |
| Stand-in agents (D10, D12) hold the Maker and Checker roles | process | decision sheet 4.7 |

## 3a. Planner review (2026-12-02)

The assessment was checked against the repository. The verified facts in section 1 all hold: branch,
ancestry, no conflicts, 1182 tests, 0 broken links, spec pin, 121 ledger rows, and the order path
untouched (the only `src/` diffs outside new files are docstring path updates).

Three findings in section 3 were corrected above: the T-F2 gap is test coverage rather than missing
code, the fee count is 16 not 20, and the ledger gap is 94 of 121 rows.

**One condition on the recommendation.** Merge is ready as a documentation, tooling and evidence
release, but two cards must be corrected before they are issued, because a card that asks for
already-built work wastes a Maker cycle and a Checker cycle. Both are corrected in
[NEXT_STAGE_PLAN.md](./NEXT_STAGE_PLAN.md) section 6a and in the roadmap: T-F2 (test-only) and T-P2
(extend, not create).

## 4. Suggested merge steps for the owner (not performed)

1. Read this file, [NEXT_STAGE_PLAN.md](./NEXT_STAGE_PLAN.md) and the decision sheet.
2. Re-run `python -m pytest tests -q` and `python scripts/check_docs.py --orphans` on your machine.
3. Merge by fast-forward into `master`; push only if you want the remote updated.
4. Open the Maker branches (`maker/<card-id>`) from the new `master`.
