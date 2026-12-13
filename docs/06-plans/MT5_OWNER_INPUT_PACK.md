# MT5 backtest: owner input pack

Status: **prepared 2026-12-02 by the Planner.** This is the form to fill in. It
authorises nothing and starts no run.

Companion documents: [MT5_BACKTEST_PROCEDURE.md](../05-operations/MT5_BACKTEST_PROCEDURE.md)
(the procedure), [MT5_STRATEGY_DATABASE.md](../05-operations/MT5_STRATEGY_DATABASE.md) (the 32
candidates), [DECISIONS.md](../01-charter/DECISIONS.md) D25 (no agent starts a
Tester run).

---

## 1. Why this pack exists

The MT5 port is built and its tests pass, but **nothing can run**. Every unit is
`BLOCKED`, and the blockers are not code — they are facts only you hold: a file
path, a cash value, a time offset, a definition, and one real report.

This pack turns those into a form. Fill what you can, leave the rest blank, and
the Planner will tell you exactly which card each blank unblocks.

**Nothing here is a decision about strategy.** It is all plumbing.

---

## 2. The five inputs

### 2.1 `data_admission.csv` — the path

| Field | Your answer |
|---|---|
| Absolute path to `data_admission.csv` | |

**What it is.** A CSV with one row per data source, carrying `source_id` and
`owner_verdict`. The code reads it and refuses any source whose verdict is not
`ADMIT`. It is read-only; nothing writes to it.

**Where it goes.** `mt5/backtest/config.json` → `data_admission_csv`. It is
`null` today, and while it is null every non-BLOCKED unit is refused.

**What it unblocks.** The D0 gate for every unit. Without it, no unit can leave
`BLOCKED` regardless of anything else.

**If you do not have one.** Say so. The Planner will write the schema and a
template, and you fill the verdicts. That is a small card, not a blocker.

---

### 2.2 Money per R — the cash value of one unit of risk

| Field | Your answer |
|---|---|
| Money per R (account currency) | |
| Currency | |

**What it is.** The MT5 report gives profit in cash. EdgeLab's gates work in R
(profit divided by the risk taken). To convert one to the other, the code needs
to know what one R is worth in cash.

**Why you and not the code.** Risk sizing is owner-managed (D1). The code will
not guess it, and it will not derive it from your account size.

**What it unblocks.** Every EdgeLab field mapping. Without it, every run returns
`INSUFFICIENT_EVIDENCE` with the reason "money_per_r not given".

**A note on precision.** This is a *conversion constant for reporting*, not a
position-sizing instruction. If you change your risk per trade later, past runs
keep the value they were recorded with.

---

### 2.3 The broker server's offset from UTC

| Field | Your answer |
|---|---|
| Server UTC offset (hours, e.g. `+2` or `+3`) | |
| Does it observe daylight saving? | yes / no |

**What it is.** MT5 timestamps are in the broker's server time, not UTC. Every
EdgeLab field needs a UTC time. Without the offset, the code cannot place a
trade on the timeline, and it refuses rather than guessing.

**Why it matters more than it looks.** A one-hour error moves trades across
session boundaries and across day boundaries. It would silently change which
trades fall in which year, and the per-year gate would then be measuring the
wrong thing.

**What it unblocks.** The `executed_at` field on every trade.

**If the server observes daylight saving**, say so and give the offset in
*winter* time. The code needs to know whether to apply a seasonal shift, and
that is a decision, not a guess.

---

### 2.4 A market-condition definition

| Field | Your answer |
|---|---|
| How should "market condition" be defined for the evidence record? | |

**What it is.** EdgeLab's regime gate asks whether a result holds in more than
one market condition. It needs a definition of "condition" that is fixed before
the run, not chosen after seeing results.

**Why it cannot be left to the code.** Any definition the code invents is a
researcher degree of freedom — the thing the gates exist to remove. It must be
yours, and it must be written down before the first run.

**Three options, in order of how much they cost you:**

| Option | Definition | Cost | Risk |
|---|---|---|---|
| **A. Calendar year** (recommended) | Each calendar year is a condition | None — the data already has dates | Coarse; a year can contain both a bull and a bear leg |
| **B. Trailing return sign** | Up if the prior 90 days' return is positive, down otherwise | One parameter (90 days) | The parameter is a degree of freedom |
| **C. Owner-named periods** | You list the periods and their labels | Your time | Most honest, least reproducible by anyone else |

**Recommendation: A.** It adds no parameter, it is reproducible, and the
per-year gate already exists in the code. Option B adds a tuning knob to solve a
problem that a per-year split already solves.

