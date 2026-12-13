# Daily-entry system: expected result and requirements

Status: proposed 2026-12-01. Written for the owner. Demo only; live is not
authorized and no strategy is approved (see [OBJECTIVE.md](../01-charter/OBJECTIVE.md)).

Risk management (sizing, leverage, loss limits) is owner-managed and is not
part of these requirements. Nothing here derives a figure from risk sizing.

## 1. The goal

Every trading day the owner gets **one reviewed, cost-checked entry decision**:
either a trade ticket to confirm, or a journaled `NO_SETUP` / `BLOCKED` with a
reason. The owner confirms every order. The AI never arms, confirms or places.

"Daily entry" is read here as *an entry opportunity most days*, not *a trade
forced every day*. A system that must trade daily will trade through days with
no edge and pay cost for nothing, so the requirement is daily **coverage**,
with entries only where a validated rule fires.

## 2. What the evidence allows today

| Fact | Source | Consequence |
|---|---|---|
| Scalping (M15/H1/H4 opening-range fade) has no edge on BTCUSDT | [SCALPING_CLOSURE.md](../04-strategies/SCALPING_CLOSURE.md) | Cannot be the daily source |
| Cost binds at M15 and H1 (0.552R, 0.263R at median stop) | [METHOD_DECISION.md](../04-strategies/METHOD_DECISION.md) | Short timeframes need stops wide enough to clear cost |
| B1 (H4 trend follower) is positive net on BTC, ETH, SOL; passes V2 on BTC only | [METHOD_DECISION.md](../04-strategies/METHOD_DECISION.md) | The only candidate, and not adopted |
| B1 cadence: 149 / 139 / 127 trades over 6.4 / 5.7 / 5.1 years | same | about 23 / 24 / 25 trades a year per symbol |
| B2 (H1 compression breakout) is marginal on cost, not run | same | Unknown; the first candidate for more frequency |

**The gap.** Three B1 symbols together give about 70 trades a year, roughly
one every five days. A daily cadence of about 250 entries a year is about 3.5
times that. B1 alone cannot reach it, and no amount of tuning should be used to
close the gap. Extra frequency must come from additional validated sources.

## 3. Expected result

At the end of this requirement set the owner has:

1. **A daily session** that runs preflight, scans the watch list, and journals a
   decision per symbol per card. Every day has a record.
2. **A portfolio of validated cards**, each a frozen, hash-pinned spec that
   passed the Stage 2 gates (V0-V5). Candidates: B1 (BTC, plus ETH/SOL only if
   they pass), B2 (if it passes), and any later card.
3. **A cadence report** stating, from the journal, how many days produced a
   ticket, a `NO_SETUP`, or a `BLOCKED`, and why.
4. **An honest outcome.** If validated cards fire on about N days a year, the
   report says N. It does not inflate N to hit "daily".

Expected cadence, stated as a hypothesis to be measured, not a promise:

| Source | Entries per year (measured or to measure) |
|---|---|
| B1 BTC / ETH / SOL, H4 | about 70 (measured) |
| B2 H1 compression breakout, 3 symbols | unknown; to be measured in V1 |
| Additional symbols for B1 (liquid perpetuals) | to be measured, each must pass its own gates |

If the validated total stays below daily, the system still delivers a daily
*session*, and the shortfall is reported rather than hidden.

## 4. Functional requirements

| ID | Requirement |
|---|---|
| F1 | `preflight` exits 0 before any session; a failed preflight blocks the day and is journaled |
| F2 | One scheduled daily session scans every enabled symbol x card and writes one decision record each |
| F3 | Decisions use the closed vocabulary `NO_SETUP`, `BLOCKED`, `TICKET`, each with a reason code |
| F4 | A `TICKET` shows side, entry, stop, target or exit rule, expected gross move, round-trip cost, entry type (maker or taker) |
| F5 | Orders require the literal `CONFIRM` after the card is printed; no other path submits |
| F6 | A card is loaded only from a frozen spec whose hash matches `specs/`; an edited rule is a new spec and a new trial |
| F7 | Open positions are managed by the card's stated exit rule and reconciled against the exchange each session |
| F8 | A daily summary lists decisions, tickets, confirmations, fills, refusals and operational faults |
| F9 | The cadence report is generated from the journal alone |

## 5. Strategy and validation requirements

| ID | Requirement |
|---|---|
| S1 | Every card passes V0 (cost) through V5 before it is enabled; V3 needs a pre-registered parameter grid |
| S2 | Every grid cell and variant is recorded in `docs/evidence/trials.jsonl` so the Deflated Sharpe counts all trials |
| S3 | A card's net expectancy is measured after the cost model, using measured fills once G1.3 passes |
| S4 | A symbol is enabled for a card only if that symbol passes on its own data; passing on BTC does not enable ETH or SOL |
| S5 | New frequency sources are added one at a time, each pre-registered before its result is seen |
| S6 | Raising frequency by loosening a rule (smaller lookback, no trend filter) is rejected unless it passes the gates as a new trial |
| S7 | Forward Demo (V7) runs before any card is called qualified |

## 6. Data and cost requirements

| ID | Requirement |
|---|---|
| D1 | H1 and H4 bars from 2020 onward for every enabled symbol, verified by `scripts/verify_data.py` |
| D2 | Funding history for every enabled symbol |
| D3 | Open interest history (currently missing) if any card uses it |
| D4 | Cost defaults replaced by measured values: at least 50 Demo fills (20 today); measured fees are 1.10x the model |
| D5 | Fee tier re-verified against the account before any cost claim |

## 7. Operational requirements

| ID | Requirement |
|---|---|
| O1 | A scheduler that starts the daily session (none exists today) |
| O2 | An alert when a ticket is ready, with time, pair and entry; sink to be chosen by the owner |
| O3 | R1: 10 consecutive fault-free daily sessions; a fault resets the count |
| O4 | R2: 20 tickets per card at 100% rule agreement |
| O5 | R3: complete decision-and-outcome record per card, reported by card, symbol and session |
| O6 | Partial-fill lifecycle scenario run when a counterparty is available (11 of 12 scenarios pass today) |

## 8. Out of scope

- Autonomous order placement or confirmation.
- Mainnet trading.
- Risk sizing, leverage and loss limits (owner-managed; existing code guards are left as they are).
- A guarantee of profit or of a trade every day.

## 9. Delivery order

| Phase | Work | Done when |
|---|---|---|
| 1 | Objective rewrite; cost measurement to 50 fills (needs owner `CONFIRM`) | G1.3 passes |
| 2 | B1 grid on BTC (V3), then V4 and V5 | B1 on BTC has a full gate verdict |
| 3 | B2 cost check (V0) and sample size (V1) | B2 is either dropped or pre-registered |
| 4 | Scheduler, alert sink, daily summary, cadence report | O1, O2, F8, F9 met |
| 5 | Add symbols or cards one at a time through S1-S5 | Validated cadence is measured |
| 6 | R1 on Demo, then R2 and R3 per card | Owner can judge each card from the record |

## 10. Decisions the owner must make

1. **Is "daily" coverage enough, or must there be a ticket every day?** The first is deliverable. The second needs lower-quality entries and the evidence does not support it.
2. **Which symbols?** Today only BTCUSDT is allowlisted and only BTC passes V2 for B1.
3. **Alert sink** for tickets (O2).
4. **Whether to pursue B2** after its cost check, or accept B1's cadence.
