# Glossary

Terms used across the documents. Where a term has a threshold, the number lives in
the linked document, not here.

| Term | Meaning |
|---|---|
| **Card** | A frozen, hash-pinned strategy spec plus its gate record. The unit that can be enabled or retired. |
| **Spec** | The JSON rule definition in `specs/` with a sha256 file. An edited rule is a new spec and a new trial. See [SPEC_SCHEMA.md](../07-reference/SPEC_SCHEMA.md). |
| **Ticket** | The printed trade card the owner reviews. Only a literal `CONFIRM` submits it. |
| **Decision record** | One journaled outcome per symbol x card per scan: `NO_SETUP`, `BLOCKED` or `TICKET`, each with a reason code. |
| **Stage 1** | The trade foundation: connectivity, guards, order lifecycle, journal, reconciliation. Strategy-agnostic. |
| **Stage 2** | The strategy method: cost, gates, ledger, cards. |
| **R (R-multiple)** | A trade result divided by its initial risk (entry to stop distance). +0.22R means 0.22 of the initial risk gained on average. |
| **Net expectancy** | Mean R per trade after fees, funding and slippage. |
| **Round-trip cost** | Entry plus exit fee, in R at the trade's stop width. Maker round trip 0.080%, taker 0.31% in the current model. |
| **V0 to V7** | The validation gates: cost, sample, net expectancy (deflated), plateau, walk-forward, concentration, drawdown, forward Demo. See [GATES.md](../03-methodology/GATES.md). |
| **R1, R2, R3** | Operational, conformance and decision-record tiers. See [OBJECTIVE.md](./OBJECTIVE.md). |
| **Trial** | One tested variant (a parameter cell, a symbol, a rule change), recorded in the ledger. See [TRIAL_LEDGER.md](../03-methodology/TRIAL_LEDGER.md). |
| **Deflated Sharpe (DSR)** | The probability a result is real after correcting for how many trials were run and the return distribution. |
| **PBO** | Probability of backtest overfitting, computed from aligned per-block returns of all trials. Not available until those returns are stored. |
| **Plateau** | Neighbouring parameter cells stay net-positive, so the result is not a single lucky setting. |
| **Walk-forward** | Out-of-sample evaluation over successive windows. |
| **Forward Demo** | Trading the frozen spec on the Demo account after the backtest, judged on pre-registered thresholds. |
| **Pre-registration** | Writing the rule, endpoint, horizon and pass thresholds down and hashing them before the result is seen. |
| **B1** | H4 Donchian 55/20 trend follower with a 200-EMA filter. See [B1_TREND.md](../04-strategies/B1_TREND.md). |
| **B2** | H1 compression breakout candidate. See [B2_BREAKOUT.md](../04-strategies/B2_BREAKOUT.md). |
| **Funding carry** | Long spot, short perpetual, collecting funding. See [FUNDING_CARRY.md](../04-strategies/FUNDING_CARRY.md). |
| **Maker / taker** | Resting (PostOnly) versus market-crossing fills; different fee tiers. |
| **Demo** | Bybit's demo trading endpoint (`api-demo.bybit.com`). The only environment the order path accepts. |
| **Preflight** | `bybit-ai-exec preflight`; must exit 0 before a session. Writes `.preflight-pass`. |
| **HALT** | A file whose presence stops all submission (kill switch). |
| **Owner / PM and Planner / Maker / Checker** | The four roles. See [ROLES.md](./ROLES.md). |
| **Evidence** | Generated, dated outputs in `docs/evidence/`. Not edited by hand. |
