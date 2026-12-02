# Card batch T-E1 to T-E4 (Maker: DeepSeek)

Status: assigned 2026-12-02 by the PM and Planner (D26). Checker: Codex or a Claude stand-in. Read [AGENTS.md](../../../AGENTS.md), [TOKEN_POLICY.md](../../05-operations/TOKEN_POLICY.md) and section 3 of [VALIDATION_EFFICIENCY.md](../VALIDATION_EFFICIENCY.md) first. Measurements and cards are approved in [CHECK_TE0_AUDIT.md](../../evidence/CHECK_TE0_AUDIT.md); no optimisation is approved until its own Checker passes.

| Card | Goal | Acceptance |
|---|---|---|
| T-E1 run identity | Trial key includes cost_model_version and a content hash of the data, not the filename | An identical rerun adds no new trial; a change to costs, data or parameters is a new trial; existing ledger rows untouched (append-only) |
| T-E2 indicator cache | Compute EMA and Donchian series once per dataset and reuse across the 27 cells and all folds | Per-trade results identical (exact Decimal) for 27 cells x BTC/ETH/SOL x every fold; warm-up and fold boundaries unchanged; walk-forward time before/after recorded |
| T-E3 result cache | Content-keyed cache (data sha256 + code version + parameters) in a git-ignored folder | Changing data, code or parameters invalidates it (tested); a cache hit appends no ledger row; a subset of the 27 cells still counts as 27 trials |
| T-E4 load once | Each CSV parsed once per process | Byte-identical outputs; time before/after recorded |

Order: T-E1 first (identity), then T-E2, T-E3, T-E4. Check-reordering (T-E6) is NOT in this batch.

Rules: no change to frozen specs, gate thresholds or existing ledger rows; no `.env`; no orders; no network; no MT5. Report exact before/after timings and test counts. Do not mark your own work as checked.

Ready-to-paste prompt: [DEEPSEEK_PROMPT_T-E1-E4.md](./DEEPSEEK_PROMPT_T-E1-E4.md).
Checker prompt for Codex: [CODEX_CHECK_T-E1-E4.md](./CODEX_CHECK_T-E1-E4.md).
Round 1: Codex FAIL. Rework prompt: [DEEPSEEK_REWORK_T-E1-E4.md](./DEEPSEEK_REWORK_T-E1-E4.md).
