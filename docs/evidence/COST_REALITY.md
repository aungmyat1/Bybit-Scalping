# Cost reality check

**Verdict: every rule family tested so far is structurally unprofitable on Bybit
perpetual futures, and no amount of entry or target tuning can fix it.**

This document exists because the calibration results in
[CALIBRATION_RESULT.md](CALIBRATION_RESULT.md) are *gross of costs*. Gross
numbers are not the decision. This is the decision.

## 1. The arithmetic

Bybit USDT perpetual, standard tier:

| Component | Rate |
|---|---|
| Taker fee | 0.055% per side |
| Maker fee | 0.020% per side |
| Assumed slippage, market entry | 0.100% |
| Assumed slippage, limit entry | 0.020% |

Round-trip cost as a fraction of notional, from
[costs.py](../../src/bybit_ai_exec/costs.py):

| Path | Fee | Slippage | Total |
|---|---|---|---|
| Taker in, taker out | 0.110% | 0.200% | **0.310%** |
| Maker in, maker out | 0.040% | 0.040% | **0.080%** |

Cost in R is `round_trip / stop_fraction`. That single line is the whole
problem.

## 2. What the rules actually produce

Measured over the stored FX M15 bars, median stop distance as a fraction of
entry price:

| Rule | Setups | Median stop | Cost in R (taker) | Cost in R (maker) |
|---|---|---|---|---|
| Opening Range Fade | 494 | 0.048% | **3.10R** | 0.80R |
| EMA Pullback | 2108 | 0.087% | **3.10R** | 0.80R |
| Hourly Box Sweep | 2087 | 0.047% | **3.10R** | 0.80R |
| Failed Daily Level | 385 | 0.048% | **3.10R** | 0.80R |
| VWAP Bounce | 701 | 0.053% | **3.10R** | 0.80R |

Every family lands on a stop near 0.05% of price, because every family places
its stop just beyond a recent wick, and a recent wick on M15 FX is about five
basis points.

The taker cost is **3.10R**. The trade risks 1R and pays 3.1R to enter and
exit. The breakeven win rate at a 1R target is **205%**.

The maker cost is **0.80R**. Breakeven win rate at 1R is **90%**. The best
measured hit rate at 1R across all five families is 51.4%.

## 3. The derived minimum stop

From `min_viable_stop()`: for the cost to stay at or below 15% of risk, the
stop must be at least

| Path | Minimum stop |
|---|---|
| Taker | **2.067% of price** |
| Maker | **0.533% of price** |

The rules produce 0.05%. They are short by a factor of 41 on the taker path and
11 on the maker path.

This is not a tuning problem. A tighter stop makes the cost *worse*; a wider
stop changes the setup into a different trade. The rule families are
incompatible with the venue's fee schedule at the timeframe they were tested
on.

## 4. Why the FX calibration cannot settle this

The stored bars are FX M15 from VT Markets, bid-only. Three consequences:

1. **No ask price**, so the spread gate is skipped and real cost is understated.
2. **FX volatility is not crypto volatility.** A 0.05% M15 wick on EURUSD is
   normal; BTC's M15 wicks are several times wider, so the same rule on BTC
   would produce wider stops and a lower cost in R.
3. **The fee schedule is Bybit's, not VT Markets'.** Applying a crypto fee to
   an FX backtest is a category error in both directions.

So the honest statement is: *on FX M15 with Bybit fees, these rules are
impossible.* Whether they are possible on BTCUSDT M15 is **untested**, because
no crypto bars exist on this machine.

## 5. What would have to be true

For a rule family to clear the taker path at a 1R target, it needs a stop of at
least 2.07% of price. On BTCUSDT at 90,000 that is a stop 1,860 points wide.
That is not a scalp; it is a swing trade.

For the maker path, the stop must be at least 0.53% of price — 480 points on
BTC at 90,000. That is achievable on M15 BTC, and it is the only path with a
plausible breakeven win rate (90% at 1R is still too high; at 2R it is 60%,
which is at the edge of what the measured hit rates reach).

**Therefore the only viable configuration is:**

