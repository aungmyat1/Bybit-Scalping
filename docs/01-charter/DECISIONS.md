# Decision log

Append-only. One entry per decision that changes scope, evidence rules, roles or a
frozen artefact. Newest last. Format: date, decision, reason, source.

| # | Date | Decision | Reason | Source |
|---|---|---|---|---|
| D1 | 2026-12-01 | Risk management (sizing, leverage, loss limits) is owner-managed; project analysis does not derive requirements from it. Code guards stay as built. | Owner instruction. | owner |
| D2 | 2026-12-01 | The scalping family (opening-range fade, M15/H1/H4, BTCUSDT) is retired. | Pre-registered test: cost 0.552R at M15, 0.263R at H1; H4 loses 0.533R. | [SCALPING_CLOSURE.md](../04-strategies/SCALPING_CLOSURE.md) |
| D3 | 2026-12-02 | B1 base cell (55 / 20 / 200) is frozen. It is positive on BTC, ETH and SOL, passes the plateau gate (V3), and fails deflation (V2, corrected DSR over 29 trials: BTC 94.6%, ETH 82.2%, SOL 94.8%, floor 95%). The earlier 98.4% and 87.1% figures were computed from wrong inputs and are withdrawn. Not adopted. | Grid and ledger results. | [METHOD_DECISION.md](../04-strategies/METHOD_DECISION.md), [B1_GRID.md](../evidence/B1_GRID.md) |
| D4 | 2026-12-02 | Order semantics are frozen separately: the baseline (signal-bar-close entry, maker both sides) and a LIMIT-entry variant are different strategies and different trials. | External audit; the backtest enters at the signal bar close. | [PROFIT_PATH_PLAN.md](../06-plans/PROFIT_PATH_PLAN.md) |
| D5 | 2026-12-02 | The signal log for forward testing is append-only and hash-chained, because the journal uses UPDATE. | External audit. | [PROFIT_PATH_PLAN.md](../06-plans/PROFIT_PATH_PLAN.md) |
| D6 | 2026-12-02 | The project aim changes from decision quality to **net profit**, Demo first. Moving beyond Demo stays a separate owner decision. | Owner instruction. | [OBJECTIVE.md](./OBJECTIVE.md) |
| D7 | 2026-12-02 | Restructure the repository: numbered doc sections, `evidence/`, `archive/`; superseded documents are archived, not deleted. | Owner instruction. | this restructure |
| D8 | 2026-12-02 | Roles: PM and Planner = Claude; Maker = DeepSeek; Checker and Validator = Codex. The owner may change any role at any time. | Owner instruction. | [ROLES.md](./ROLES.md) |
| D9 | 2026-12-02 | The Maker is the main worker and the researcher of the project (research, backtests, implementation, evidence); the PM and Planner scopes and sequences it. | Owner instruction. | [ROLES.md](./ROLES.md) |
| D10 | 2026-12-02 | Role override for the three-methods plan only: Claude agents act as temporary Maker (several, one per method) and a separate, fresh Checker for offline, order-free work. DeepSeek and Codex may take any card later. | Owner chose "Claude agents stand in". | [THREE_METHODS_PLAN.md](../06-plans/THREE_METHODS_PLAN.md) |
| D11 | 2026-12-02 | Scope: the three MT5 strategy contracts and LSMC applied to EURUSD, GBPUSD, USDJPY, XAUUSD, BTC and ETH. Objective restated as finding which cells survive V0 and the evidence gates. | Owner instruction. | [THREE_METHODS_PLAN.md](../06-plans/THREE_METHODS_PLAN.md) |
