> **Superseded 2026-12-02.** Kept for history; do not follow it as current. This was the scalping rule sources; the scalping family is closed. Current document: [CLOSED_SCALPING.md](../04-strategies/CLOSED_SCALPING.md).

# Scalping playbook — rules extracted from the two PDFs

Source documents (owner-supplied, in `~/Downloads`):

- `07 Local AI Branch • BTC Scalping Strategies.pdf` — four BTC scalping strategies, entry confirmation, 6-pair watchlist with UTC windows, long/short/sit-out rule set.
- `Trading Bitcoin Profitably.pdf` — PostOnly mechanics, spread gate, round-trip failure modes, partial-profit laddering.

Only the parts that are **implementable and consistent with [OBJECTIVE.md](../01-charter/OBJECTIVE.md)** are recorded here. Marketing claims, broker comparisons, and profit projections are excluded.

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
3. **Spread gate:** spread ≤ 15% of stop distance. Implemented as `check_spread_gate()` in [costs.py](../../src/bybit_ai_exec/costs.py).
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
| Leverage recommendations | Capped at 10x isolated by `sizing.assert_leverage` |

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

Source: *"This Liquidity Scalping Strategy Will Transform Your Day Trading"* (The Secret Mindset / Trade FX), steps 1–6. Implemented in [strategy/opening_range_fade.py](../../src/bybit_ai_exec/strategy/opening_range_fade.py).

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

**Purity:** the module imports no network, no transport, no clock. Enforced by [tests/test_import_guard.py](../../tests/test_import_guard.py).

**Not yet implemented:** partial at TP1 and breakeven-after-TP1. The source plan calls for scaling out; the objective's one-position rule allows it, but the management layer (P4 follow-up) does not exist yet.

## 10. Hourly Box Sweep & Reclaim — implemented rule set

Source: "My Incredibly Easy Scalping Strategy To Grow Small Accounts FAST",
System 1. Module: [hourly_box_sweep.py](../../src/bybit_ai_exec/strategy/hourly_box_sweep.py).

**Why this family and not the video's System 2:** System 2 is a trendline break
plus horizontal break plus retest, which is the same mechanism as the EMA
pullback already measured at -0.119R. System 1 tests a *rolling* previous-hour
high/low, which needs no session anchor — the structural reason the opening
range could never be applied to 24/7 crypto.

| Rule | Value |
|---|---|
| Box | previous completed hour's high/low |
| Sweep | last bar pierces an edge by >= 0.10 ATR |
| Reclaim | same bar closes back inside by >= 0.05 ATR |
| Stop | beyond the sweep wick, rejected if > 2.0 ATR |
| Target | 1R (the plan takes 50% at 1R) |
| Space filter | opposite box edge must be >= 1R away |

**Measured:** 2084 setups, 46.3% at 1R, -0.075R gross. Best sweep cell
-0.057R, DSR 0.0%. Negative, and see [COST_REALITY.md](../evidence/COST_REALITY.md) for
why the stop size makes it impossible regardless.

## 11. Setups from "I Never Shared This Scalping Trading Strategy Course"

Source: The Secret Mindset. Five setups were offered; two were implemented and
three were rejected on evidence, not taste.

| Setup | Decision | Reason |
|---|---|---|
| 1. Failed New High/Low of the Day | **implemented** | Tests a *daily* level, a different anchor from the hourly box |
| 2. First pullback after structure shift | rejected | Same mechanism as the EMA pullback, already -0.119R |
| 3. VWAP bounce with engulfing | **implemented** | VWAP is the only non-swing, non-breakout anchor offered |
| 4. Fair value gap fill | rejected | Barot (2026) tested ~40,000 FVGs; the edge collapses to break-even once hourly-bar exit look-ahead is removed |
| 5. BOS + Fibonacci golden zone | rejected | Same mechanism as setup 2 with a different retracement band |

**Failed Daily Level** — [failed_daily_level.py](../../src/bybit_ai_exec/strategy/failed_daily_level.py).
Previous UTC day's high/low; last bar pierces by >= 0.10 ATR and closes back by
>= 0.05 ATR; a rejection wick of at least half the bar's range is required;
stop beyond the failed extreme, capped at 2.0 ATR; target the opposite day
boundary, minimum 1.5R. Measured: 385 setups, 43.6% at 1R, -0.127R.

