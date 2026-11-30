# Scalping playbook — rules extracted from the two PDFs

Source documents (owner-supplied, in `~/Downloads`):

- `07 Local AI Branch • BTC Scalping Strategies.pdf` — four BTC scalping strategies, entry confirmation, 6-pair watchlist with UTC windows, long/short/sit-out rule set.
- `Trading Bitcoin Profitably.pdf` — PostOnly mechanics, spread gate, round-trip failure modes, partial-profit laddering.

Only the parts that are **implementable and consistent with [OBJECTIVE.md](./OBJECTIVE.md)** are recorded here. Marketing claims, broker comparisons, and profit projections are excluded.

## 1. The four strategies

| # | Strategy | Regime | Timeframes | Trigger |
|---|---|---|---|---|
| S1 | Liquidity Sweep + FVG (SMC/ICT) | Stop-hunts, reversals | 1H/4H levels, M1–M5 execution | Sweep of swing/session level → displacement → MSS → FVG → limit at FVG edge or 50% |
| S2 | EMA Trend Pullback + RSI | Clean intraday trend | M5/M15, 1H 50 EMA bias | Pullback into 9/21 EMA zone, RSI(14) not >70 / <30, rejection candle |
| S3 | Range Support/Resistance | Sideways, chop | M5 | ≥2 rejections at each boundary, reversal trigger at edge |
| S4 | High-Volume Breakout + Retest | Compression → expansion | M5/M15 | Full-bodied close outside box + volume spike, then retest of broken level |

**Build order:** S1 first. It is the only one with a donor implementation (`session_range.py` sweep logic) and it matches the FX data already on disk.

## 2. Entry confirmation — the part that matters

Each strategy needs a **closed-bar** trigger. No intrabar entries.

| Strategy | Confirmation sequence |
|---|---|
| S1 | (1) wick past level, close back inside; (2) full-bodied displacement breaking the most recent minor swing (MSS); (3) unfilled 3-candle FVG left behind; (4) limit at proximal edge or 50% equilibrium |
| S2 | (1) price on correct side of 1H 50 EMA; (2) pullback into 9/21 zone; (3) RSI(14) not exhausted; (4) rejection candle closing in trend direction |
| S3 | (1) boundary rejected ≥2 times; (2) decreasing volume into the level; (3) pin bar / engulfing / RSI hook |
| S4 | (1) box boundaries drawn; (2) full-bodied close outside + volume spike; (3) first retest of the broken level |

## 3. Three-stage eligibility gate

From the long/short/sit-out rule set. **Any stage failing means sit out.**

### Stage 1 — Directional eligibility

| State | Action |
|---|---|
| Price above 1H 50 EMA, higher highs + higher lows | Long eligible |
| Price below 1H 50 EMA, lower highs + lower lows | Short eligible |
| Flat/overlapping around the filter, no clear sequence | **Sit out** |
| Major counter-trend impulse just broke structure | **Sit out** — wait for structure to settle |

### Stage 2 — Entry and cost eligibility

1. Closed-bar trigger aligned with bias.
2. Logical stop beyond the recent swing or sweep wick.
3. **Spread gate:** spread ≤ 15% of stop distance. Implemented as `check_spread_gate()` in [costs.py](../src/bybit_ai_exec/costs.py).
4. Inside an active liquidity window, within daily loss/trade limits, no duplicate correlated exposure.

### Stage 3 — Mandatory sit-out vetoes

- Extended / chasing move — price far from the pullback zone.
- Dead hours or rollover — thin book, widened spread.
- High-impact news imminent or just triggered.
- Chop — back-to-back dojis, small bodies, deep wicks both ways in a tight box.
- Risk limit reached — daily loss cap, consecutive-loss stop, max concurrent exposure.

## 4. Session windows (UTC, winter)

| Instrument | Primary window | Secondary window | Assigned regime |
|---|---|---|---|
| USDJPY | 00:00–03:00 (Tokyo) | 13:00–16:00 (NY overlap) | Range (Tokyo) / Breakout+Retest (NY) |
| EURUSD | 08:00–11:00 (London) | 13:00–17:00 (LDN–NY) | Liquidity Sweep + FVG |
| GBPUSD | 08:00–11:00 (London) | 13:00–17:00 (LDN–NY) | Breakout + Retest |
| XAUUSD | 13:00–17:00 (LDN–NY) | 08:00–10:30 (early London) | Sweep + FVG or EMA Pullback |
| BTCUSD | 13:30–17:00 (US equities) | 00:00–02:00 (daily close/Asia) | EMA Pullback + RSI / Breakout + Retest |
| ETHUSD | 13:30–17:00 (US equities) | 08:00–10:00 (London) | Range (Asia/London) / Sweep + FVG (NY) |