- Maker entry (PostOnly limit), maker exit (PostOnly limit at target)
- Stop at least 0.53% of price
- Target at least 2R, so the breakeven win rate is 60% rather than 90%
- BTCUSDT, not FX, because only BTC produces stops that wide on M15

## 6. What this changes in the plan

| Item | Before | Now |
|---|---|---|
| Rule families | 5 tested, all "negative" | 5 tested, all **structurally impossible** at their stop size |
| Blocker | "no edge found" | **"no viable stop size found"** — a different and more basic problem |
| Next step | test more rule families | **fetch BTCUSDT M15 bars and re-measure stop size before testing any rule** |
| Cost gate | `MAX_FEE_R = 0.15` advisory | `check_stop_viability()` **hard gate**, fail-closed |

## 7. The one measurement that decides the project

Before writing another rule, measure the distribution of
`stop_distance / entry` for candidate setups on **BTCUSDT M15**. If the median
is below 0.53%, no maker-path scalp is possible and the project must move to a
higher timeframe. If it is above 0.53%, the maker path is open and the existing
rules can be re-tested on the correct instrument.

That measurement needs BTCUSDT bars, which do not exist locally. Fetching them
is the next task, and it is a prerequisite for every strategy decision that
follows.

## 8. Honest limits of this document

- The slippage assumptions (0.100% market, 0.020% limit) are **assumptions**,
  not measurements. They are plausible for BTCUSDT but unverified.
- Bybit fee tiers vary with 30-day volume and VIP level. The standard tier is
  used; a VIP tier would lower the taker fee but not enough to close a 41x gap.
- Funding is not included. On a scalp held for minutes it is usually zero, but
  a position held across a funding timestamp pays it.
- The FX stop measurements are a **proxy** for BTC stop sizes, not a
  substitute. Section 7 exists precisely because this proxy is not good enough.

## 9. The spread is a second, independent blocker

The margin source ("BTC Margin Calculation") states crypto CFD spreads on MT5
are "often $15 to $40+". At BTC $80,000 that is **0.019% to 0.050% of price**.

Every rule family produces a stop near **0.05%** of price. So on a CFD account
the spread alone equals the entire risk budget, before any commission is
charged. This is independent of the fee problem in section 2 and points the same
way: the stop distance is too small for the venue, not the other way round.

On Bybit perpetual futures the spread is far tighter than a CFD, so this
particular blocker is a CFD-account problem. It is recorded because the project
must not be run on a CFD account, and because it is a second confirmation that
stop distance is the binding constraint.

## 10. Leverage does not change risk

From the same source, and worth stating because it is the most common
misconception in the material reviewed:

| Leverage | Margin on 0.1 BTC at 80,000 | Loss if stopped 1,000 lower |
|---|---|---|
| 1:100 | 80.00 | 100.00 |
| 1:500 | 16.00 | 100.00 |

The loss is identical. Leverage only changes how much equity is locked, and
therefore how far price can move before a stop-out. Sizing must come from risk
per trade, never from available margin. Implemented in
[sizing.py](../../src/bybit_ai_exec/sizing.py).

## 11. Correction — the cost-in-R figures were understated

An independent audit found that the table in section 2 was wrong. `cost_in_r`
clamped the stop distance to a 0.1% floor, so a stop *tighter* than the floor
reported a **smaller** cost than it really has — the opposite of conservative.
The clamp has been removed and the numbers below are the unclamped values.

| Rule | Median stop | Cost in R (taker) | Cost in R (maker) |
|---|---|---|---|
| Opening Range Fade | 0.048% | **6.46R** | **1.67R** |
| EMA Pullback | 0.087% | **3.56R** | **0.92R** |
| Hourly Box Sweep | 0.047% | **6.60R** | **1.70R** |
| Failed Daily Level | 0.048% | **6.46R** | **1.67R** |
| VWAP Bounce | 0.053% | **5.85R** | **1.51R** |

The earlier figures (3.10R / 0.80R) were the clamped values. The conclusion is
unchanged and in fact stronger: the cost exceeds the risk by a factor of 3.6 to
6.6 on the taker path and 0.9 to 1.7 on the maker path.