**VWAP Bounce** — [vwap_bounce.py](../../src/bybit_ai_exec/strategy/vwap_bounce.py).
Session VWAP from UTC midnight using tick volume; an engulfing candle within
0.5 ATR of VWAP that closes away from it; stop beyond the engulfing candle's
opposite side, capped at 2.0 ATR; target 1.5R. Measured: 700 setups, 44.7% at
1R, -0.106R.

**Volume caveat:** the stored bars carry `ticks`, which is tick *count*, not
traded size. VWAP only needs relative weighting, so this is adequate, but it is
not true volume and must not be described as such.

## 12. The cost gate that overrides all of the above

`check_stop_viability()` in [costs.py](../../src/bybit_ai_exec/costs.py) is a hard,
fail-closed gate applied after the spread gate and before the EV gate. It
rejects any setup whose stop is too tight for the round-trip cost to stay under
15% of risk.

The derived minimum stop is **2.067% of price on the taker path** and **0.533%
on the maker path**. Every rule family above produces a stop near **0.05%**.
See [COST_REALITY.md](../evidence/COST_REALITY.md). No entry, target or win-rate
improvement can rescue a rule whose cost exceeds its risk.

## 13. Position sizing and margin — implemented

Source: "BTC Margin Calculation" (VT Markets / MT5 worked examples). Module:
[sizing.py](../../src/bybit_ai_exec/sizing.py).

**The one idea that matters: leverage does not change risk.** Leverage changes
how much equity is locked as margin, and therefore how far price can move
before a stop-out. It does not change the loss on a stopped-out trade, which is
set by position size and stop distance alone.

| Quantity | Formula |
|---|---|
| Notional | `qty x contract_size x price` |
| Required margin | `notional / leverage` |
| Risk-based qty | `equity x risk_pct / (stop_distance x contract_size)` |
| Stop-out distance | `(equity - maintenance_margin) / (qty x contract_size)` |

**A property worth knowing:** with risk-based sizing, the stop-out distance is
`stop_distance / risk_pct`, which always exceeds the stop distance for any
`risk_pct < 1`. So a risk-derived size can never be liquidated before its stop.
The stop-out guard therefore only fires on a hand-proposed size, which is
exactly the case it exists for.

**The spread fact that matters more than the margin math:** the source states
crypto CFD spreads on MT5 are "often $15 to $40+". At BTC $80,000 that is
**0.019% to 0.050% of price** — the same order of magnitude as the entire stop
distance every rule family produces (0.05%). On a CFD account the spread alone
consumes the whole risk budget before any fee is charged. This is a second,
independent reason the current rule families cannot work, and it is recorded in
[COST_REALITY.md](../evidence/COST_REALITY.md).

## 14. Bybit order-type selection — implemented

Source: "Bybit BTC Scalping Guide". Module:
[execution.py](../../src/bybit_ai_exec/execution.py).

The guide's central claim: a scalper's profit is decided before the entry by
two choices — whether each leg pays maker or taker, and whether the stop
triggers on Mark Price or Last Price.

### Entry

| Condition | Order type | Maker? |
|---|---|---|
| Drift <= 0.035% (the entry-side maker saving) | Static PostOnly | yes |
| Drift > saving, entry precision defines the stop | Conditional (stop entry) | no |
| Drift > saving, precision secondary | Chase Limit, capped ticks | yes |

A static PostOnly order either fills at the exact price or does not fill at
all, so it is strictly better than chasing whenever the expected drift is below
the fee saved.

### Exit

| Leg | Order type | Trigger |
|---|---|---|
| Hard stop | Market | **MarkPrice** |
| Take-profit | Reduce-only limit | LastPrice |
| Stalled trade | Chase Limit (maker) | LastPrice |
| Violent move | Market | LastPrice |

**Why the stop must be MarkPrice:** Bybit defaults `slTriggerBy` to LastPrice,
which stops out on a single-exchange wick. The existing `workflow.py` payload
omitted the field entirely, so it was silently using the default. It now sends
`slTriggerBy=MarkPrice` and `tpTriggerBy=LastPrice` explicitly.

