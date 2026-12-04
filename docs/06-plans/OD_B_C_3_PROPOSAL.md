# OD-b, OD-c, OD-3: planner proposal (for owner decision)

**Status:** approved as proposed, **D39** (2026-12-05), in
[DECISIONS.md](../01-charter/DECISIONS.md). These three decisions gate
FD-1b, the first real-data funnel run ([FUNNEL_DEV_CARD.md](cards/FUNNEL_DEV_CARD.md)).
Risk sizing, leverage and loss limits are outside this page.

## Summary

| Decision | Proposal | Why it matters |
|---|---|---|
| OD-b | `n` = closed trades per cell; floor = **30** | Ranking labels nothing `GOOD` while the floor is unset |
| OD-c | **Yes**: PF, WFE and Monte Carlo drawdown as descriptive output only, never gates | They are produced nowhere until answered |
| OD-3 | **Prospective population:** bars opening on or after **2026-12-07 00:00 UTC**, sealed from now on | The audit found no unseen history; without a population nothing can be verified |

You can approve all three, or any one separately.

---

## OD-b: sample floor

**Question.** Stage 1 counts trades, setups and bars per cell, and `n` is
`None` until one is chosen ([FD1A_FUNNEL_STAGES.md](../03-methodology/FD1A_FUNNEL_STAGES.md)).
Then a minimum `n` is needed before a cell can be ranked `GOOD`.

**Proposal.**
- `n_definition = "trades"`: closed trades. R is earned per trade, so the
  estimate's uncertainty scales with trades; setups include trades that
  were never taken, and bars measure time rather than evidence.
- `floor = 30` closed trades per cell.

**Reasoning.** At 30 trades, the standard error of mean R is roughly the
per-trade R spread divided by 5.5. That is enough to separate a clearly
negative cell from a plausible one, and it is a screen, not a verdict:
verification still runs on gates V0-V7 and the DSR deflation test. B1
gives about 149 trades over about 6.4 years on BTC H4, so a stricter
floor (for example 50) would leave most H4 window cells
`INSUFFICIENT_SAMPLE`.

**Alternatives.** 50 (stricter, fewer H4 cells survive) or 20 (looser,
noisier ranking). Changing the floor later counts as a new stage config
version.

## OD-c: descriptive metrics

**Question.** Should profit factor (PF), walk-forward efficiency (WFE)
and Monte Carlo drawdown be produced?

**Proposal: yes, descriptive only.** They are set in the config's
`descriptive_metrics` flags and appear in reports. A test already asserts
that `gates.py` cannot read them; that stays. They never change a gate,
a label or a rank.

**Reasoning.** Reviewers expect them, and they show shape (how
concentrated profits are, how much results fall from in-sample to
out-of-sample) that mean R hides. The risk is that they become informal
gates; keeping them out of `gates.py` and the labels prevents that.

## OD-3: protected verification population

**Situation.** The exposure audit
([OD3_EXPOSURE_AUDIT.md](OD3_EXPOSURE_AUDIT.md)) found
`NO_PROTECTED_VERIFICATION_POPULATION_ESTABLISHED`. All stored history up
to about 2026-12-01 has been used or cannot be shown unused
(`UNKNOWN != UNSEEN`). Re-fetching bytes does not restore unseen status.
So no past period can be the population.

**Proposal: prospective (forward) population.**
- **Population:** BTC, ETH and SOL USDT linear bars (H4 and H1) opening on
  or after **2026-12-07 00:00 UTC**.
- **Sealing:** development and selection code must not read bars at or
  after that time. The FD-1a holdout guard (`refuse_holdout`) gets this
  cut-off. Refreshes may store the bars; only a verification run (T-X9)
  may read them, once per frozen candidate.
- **Evidence:** a manifest of the cut-off and a dataset identity
  (01A) for each sealed file, recorded at each refresh, so the Checker
  can show the data was not used in development.
- **Purge:** the D32 purge/embargo gap applies at the cut-off.

**Honest cost.** Verification waits for data to accrue. At B1's rate of
about 23 trades a year per symbol on H4, three symbols reach about 30
trades in roughly 5-6 months and 70 in about a year. H1 accrues faster
but needs its own exposure check. Development (FD-1b, experiments) can
proceed on the existing history meanwhile.

**Alternatives.**
- A held-out symbol not yet examined: blocked by OD-2 (no other-symbol
  runs for now).
- A past period labelled unseen: contradicts the audit.

**What it needs next if approved:** a small card to set the cut-off in
the guard and the stage config, and to record the seal evidence. That is
implementation work and needs its own go.

---

## How to approve

Reply, for example, "approve OD-b, OD-c, OD-3 as proposed", or change any
value (for example "OD-b floor 50"). The planner then records one
D-number and updates the FD-1a config card.


Implementation card: [D39_IMPL_PROMPT.md](cards/D39_IMPL_PROMPT.md).
