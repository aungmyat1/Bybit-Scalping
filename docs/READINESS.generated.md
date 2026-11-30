# Readiness report

Spec: `orf-btcusdt-m15-v1.json` (sha256 `eda017999da05b80…`)
Bars: `BTCUSDT_15m_bars.csv`

This is an **operational** sign-off, not a profitability claim. It asks
whether the lifecycle runs end to end with a trustworthy record, not
whether the rule makes money.

This run replays historical CSV bars with a simulated clock. It is an
integration check and does not count as ten independent live sessions.

| Requirement | Target | Measured | Verdict |
|---|---|---|---|
| R1 fault-free covered sessions | 10 | 10 | PASS |
| R1 total faults | 0 | 0 | PASS |
| R2 tickets | 20 | 20 | PASS |
| R2 tickets pinned to spec hash | all | 20/20 | PASS |
| R3 sessions closed | 10 | 10 | PASS |
| R3 decisions recorded | 1500 | 1500 | PASS |
| R3 alerts recorded | 20 | 20 | PASS |

**Overall: PASS.**