**Why a violent exit must be a taker:** a Chase Limit exit is PostOnly, and
Bybit cancels the whole strategy after **5 PostOnly rejections**. In a
liquidation cascade the exit can be cancelled while the position stays open.

### Trailing stop

Bybit cannot accept a trailing stop on the entry order. It requires a two-step
sequence: attach the Mark Price stop atomically on `POST /v5/order/create`, then
call `POST /v5/position/trading-stop` once the position exists. `trailingStop`
is a **USDT distance, never a percentage** — a 0.15% callback on BTC at 90,000
must be converted to `135.0` before sending. Omitting `stopLoss` in the second
call leaves the existing stop untouched; passing `"0"` cancels it.

### The fee arithmetic that motivates all of it

At VIP 0: maker round-trip 0.080% of notional, taker round-trip 0.310%. The
maker/taker choice is worth **0.230% per trade**, which is several times the
entire gross edge any measured rule family has shown. See
[COST_REALITY.md](../evidence/COST_REALITY.md).

## 15. Session guard and volatility windows — implemented

Source: the optimised Bybit BTCUSDT scalping action plan, sections 3-5.
Modules: [guard.py](../../src/bybit_ai_exec/guard.py),
[windows.py](../../src/bybit_ai_exec/windows.py).

### Hard stops (guard.py)

| Limit | Default | Measured in |
|---|---|---|
| Daily loss cap | 3R | R, so it is independent of account size |
| Consecutive rule violations | 2 | count, reset by a clean trade |
| Max trades per day | 10 | count |

Two limits are kept separate on purpose. The **loss cap is about money**; the
**violation cap is about process**. A rule violation can cost nothing and still
end the session, because the decision record is the product.

`consecutive_violations` counts from the *end* of the sequence, not the total.
Counting the total would end a session that had already corrected itself.

### Windows (windows.py)

| Window | UTC | Kind |
|---|---|---|
| London open | 07:00-10:00 | priority |
| US equity open | 13:30-16:30 | priority |
| Asian mid-day | 03:00-06:00 | stand-down |
| Weekend | Sat/Sun | stand-down |
| Macro blackout | +/- 15 min of a release | stand-down |

Priority windows are **advisory**; stand-down windows are a **hard block**. The
failure mode in a thin window is not a worse price, it is an order that never
fills or fills badly.

A macro release with no timezone is **rejected**, not assumed to be UTC —
assuming would silently shift the blackout by the local offset.

### Pre-trade checklist (guard.py)

The plan's six items, fail-closed. The cost item is checked **twice**: the
caller may assert it, and a measured `cost_pct_of_risk` is checked
independently against the 15% cap. An asserted cost check is exactly the item
that gets ticked without being done.

## 16. What this plan does not fix

The action plan is a good execution framework and it is now implemented. It
does **not** resolve the project's binding constraint, and it is important not
to let a better checklist create the impression that it does.

The plan's own cost check asks whether "fees + spread stay under ~10%-15% of
total risk". Measured against the rules in this repository, the answer is **no
by a factor of 20**:

| Path | Cost in R | Plan's cap | Verdict |
|---|---|---|---|
| Taker | 3.10R | 0.15R | 20.7x over |
| Maker | 0.80R | 0.15R | 5.3x over |

So the checklist will correctly block **every** setup the current rule families
produce. That is the checklist working, not failing. See
[COST_REALITY.md](../evidence/COST_REALITY.md).

The plan also recommends an M15/M5/M1 hybrid. That is a sound structure, but it
makes the stop *tighter*, not wider, which moves cost in R further in the wrong
direction. The M1 precision layer is only viable once the stop is wide enough
to clear costs, which on the maker path means at least 0.53% of price.

**Order of work is therefore unchanged:** measure the stop-size distribution on
BTCUSDT M15 first. The execution framework is ready for when that measurement
says a viable stop exists.

## 17. Trade management — partial at 1:1, breakeven on the remainder

Source: the BTCUSDT scalp walkthrough, steps 6-7. Module:
[management.py](../../src/bybit_ai_exec/management.py).

| Step | Rule |
|---|---|
| 1 | At 1:1 R:R, close 50% and bank the gain |
| 2 | Move the stop on the remainder to breakeven **plus the round-trip cost** |
| 3 | Let the remainder run to target or a trail |

