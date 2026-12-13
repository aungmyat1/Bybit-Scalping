# Research workflow — how external sources become code

This file records the repeatable process used to bring outside knowledge into
this project. It exists so the next agent does not have to rediscover it, and so
every design decision can be traced to a source.

## The loop

```
1. Identify the gap        → which phase is blocked, and on what question
2. Search primary sources  → official docs, papers with DOIs, source code
3. Verify the claim        → read the actual file/section, not a summary
4. Decide what changes     → one line: what code or doc changes because of it
5. Implement               → smallest change that reflects the finding
6. Record the source       → docs/archive/REUSE.md, with what to take and what to reject
7. Test the behaviour      → a test that would fail without the finding
```

Steps 3 and 4 are the ones that get skipped. A source that does not change a
decision is not a finding; it is reading.

## Rules

| Rule | Reason |
|---|---|
| Prefer primary sources | Blog posts paraphrase and drift. A DOI or an official doc URL can be re-checked. |
| Read the file, not the README | A repo's README describes intent; the code describes behaviour. |
| Record what you **rejected** | A rejected claim is as valuable as an accepted one — it stops the next agent re-litigating it. |
| One finding, one change | If a source changes nothing, say so and move on. |
| Never copy code across licences | GPL code read for shape only. Apache-2.0 and MIT may be ported with attribution. |
| Cite in the code | A ported function carries a header comment naming its source. |

## Licence handling

| Licence | Allowed |
|---|---|
| MIT / Apache-2.0 / BSD | Port with attribution comment |
| LGPL | Read for interface shape; do not copy into this package |
| GPL-3.0 | **Read only.** Copying would force this project to GPL. |
| Unknown | Treat as GPL until verified |

Current donor licences:

| Source | Licence | Use |
|---|---|---|
| `aungmyat1/simple-smc-ag-trading-bot` | owner's own code | port freely |
| `Bill9417/crypto-trading-bot` | **unverified** | read for shape only until checked |
| freqtrade | GPL-3.0 | read only |
| hummingbot | Apache-2.0 (verify) | port with attribution |
| nautilus_trader | LGPL-3.0 | read only |
| backtrader | GPL-3.0 | read only |
| QuantConnect Lean | Apache-2.0 | port with attribution |
| `exchange_calendars` | Apache-2.0 | port with attribution |

## Research passes completed

### Pass 1 — trading references (2026-11-30)

**Question:** what authoritative sources accelerate building an AI-assisted
manual scalping system?

**Findings that changed code:**

| Finding | Source | Change |
|---|---|---|
| Decision-maker and executor must be recorded separately | EU RTS 24 Art. 2, CELEX `32017R0580` | `DecisionRecord.decided_by` / `executed_by` |
| UTC offset must be recorded, not discarded | EU RTS 25 Art. 1, CELEX `32017R0574` | `DecisionRecord.tz_offset_minutes` captured before normalisation |
| Controlled rejection vocabulary exists | FIX `OrdRejReason <103>` | `ReasonCode` maps 5 codes to FIX values 2, 4, 8, 13, 18 |
| A suppression should be expiring and reasoned | freqtrade `ProtectionReturn` (GPL, shape only) | `Block(scope, reason_code, until_utc, lock_side)` |
| DSR needs trials attempted, not just trades | Bailey & López de Prado, `10.3905/jpm.2014.40.5.094` | `ScanStore.counts()` counts rejected candidates |
| Crypto is 24/7, so sessions are overlays | `exchange_calendars` `always_open.py` | `WatchItem` windows are sub-windows, not market hours |
| PostOnly cancels are normal outcomes | Bybit V5 create-order docs | recorded as a decision, not an error (P4 follow-up) |

**Findings rejected:**

| Claim | Why |
|---|---|
| "London/NY/Asian sessions" for crypto as fact | No exchange publishes a crypto session schedule. Convention, not primary source. Treated as a testable hypothesis in PLAYBOOK §4. |
| Raw exchange volume as a session-quality filter | Cong et al., *Crypto Wash Trading*, NBER `10.3386/w30783` — volume is partly fabricated. |

**Genuine gap found:** no open-source implementation records "no trade"
decisions with reason codes as a first-class auditable artifact. freqtrade's
`ProtectionReturn` covers suppression, not candidate rejection. P2 fills it.

### Pass 2 — reporting metrics (2026-11-30)

**Question:** what does a professional desk report, so `report.py` matches
practice rather than inventing metrics?

**Findings that changed code:**

| Finding | Source | Change |
|---|---|---|
| Wald intervals collapse to zero width at 0% or 100% win rate | Wikipedia *Binomial proportion CI* §Problems with the normal approximation | `wilson_interval()` replaces Wald |
| SQN explicitly penalises small samples | Van Tharp, `vantharp.com` §Expectancy | `system_quality_number()` reported beside the provisional flag |
| Process quality must be separated from outcome quality | Annie Duke, *Thinking in Bets*; Farnam Street decision-journal template | `ProcessOutcome` 2x2 cross-tabulating `mistake_tag` against `r_multiple` |
| MAE/MFE is required per ticket | OBJECTIVE §3; TradingView "run-up & drawdown" | `mae_r` / `mfe_r` columns added to `trades` |
| Equity curve must order by close time, not insertion id | Standard drawdown definition | `journal.metrics()` orders by `closed_utc, id` |
| Coverage must be computed, not stubbed | Own spec | `DecisionStats.coverage` = decisions / watch items |
| DSR needs Sharpe variance across **all** trials | Bailey & López de Prado, `10.3905/jpm.2014.40.5.094` | Omitted with a stated reason; a guess would be worse |
| `ffn` (MIT) already implements DSR/PBO | `pmorissette/ffn:ffn/core.py` | Not ported — inputs unavailable from one record |

**Findings rejected:**

| Claim | Why |
|---|---|
| Annualise trade-level Sharpe | No natural period. The `sqrt(T)` scaling assumes i.i.d. periodic returns. Reported unannualised. |
| A canonical minimum trade count | None exists in the literature. The 30-trade threshold is labelled a convention, not a statistical result. |
| Compute PBO from one strategy's log | Needs the full `T x N` matrix of per-trial returns. Research diagnostic, not a reporting metric. |

**Genuine gap found:** no library computes trade-level metrics from
`(entry, exit, size, pnl)`. quantstats explicitly disclaims it; pyfolio needs a
fills ledger. `trade-journal` and `tradedesk` (both MIT) do, but are too small
to depend on. The report stays in-house.

## Where findings live

| Artifact | Contents |
|---|---|
| [REUSE.md](../archive/REUSE.md) | Donor modules, research references, what to take and reject |
| [PLAYBOOK.md](../archive/PLAYBOOK.md) | Trading rules extracted from owner-supplied documents |
| [OBJECTIVE.md](../01-charter/OBJECTIVE.md) | What done means |
| [IMPLEMENTATION_PLAN.md](../archive/IMPLEMENTATION_PLAN.md) | Phases and exit gates |
| This file | The process itself |

## Template for the next pass

```markdown
### Pass N — <topic> (<date>)

**Question:** <the specific question that blocked a phase>

**Findings that changed code:**

| Finding | Source | Change |
|---|---|---|
| ... | ... | ... |

**Findings rejected:**

| Claim | Why |
|---|---|
| ... | ... |

**Gap found:** <what no source covers, if anything>
```