Breakeven win rate at a 1R target, corrected:

| Rule | Taker | Maker |
|---|---|---|
| Opening Range Fade | 373% | 133% |
| EMA Pullback | 228% | 96% |
| Hourly Box Sweep | 380% | 135% |
| Failed Daily Level | 373% | 133% |
| VWAP Bounce | 343% | 126% |

No win rate above 100% is achievable, so on the taker path every family is
impossible by arithmetic alone. On the maker path the best case (EMA at 96%)
is still above the 51.4% best measured hit rate.

The derived minimum stop is unchanged, because it was computed from the
round-trip percentage rather than from the clamped cost: **2.067% of price on
the taker path, 0.533% on the maker path**.

## 12. Audit findings applied

An independent audit of this repository produced 13 findings. The status of
each:

| ID | Severity | Finding | Status |
|---|---|---|---|
| F1 | BLOCKER | Cost-in-R understated by the `MIN_STOP_FRAC` clamp | **fixed** — clamp removed, section 11 |
| F2 | BLOCKER | Cost gate only in Opening Range Fade | **fixed** — `finalise()` is now the only path to a TICKET |
| F3 | HIGH | No session runner | **open** — the next build item |
| F4 | HIGH | R1 can count empty sessions | **fixed** — `fault_free_streak(decisions=...)` requires coverage |
| F5 | HIGH | Strategies have no operational caller | **open** — depends on F3 |
| F6 | HIGH | No frozen, versioned strategy spec | **open** |
| F7 | HIGH | Report not reproducible (wall-clock stamp) | **fixed** — stamp derives from the journal |
| F8 | HIGH | Journal records no cost paid per ticket | **fixed** — `fee_usd`, `slippage_usd`, `funding_usd` |
| F9 | HIGH | Final safety callbacks fail open on `None` | **fixed** — only an explicit `True` passes |
| F10 | MEDIUM | R1 does not define a fault | **open** — needs fault categories |
| F11 | MEDIUM | Profit/edge language outside the non-claim framing | **partly** — section 11 scopes the claims to dataset and venue |
| F12 | MEDIUM | Tests assert worked-example constants | **accepted** — they are regression checks, not coverage |
| F13 | MEDIUM | Objective-dependent behaviours untested | **partly** — gate reachability, fail-closed callbacks and report determinism now have tests |

The audit's own summary of the one thing to fix was: *"Fix the cost accounting
and make the viability gate mandatory for every emitted ticket."* Both are done.

F3, F5 and F6 remain the blockers for R1 and R2, and they are the same
underlying gap: there is no runner.

## 13. Audit findings F3, F5, F6, F10 applied

| ID | Finding | Status |
|---|---|---|
| F3 | No session runner | **fixed** — `runner.py` owns the lifecycle |
| F5 | Strategies have no operational caller | **fixed** — the runner calls `rule_for(strategy)` |
| F6 | No frozen, versioned strategy spec | **fixed** — `spec.py` + `specs/orf-btcusdt-m15-v1.json` |
| F10 | R1 does not define a fault | **fixed** — `faults.py` closed vocabulary |

The runner's qualification rule is now: **no faults AND at least one recorded
decision**. Both conditions are required. The decision condition is the one the
audit found missing — ten empty sessions could otherwise satisfy R1 without
anything being watched.

### What is still not done

R1, R2 and R3 are now *reachable* but not *reached*:

- **R1** needs 10 real sessions against live BTCUSDT data. The runner exists and
  is tested with injected bars, but no live bar source is wired, because no
  crypto bars exist on this machine.
- **R2** needs 20 tickets compared against the frozen spec. The spec exists and
  is hash-pinned; the comparison harness does not.
- **R3** needs a populated journal. The report is now deterministic and reads
  only the journal, but the journal is empty.

The blocker is unchanged and is not code: **there is no BTCUSDT bar data**. The
next action is still to fetch it and measure the stop-size distribution, because
if the median stop is below 0.533% the runner will correctly block every
candidate and R1 will record ten fault-free sessions with zero tickets.