**What it unblocks.** The `regime` field on every trade, and the regime gate.

---

### 2.5 One real Tester report

| Field | Your answer |
|---|---|
| Path to a real MT5 Strategy Tester report (`.html` or `.xml`) | |
| Which EA and symbol it came from | |

**What it is.** The report parser has only been tested against reports the Maker
wrote by hand. Real MT5 reports differ in label wording, column order and
encoding between builds. The parser needs one real file to check against.

**What it unblocks.** Confidence in the parser. Without it, the first real run
may fail on a label the parser does not recognise — which is a safe failure
(it refuses), but it wastes a run.

**It does not need to be a good result.** Any completed report works, including
a losing one. The parser is being checked, not the strategy.

**What to send.** The file itself, not a screenshot. The parser reads the HTML
or XML.

---

## 3. The strategy question

You asked for "a strategy that has an EA". The database has **15 candidates with
an EA**, and all 15 are `BLOCKED`. The blockers are not equal, and one candidate
is much closer than the rest.

### 3.1 The closest candidate: `EMAPULLBACK-EA-ONLY`

| Field | State |
|---|---|
| EA | **exists** — `P1144985_EMAPullback.mq5`, sha256 recorded |
| Blockers | **one**: `rule_text: MISSING` |
| Everything else | not yet assessed, because there is no rule text to assess against |

**This is the cheapest path to a first real run.** Every other EA-bearing
candidate has 10 blockers; this one has 1. The missing piece is a written rule:
entry, exit, stop, and the parameters.

**What I need from you:** either the rule text, or permission to derive it from
the `.mq5` source. Deriving it is a Maker card — read the EA, write the rules
down, and have a Checker confirm the rules match the code. That is a few hours,
not a few days.

**Why this matters more than B1.** B1 has no EA at all. Writing one and proving
trade-for-trade parity with the Python version is a much larger job, and it is
the wrong first step: you would be building an EA before knowing whether the MT5
pipeline works end to end.

### 3.2 The recommendation, in order

| Step | What | Why |
|---|---|---|
| 1 | Fill 2.1 to 2.5 above | Nothing runs without them |
| 2 | Give the EMA pullback rule text, or approve deriving it | One blocker, one card, first real run |
| 3 | Run one DEV segment on the EMA pullback | Proves the pipeline: generate, run, import, reconcile, gate |
| 4 | Only then consider B1 | B1 needs an EA written and parity-proven; that is a separate, larger card |

**Do not start with B1.** It is the strategy with the most evidence in this
repo, but it is the worst first MT5 unit, because it has no EA and no parity
reference. The pipeline should be proven on something cheap first.

### 3.3 What "parity" means, and why B1 needs it

For a strategy that exists in both Python and MT5, the two must produce the same
trades: same entry time, same side, same exit time, same exit reason. Any
difference is a bug in one of them, and it must be fixed before a run counts.

B1 has a Python reference (`scripts/backtest_trend.py`) and no EA. So B1's
parity check cannot run until an EA exists. The EMA pullback has an EA and no
Python reference, so its parity check is the reverse problem — and it is the
easier one, because the EA is the authority and the rule text just has to
describe it.

---

## 4. What each blank unblocks

| Blank | Unblocks | Card |
|---|---|---|
| 2.1 data admission path | D0 gate for every unit | T-X2 |
| 2.2 money per R | EdgeLab `r` field | T-X3 |
| 2.3 server UTC offset | EdgeLab `executed_at` field | T-X3 |
| 2.4 market condition | EdgeLab `regime` field, regime gate | T-X4 |
| 2.5 real report | Parser confidence | T-X5 |
| 3.1 EMA rule text | First real DEV run | T-X6 |

T-X2 to T-X6 are not yet on the roadmap. The Planner will add them once you
answer, because a card whose input is unknown cannot be scoped.

---

## 5. What this pack does not ask for

- **No strategy decision.** Nothing here chooses what to trade.
- **No risk figure.** Money per R is a reporting conversion, not a sizing rule.
- **No approval to run.** D25 stands: no agent starts a Tester run. You run it.
- **No live anything.** Demo only, and the MT5 work is research, not execution.

---

## 6. The shortest path, if you want one line

Fill 2.1, 2.2, 2.3 and 2.4, send one real report, and give the EMA pullback rule
text. That is five answers and one file, and it makes the first real MT5 run
possible.

Everything else can wait.

B1-specific requirements: [B1_MT5_REQUIREMENTS.md](./B1_MT5_REQUIREMENTS.md).
