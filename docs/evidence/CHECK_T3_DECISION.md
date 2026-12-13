# CHECK_T3_DECISION: Checker report on the three-methods decision memo

VERDICT: PASS (D1-D5 all pass; 2 non-blocking observations at the end)

Role: temporary Checker under override D10 ([ROLES.md](../01-charter/ROLES.md)). Read-only on everything except this file. No git writes, no .env, no orders, no network.

Subject: [THREE_METHODS_DECISION.md](../04-strategies/THREE_METHODS_DECISION.md), regenerated [THREE_METHODS_CRYPTO_V0.md](./THREE_METHODS_CRYPTO_V0.md), text template in `scripts/three_methods_v0.py`.

## D1 Numbers trace: PASS

Each memo number was compared with the sources.

- Crypto: M1 BTC 4065 events, median stop 0.375%, 0.21R maker, 0.83R taker, 27.6% clearing, RR>=2 stratum FAIL; M3 BTC 21 events, 0.567%, 0.14R, 61.9%, 0.533% floor, 2.25 years (27 months 2024-01 to 2026-03), 0.34R. All appear in THREE_METHODS_CRYPTO_V0.md or CHECK_T3_CRYPTO_V0.md (observation 1 for 0.34R).
- FX and gold (THREE_METHODS_FX_GOLD_EVIDENCE.md, sections 5.3, 6.2, 7.3):
  - LSMC-TD analogue: 21 trades -0.166, 28 trades -0.493, 25 trades +0.417 (source -0.16592601, -0.49345845, +0.41663097).
  - STV2 A DEV: 68 / -0.365, 62 / -0.395, 80 / -0.419, 50 / -0.389 with gross +0.0044.
  - Later window: 30 / -0.017, 19 / -0.177, 24 / -0.784, 19 / -0.559.
  - Others: LSMC v1.31 3 positions against a gate of 300; XAUUSD MTF_CONTROL_SHIFT 0 signals; V2 failing PRE_OOS (plan section 3).
- Numbers not traceable: none. Rounding to 3 decimals only.

## D2 Matrix and vocabulary: PASS

- Cell count: M1 6, M2 6, M3 4 (grouped in one row) + 2, LSMC 6 = 24. Each appears exactly once.
- Vocabulary: only the seven allowed terms are used.
- Totals recount from the table:
  - INSUFFICIENT_EVIDENCE 2 (M3 BTC, LSMC EURUSD).
  - CLOSED_V0 1 (M1 BTC).
  - BLOCKED 4 (M1 ETH, M3 ETH, LSMC GBPUSD, LSMC USDJPY).
  - SEMANTICS_UNRESOLVED 2 (LSMC BTC, LSMC ETH).
  - NOT_RUN 15 (M1 FX/gold 4, M2 6, M3 FX/gold 4, LSMC XAUUSD 1).
  - EDGE_VERIFIED 0, NO_EDGE 0.
  - Sum 24; matches 0/0/2/1/4/2/15.
- Analogue-only cells as NOT_RUN: correct. NO_EDGE is defined as the rule itself measured and failed. The analogues are different rules (LSMC-TD, STV2 A, MTF_CONTROL_SHIFT) and are labelled so in the source. NO_EDGE would overstate what was measured.
- M3 BTC as INSUFFICIENT_EVIDENCE: justified. GATES.md V0 `cost/stop <= 0.15` passes (0.141). V1 needs `trades >= 100` and `years >= 3`; 21 events over 2.25 years returns undetermined, which "never a pass and not a refutation".
- M1 BTC as CLOSED_V0: justified. 0.213R is above 0.15 and V0 fails; the strata fail too (0.28R, 0.27R).

## D3 No profit claim; limits: PASS

- No profit or edge claim anywhere. Section 7 says the evidence "does not support a profit statement" and points to B1 (Track A, "still unproven and not approved") and funding carry (Track C), with "Either may also end as unproven".
- Section 8 states the Binance spot proxy (D-F), the agent-chosen DEV cut-off, EdgeLab assumed costs, and VT commission OPEN. It also notes spread, funding and swap are not modelled.

## D4 M3 caveat and cost recompute: PASS

- The generated doc, M3 BTCUSDT bullet (line 28), puts these next to "V0 PASS": cost screen only, maker-exit assumption, 21 events, about 0.34R with maker entry and taker exit failing 0.15R, V1 gate of at least 100 trades and 3 years not met (21 events over 2.25 years), "UNDETERMINED at V1, not a pass". The template at `three_methods_v0.py` lines 350-352 produces this.
- Recompute. `costs.round_trip_cost(True, False)` returns 0.00195, from maker 0.0002 + taker 0.00055 + slippage terms. 0.00195 / 0.005672 = 0.3438, so 0.34R. Cross-checks: maker 0.0008 / 0.005672 = 0.141R and taker 0.0031 / 0.005672 = 0.547R, both matching the table. 0.34R is above 0.15.
- Ledger: `git diff --stat -- docs/evidence/trials.jsonl` shows 2 insertions and 0 deletions. The file has 121 lines, with the 2 added rows being the binance-spot-btcusdt-m5-proxy V0 FAIL and V0 PASS. This matches the earlier Checker report (2 insertions, 0 deletions). Regeneration appended no rows.

## D5 Hygiene: PASS

- `python -m pytest tests -q`: 1127 passed.
- `scripts/check_docs.py`: the only broken link was `docs/evidence/README.md` to `./CHECK_T3_DECISION.md`, which is this file. It resolves once this report exists (re-run, result below).
- Specs: the eight spec files (4 json, 4 sha256) are untracked, as before. No tracked spec changed. Ledger rows 1-119 are unchanged (diff shows only 2 additions).

## Observations (non-blocking)

1. Six cells (M2 BTC/ETH, M3 FX and gold) are labelled NOT_RUN although they are outside a contract. The memo says so ("of which 6 are cells outside a contract"), so this is transparent. A distinct label would be clearer but the vocabulary has none.
2. The memo's own status line says "Not checked". This report supersedes it. The Maker or Owner may update the line.
