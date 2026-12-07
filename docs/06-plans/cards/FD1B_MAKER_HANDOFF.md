# FD-1b Maker handoff

2026-12-07 update: [D43](../../01-charter/DECISIONS.md#d43---2026-12-07-fd-1b-role-reassignment)
assigns Codex as Maker and Claude as independent Checker for this card only.
The historical prompt and roles below remain as originally issued.

## Implementation mapping (Maker; not checked)

`scripts/fd1b_development.py --out <empty-external-directory>` uses the frozen
27 entry/exit/EMA tuples, reference grid scan origin and final-entry rule.
Each full-cell evaluation and each observed config-v2 window population is
counted through Card B's `LedgerSink`. Windows partition trades by entry-bar
session/hour/ATR regime; they never restart B1 or truncate its holding period.
ATR terciles use the expanding history through entry close, with explicit
warmup membership. This causal mode is separate from FD-1a's historical default.
The full-cell totals, PF/MC summaries and other replays are not additional
evaluations beyond their recorded population. No best cell is selected.

All counts reference stable trade IDs; empty evaluated populations have zero
counts, distinct from a refused/missing run. Trials include stage, window,
membership/config/cost/code/data identities; no alias to prior selectors is
invented. Only reconciled new identities are proposed. Both ledger and
provenance are copied before measuring N; no real append is implemented.
WFE is unavailable without an authorized IS/OOS fold run; development bars
are never relabelled OOS. PF and deterministic MC drawdown use existing D39
definitions, descriptive only. Funding is omitted. No T-X9 is run.

The driver requires an existing verifiable 01A identity before opening bars.
The stored legacy BTC H4 manifest lacks this identity; the driver refuses
before evaluation. No filename substitute or invented raw-page provenance
is permitted, and no refresh is authorized by this card. See the outside-repo
Maker report for the refusal and validation evidence. Card C is not complete.

Authority: owner go recorded in [D42](../../01-charter/DECISIONS.md#d42---2026-12-06-card-b-disposition-and-fd-1b-go). Existing scope and acceptance are [D41 Card C](D41_CARDS.md#card-c-fd-1b-btc-b1-only-prepared-not-started), C-1 through C-6; this handoff adds no strategy rules or gate thresholds. Status: authorized, implementation not started. Maker DeepSeek; independent Checker Codex.

## Maker prompt

You are DeepSeek, Maker for FD-1b. Read AGENTS.md, TOKEN_POLICY.md, D39/D40/D42, D41 Card C and the approved append receipt. Card B has an independent technical PASS. Owner start conditions are met. Record the actual current HEAD, complete status, protected-file hashes and ledger/provenance hashes before work. Preserve all existing unrelated and accepted changes.

Implement and run exactly C-1 through C-6: BTCUSDT H4 B1 only, development bars before the seal cutoff, frozen 27-cell grid. Supply per-trade records with entry/exit times, side, gross/cost/net R and bars held; pin the 01A dataset identity and code revision (including hashes of uncommitted evaluated source). Derive trades_n from those records, apply config v2's 30-trade floor, and label PF/WFE/MC drawdown descriptive, never gates. State funding omission. Do not refresh data, evaluate ETH/SOL or other families, read sealed bars, run T-X9, alter specs/thresholds, arm, confirm, order, commit or push.

The approved 270 selector rows were already appended; never append them again. Verify ledger SHA-256 against the receipt, reconcile existing identities before any counting, and route every new evaluated cell through the Card B accounting hook to an explicit temporary/proposal ledger. Report any additional proposed real-ledger rows, exact schema/hash/count and copied-ledger N impact; do not interpret approval of the exact existing proposal as approval of unseen additional rows. Do not suppress accounting to continue. C-4 real-ledger completion may remain pending exact additional-row approval if required.

Declare implementation file scope before editing, confined to the existing funnel/stage scoring and BTC B1 per-trade integration, their tests and run artifacts needed by C-1 through C-6. Do not expand into execution controls or unrelated refactors. Use synthetic fixtures and temporary ledgers during tests. Read the relevant existing cards and source before implementation.

Budget: one Maker run plus one separate Codex Checker round; narrow failed-scope rechecks. Run focused tests during work, then the required full suite once on a stable tree and check_docs.py. Preserve complete logs and reproducible run commands outside the repository.

Report C-1 through C-6 individually, including negative/insufficient outcomes, changed files, code/data identities, per-cell trade counts, descriptive outputs, seal refusals, all ledger/proposal changes, full test outputs and start/end integrity. Do not claim strategy approval or profitability. Do not mark your own work checked.

End READY FOR CHECK and "This is not a PASS."

## Checker handoff

After the Maker report exists, Codex independently verifies C-1 through C-6 from the repository, reproducible artifacts and tests, without fixing implementation. Any unmet additional-row approval is reported explicitly; no self-checking or invented acceptance.


## D44 unblock-task update - 2026-12-07

Owner authorized a bounded provenance search and unchanged legacy regression-fixture validation; [data audit](../../evidence/FD1B_DATA_RECOVERY.md) found no authentic recovery in inspected locations. [Development WFE protocol](../FD1B_WFE_PROTOCOL.md) is proposed for review, not authorized to run. No downloads or further real-ledger appends. The separate-Codex-Checker owner override remains effective; Maker cannot self-check. Real-run C-1 through C-4 remain blocked. Complete approved regression validation with explicit temporary outputs and seal protections; do not treat test permission as real-data admission.
