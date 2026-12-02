# Owner decision sheet: B1 preliminary Demo study

Status: **DECIDED 2026-12-02.** The owner accepted the Planner's recommendations on all six items; the record is
[DECISIONS.md](../01-charter/DECISIONS.md) D14-D20. The checkboxes below are kept as the record of what was chosen.
Demo only.
Plan: [NEXT_STAGE_PLAN.md](./NEXT_STAGE_PLAN.md). Rules: [B1_FORWARD_PREREGISTRATION.md](./B1_FORWARD_PREREGISTRATION.md).

Honest scope: completing this study can support further testing. It cannot by itself verify that B1 is profitable.
B1 stays `INSUFFICIENT_EVIDENCE` and not approved for strategy trading.

## 1. Trial thresholds (judged on closed B1-C paper trades, mean net R)

| At | If the result is | The rule says | It means | It does not mean |
|---|---|---|---|---|
| 10 trades | anything | report only | a first look | any decision |
| 20 trades | mean -0.25R or worse | retire B1 | clearly worse than the backtest | that no edge ever existed |
| 20 trades | between -0.25R and +0.10R | extend to 40 (once) | compatible with both the backtest and zero | weak support |
| 20 trades | +0.10R or better | continue | not contradicted so far | that an edge is confirmed |
| 40 trades or the cap, with at least 20 | mean +0.10R or better and 90% lower bound -0.15R or better | owner review | broadly consistent with the backtest | verification or permission to leave Demo |
| 40 trades or the cap, with at least 20 | anything else | retire | forward data do not support the backtest level | proof of no edge |
| Cap reached with fewer than 20 | any | inconclusive | too few signals to say anything | anything about edge |

What these numbers can do (Checker's resampling of the 149 baseline trades): at 20 trades a true +0.15R edge is retired
about 8% of the time; a true -0.10R edge is continued about 25% of the time and retired about 40%. They can rule out a
clearly bad strategy much better than they can confirm a good one.

Choose one:

- [x] **A. Approve as proposed** (recommended): -0.25R / +0.10R at 20; +0.10R and -0.15R at 40; 24-month cap. **CHOSEN — D15.**
- [ ] **B. Stricter** (retire sooner): give the numbers you want. More false retirements of a real edge.
- [ ] **C. Looser** (retire later): give the numbers you want. More time spent on a weak result.

Whatever you choose, the numbers must be fixed before the first forward signal and never changed after.

## 2. Official start time

The forward test starts only after **both**: your approval of section 1, and reliable collection (below). Recommended
definition of "reliable collection ready":

1. Cards T-S1, T-S2 and T-S3 each have a Checker PASS.
2. A dry run of at least 3 days (18 closed bars) with scheduled refresh and scan, zero missing bars, and every forced failure test visibly BLOCKED.
3. You have written down the signal-log head hash outside the repo.

On approval the spec's provisional `freeze_utc` is re-stamped and re-hashed; the first bar opening after that time is the first forward bar.

- [x] **A. Start after approval AND the readiness test above** (recommended). **CHOSEN — D16.**
- [ ] **B. Start at approval** even if collection is not yet proven (gaps are then possible and reported).
- [ ] **C. Other:** ______

## 3. D14: the extension if fewer than 20 trades finish by the 24-month limit

Today the proposal is: the owner may ask for one extension of up to 12 months, recorded before any outcome is read.
Recommendation: decide the policy now, on trade count and data completeness only, never on profitability.

| Option | Rule | Trade-off |
|---|---|---|
| **A. Automatic, once** (recommended) | If at 24 months there are fewer than 20 closed trades **and** at least 95% of expected scans are on record **and the signal-log hash chain verifies against an anchor written outside the repo**, one extension of 12 months applies automatically. If completeness is below 95%, the extension still applies but the result is reported as data-limited. | Removes any chance of deciding after seeing a result; fixed in advance. The anchor condition is added because a heartbeat is written by the same job that could be silently failing: a job that runs but logs nothing would otherwise count as complete |
| B. On request, once | You may request it, recorded in DECISIONS.md before reading any outcome | Keeps discretion; discretion is the risk |
| C. None | At the cap with fewer than 20 trades the result is inconclusive and the study ends | Simplest; may end with no information |

- [x] A   - [ ] B   - [ ] C   **CHOSEN — D14 (approved, with the anchor condition).**

The B1-C rate is about 23 BTC trades a year, so 20 trades is roughly 10 months and 24 months should normally suffice.

## 4. Other choices needed to proceed

| # | Choice | Options | Recommendation |
|---|---|---|---|
| 4.1 | Forward data access | (1) a permitted machine runs the refresh, or (2) you copy the CSV from a permitted machine on the schedule (format in the plan, section 4) | **CHOSEN: option 2 — D19.** The refresh does not run on the trading machine |
| 4.2 | Alert sink | local file and console, or also a push channel (for example Telegram) | local first |
| 4.3 | Code-change approvals (cards T-F1, T-F2, T-F4) | approve each, or hold | approve: they close fail-open gaps; no trading behaviour changes |
| 4.4 | Ticket maximum age (card T-T1b) | for example 5, 15 or 60 minutes, or "expire at the next H4 open" | **CHOSEN: 5 minutes, or expiry at the next H4 open, whichever is sooner — D17.** A parameter with no default |
| 4.5 | Owner approval to append new trial rows for the study variants | yes / no | yes, append only; no existing row changes |
| 4.6 | Fee measurement | run about 30 more Demo fills with your `CONFIRM` (card T-B-fills) | yes, before the executable study is called final |
| 4.7 | Roles | keep Claude agents as stand-ins, or move Maker work to DeepSeek and Checker work to Codex now | move now; log it in DECISIONS.md |
| 4.8 | Funding carry | stays a separate, later task | leave it |
| 4.9 | Ordering of the confirmation-path fixes | (a) T-F1 and T-F4 before any change to `assert_demo_environment`, or (b) no constraint | **CHOSEN: (a) — D18.** The `[MAINNET]` label and the `DRY_RUN` fail-open are only harmless because the demo lock refuses non-demo endpoints |

## 5. What happens after you decide

1. PM records your choices in DECISIONS.md and updates the pre-registration (status from PROPOSED to approved).
2. The spec's `freeze_utc` is re-stamped and the spec re-hashed (card T-A1 follow-up); the Checker re-verifies the pin.
3. Cards run in the order in [NEXT_STAGE_PLAN.md](./NEXT_STAGE_PLAN.md); nothing starts the forward clock before section 2 is met.

No orders are placed by any of this. Owner confirmation stays mandatory for every ticket. Risk sizing, leverage and loss limits remain yours.
