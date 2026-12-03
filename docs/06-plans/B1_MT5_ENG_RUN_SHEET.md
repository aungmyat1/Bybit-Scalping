# Run sheet: mission M-B1-MT5-ENG-1 (B1 EA on VT BTCUSD, engineering only)

Authority: [D28](../01-charter/DECISIONS.md). EA card: [T-X7](./cards/T-X7_B1_EA_DEEPSEEK.md).
Background: [B1_MT5_REQUIREMENTS.md](./B1_MT5_REQUIREMENTS.md).

**Label on every output: `ENGINEERING_ONLY`.** VT BTCUSD is REJECTED in D0
(gaps). This run tests the EA, parity and the import pipeline. It never feeds a
gate, the trial ledger or B1's status.

## Preconditions (all required before step 1)

- [ ] T-X7 delivered by DeepSeek; Codex PASS on the code review.
- [ ] Owner has the MT5 terminal installed, logged in to the VT **demo**
      account, and gives the go-ahead in the session ("start M-B1-MT5-ENG-1").
- [ ] Computer use enabled for the session. The owner closes or hides
      anything private on screen.

## Allowed actions (computer use)

Only these. Anything else stops the mission and asks the owner.
- Copy `mt5/strategies/B1/B1_Trend_EA.mq5` into the terminal's
  `MQL5\Experts\BybitAIExec\` folder.
- Compile it in MetaEditor; record the compile log and the `.ex5` sha256.
- Configure and start the Strategy Tester as in the table below; wait; save
  the report.
- Copy the report and the EA's `FILE_COMMON` CSVs into
  `mt5/backtest/evidence/eng/M-B1-MT5-ENG-1/`.

Never: attach the EA to a chart, enable Algo Trading on a chart, open the
order window, change account, server, login or terminal options, open the
Market (MQL5 store), or touch other EAs.

## Tester settings

| Setting | Value |
|---|---|
| Expert | `BybitAIExec\B1_Trend_EA` |
| Symbol | `BTCUSD` |
| Timeframe | H4 |
| Dates | Custom: earliest broker BTCUSD history available -> last complete day before the run (record both) |
| Modelling | Every tick based on real ticks |
| Deposit / leverage | Terminal defaults; recorded, not chosen (sizing is the owner's) |
| Execution delay | Zero latency for the parity run (parity checks rules, not fills) |
| Optimisation | Disabled |
| Inputs | lot size: owner value or terminal minimum; nothing else |
| Visual mode | Off |

History: the Tester downloads the broker's own BTCUSD history itself. No
external data is fetched.

## Steps

1. Read the terminal's server time and record the UTC offset (VT C2: UTC+2,
   UTC+3 during US DST). H4 bars open at server 00, 04, ..., which is **not**
   B1's UTC 00, 04 grid; record that. It does not affect parity (both sides use
   the exported bars) but it means these bars are not B1's bars.
2. Copy and compile the EA. Zero errors required; save the log.
3. Set the Tester as above and start. Record start and end time.
4. Save the report as HTML. Record `History Quality` and total deals.
5. Copy `B1_bars_BTCUSD.csv`, `B1_trades_BTCUSD.csv` and the report to the
   evidence folder; write `MANIFEST.sha256` (EA source, `.ex5`, report, CSVs).
6. Run `python scripts/b1_mt5_parity.py` on the two CSVs; save the output.
7. Optional, pipeline check: `mt5bt.py collect` on the report into the
   engineering folder; record whether deals reconcile to the cent.
8. Write `RESULT.md`: settings as run, History Quality, gaps seen, trade
   count, parity result (PASS / FAIL with the first differences), pipeline
   result, and the `ENGINEERING_ONLY` label. Report failures as found.

## After the run

- Codex checks the parity output and manifest (one narrow round).
- If parity PASSES, the EA is ready for any future admitted-data run; that
  needs a new decision (data admission for BTC/ETH, or another symbol).
- If it FAILS, the differences go back to DeepSeek as a T-X7 rework.