**DST:** from mid-March to late October, shift London and NY windows 1 hour earlier (London Open → 07:00–10:00 UTC, overlap → 12:00–16:00 UTC).

**Dead zones — no trade:**

- 11:00–13:00 UTC (London lunch)
- 21:00–00:00 UTC (NY close / Sydney rollover)
- Weekends: FX closed; crypto downgraded to range scalping at 50% size

## 5. PostOnly mechanics

| Rule | Detail |
|---|---|
| Entry | PostOnly limit. Buy must sit at or below bid; sell at or above ask. Crossing the spread gets the order cancelled. |
| Take-profit | PostOnly + reduceOnly limit is acceptable — a missed fill costs nothing. |
| **Stop-loss** | **Never PostOnly.** A stop must be a Stop-Market (or non-PostOnly trigger) or it will be rejected while price blows through the invalidation level. |
| Unfilled entry | No fill, no loss. A maker cost applied to a population that includes unfilled winners is an **upper bound** — see `FeeVerdict.maker_upper_bound`. |

## 6. Round-trip failure mode

Price moves favourably, stalls short of TP, reverses to SL. Called round-tripping, TP miss, or whipsaw.

Mitigations, in order of effectiveness:

1. **Partial at TP1** — close 30–50% before the main target.
2. **Move stop to breakeven** after TP1 or after a set distance in favour.
3. **Place TP before the opposing zone**, not inside or past it.

This is why the objective requires a time stop and a partial-exit rule per setup.

## 7. What was rejected

| Claim in the PDFs | Why rejected |
|---|---|
| "84.9% accuracy" style projections | Not measured here; objective forbids unmeasured claims |
| Broker/platform comparisons (VT Markets vs Bybit vs MEXC) | Out of scope; this project is Bybit-only |
| Splitting entry into 3 tranches (60,880 / 60,605 / 60,415) | Violates OBJECTIVE §5 "one position at a time, no pyramiding" |
| DCA / averaging into a loser | Forbidden by OBJECTIVE §5 |
| Leverage recommendations | Capped at 10x isolated by `risk/engine.py` |

## 8. Mapping to build phases

| Playbook item | Phase | Status |
|---|---|---|
| Spread gate (15% of stop) | P3 | ✅ implemented |
| Fee floor + net EV | P3 | ✅ implemented |
| Session windows + dead zones | P1 | ✅ implemented |
| Three-stage eligibility gate | P2 | ✅ implemented as `ReasonCode` |
| S1 Liquidity Sweep + FVG | P4 | ✅ implemented as Opening Range Fade |
| Partial at TP1 + breakeven | P4 | strategy management metadata |
| PostOnly entry / Stop-Market exit | exists | `workflow.py` already enforces PostOnly entry |

## 9. Opening Range Fade — implemented rule set

Source: *"This Liquidity Scalping Strategy Will Transform Your Day Trading"* (The Secret Mindset / Trade FX), steps 1–6. Implemented in [strategy/opening_range_fade.py](../src/bybit_ai_exec/strategy/opening_range_fade.py).

**Thesis:** most opening-range breakouts fail. Price pushes out into a nearby liquidity pool, fails to hold, and rotates back inside. The trade is the **fade of the failed breakout**, not the breakout.

| Step | Rule | Implementation |
|---|---|---|
| 1 | Range must be small vs ATR so there is room to expand | `range_is_tradeable()` — ratio must fall in `[0.15, 0.85]` of ATR |
| 2 | Let the opening range form; do not trade the first minutes | `opening_range(bars, count)` — default one 5-minute bar |
| 3 | Map liquidity pools just outside the range | `find_sweep()` looks only at bars after the range |
| 4 | Expect the breakout to fail | A sweep is a pierce that **closes back inside** |
| 5 | Confirm rotation back inside, ideally within 5–10 candles | `max_bars=10` default |
| 6 | Stop beyond the sweep extreme, target 2R, reject a wide stop | `build_setup()` — `min_rr=2`, rejects `rr_below_min` |

**Direction:** a sweep *below* the range low that closes back above it is a **Buy** fade (sell-side liquidity taken, break rejected). A sweep *above* the range high closing back below is a **Sell** fade.

**Gates applied after the setup exists:** spread gate (P3), then fee floor and net EV (P3). A setup that fails either is recorded as `BLOCKED` with the matching `ReasonCode`, never silently dropped.

**Purity:** the module imports no network, no transport, no clock. Enforced by [tests/test_import_guard.py](../tests/test_import_guard.py).

**Not yet implemented:** partial at TP1 and breakeven-after-TP1. The source plan calls for scaling out; the objective's one-position rule allows it, but the management layer (P4 follow-up) does not exist yet.