**Why the buffer matters.** A stop at the entry price is not breakeven: the
round-trip fee is already spent, so a stop at entry still loses the fee. The
buffer must cover it. `breakeven_price()` takes the round-trip cost for exactly
this reason.

**Order of checks.** A stop is evaluated before a target, because a bar that
touches both must resolve to the stop. That is the same conservative rule the
calibration uses, and it is the difference between a believable result and a
flattering one.

**A gap straight to target still takes the partial first.** Skipping it would
skip the management step entirely, which is the step this module exists to
enforce.

**Cost is charged on both legs.** The partial and the remainder each pay the
round-trip cost. Charging it once would overstate the result of exactly the
strategy being measured.

## 18. Correlated exposure — correlated pairs are one bet

Source: "BTC Manual Scalping System", section 1. Module:
[exposure.py](../../src/bybit_ai_exec/exposure.py).

The runner scans a watch list, and a list of BTCUSDT, ETHUSDT and SOLUSDT looks
like three independent opportunities. It is not: in a risk-off move all three
fall together, so three "1% risk" positions are one 3% bet on the same thing.

| Cap | Default | Catches |
|---|---|---|
| Per correlation group | 2% of equity | Three correlated longs stacking |
| Total across groups | 3% of equity | Too many positions overall |

Groups are **declared, not estimated**. An estimated correlation from a short
window is itself unstable and would make the cap flicker, which is worse than a
slightly wrong constant.

An unknown symbol gets its own group but still counts against the total cap. It
is treated as *unclassified*, not as uncorrelated with everything.

The runner calls the exposure check before offering a ticket. A ticket that
would stack a third correlated position is a portfolio problem, not a setup
problem, so it is blocked with `RISK_LIMIT` rather than silently offered.

## 19. The frozen spec and the runner

Source: audit findings F3, F5, F6, F10.

**[spec.py](../../src/bybit_ai_exec/spec.py)** — a spec is a JSON document whose
identity is the SHA-256 of its canonical form. Any edit changes the hash. A
ticket carries the hash of the spec that produced it, so a conformance run can
prove every ticket was judged against one version. Loading a spec whose hash
does not match its pin **raises**; it never warns and continues.

The shipped spec is [specs/orf-btcusdt-m15-v1.json](../../specs/orf-btcusdt-m15-v1.json).
Its `min_stop_frac` is 0.6%, which clears the 0.533% maker floor. A spec that
claims a floor the cost model does not support is rejected by
`check_viability_floor()`, because it would make the runner look broken rather
than mis-specified.

**[faults.py](../../src/bybit_ai_exec/faults.py)** — the closed vocabulary R1
needed. A **fault** resets the streak; a **non-execution outcome** does not.

| Faults (reset the streak) | Outcomes (do not) |
|---|---|
| `transport_error`, `journal_io_error` | `no_setup`, `cost_blocked` |
| `spec_mismatch`, `unhandled_exception` | `outside_session`, `spread_blocked` |
| `risk_check_error`, `data_unavailable` | `ticket_expired`, `ticket_rejected` |
| `clock_unverified` | `owner_declined` |

Conflating the two would make R1 unachievable in a quiet market (every
`NO_SETUP` would look like a fault) or meaningless in a broken one (a transport
failure would look like a quiet market).

**[runner.py](../../src/bybit_ai_exec/runner.py)** — the single operational caller.
It owns the lifecycle nothing else owned: verify pin → open session → per cycle
classify window, fetch bars, run the rule, route through `finalise()`, record
the decision, alert → close session → record faults → qualify.

Two invariants it cannot break, by construction:

1. **`finalise()` is the only path to a TICKET.** The runner calls the strategy
   `scan()`, which already routes through `finalise()`. The runner never
   constructs a `ScanResult` itself.
2. **The runner never submits an order.** It produces a ticket and an alert.
   Submission stays behind the workflow's literal `CONFIRM` gate, which the
   owner supplies. A runner that could submit would make the objective's
   "owner confirms every trade" false.

A session qualifies for R1 only when it has **no faults** and **at least one
recorded decision**. The decision requirement is the one the audit found
missing: ten empty sessions could otherwise satisfy R1 without anything being
watched.
