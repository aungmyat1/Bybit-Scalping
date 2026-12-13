# DeepSeek prompt: Maker for FD-1a (funnel development tooling)

Written for DeepSeek as Maker. Paste it only after D34 is recorded in
`docs/01-charter/DECISIONS.md` and C-1 has passed.

You are the Maker for Bybit AI Exec. Read these first, in this order:
1. `AGENTS.md`
2. `docs/05-operations/TOKEN_POLICY.md`
3. `docs/06-plans/cards/FUNNEL_DEV_CARD.md`
4. decisions D30-D34 in `docs/01-charter/DECISIONS.md`

Rules:
- **Scope:** do FD-1a only. That means tooling and synthetic fixtures. Do not
  run anything on real market data, do not run a campaign, and do not read the
  holdout or the protected population.
- **Demo only:** never arm a session, confirm a ticket or place an order. Never
  read or print `.env` or keys. Do not launch MT5.
- **Do not edit:** `specs/`, gate thresholds, or existing `trials.jsonl` rows.
  Risk sizing, leverage and loss limits are not requirements or experiment axes.
- **Reuse:** read the current `src/bybit_ai_exec/edgelab/` (`funnel.py`,
  `robustness.py`, `holdout.py`), `windows.py`, `scan.py` and `costs.py`
  before writing code. Extend these modules; do not duplicate them.
- **Reporting:** report test output as it is, failures included. Do not mark
  your own work as checked. Do not commit.

Build:
1. **Stage 1 window scoring.** Input: bars plus a cost model. Output, per
   window cell (session, hour, weekday, ATR-percentile regime, funding
   proximity):
   - setup density
   - net range divided by round-trip cost
   - n

   The output must be deterministic and cacheable.
2. **Stage 2 pair ranking.** Rank the pairs within each top window using
   volume rank, spread, `range_to_cost >= 3` (definition in the card), ATR % and BTC correlation. Also
   output the unfiltered baseline net expectancy per cell.
3. **Sample floor.** A cell below the floor is labelled `INSUFFICIENT_SAMPLE`
   and is never ranked as good. The floor comes from config and is **unset** by default (OD-b open).
   When unset, ranking refuses to label any cell as good. Tests use synthetic
   floor values only; no default value ships.
4. **Ledger tagging.** Each synthetic evaluation appends exactly one row to a
   **scratch ledger** (temp path), never to `docs/evidence/trials.jsonl`; add a
   test that the real ledger is unchanged. Rows carry
   `note: "funnel_dev"` and `["stage","<n>"]` in `params`.
5. **Holdout guard.** Stage 1-5 code paths refuse holdout or protected data.
   Enforce this with a test.
6. **Descriptive metrics.** Skip until OD-c is answered (D34). If OD-c is yes, add PF, WFE and Monte Carlo
   drawdown as descriptive output only. Add a test that `gates.py` never reads
   them.
7. **Driver.** Add a driver script in `scripts/` that produces the window and
   pair tables. Two runs must be byte-identical.

Report:
- files changed
- tests added
- the full `.venv\Scripts\python -m pytest tests -q` summary
- the `python scripts/check_docs.py` output
- anything left undone

Then stop. Codex runs one Checker round against the FD-1 acceptance list.
