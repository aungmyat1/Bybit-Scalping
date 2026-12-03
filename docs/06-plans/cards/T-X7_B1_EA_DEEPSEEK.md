# T-X7: B1 MQL5 EA and parity test (DeepSeek, Maker)

Decision: [D28](../../01-charter/DECISIONS.md). Requirements and rule-mapping
sheet: [B1_MT5_REQUIREMENTS.md](../B1_MT5_REQUIREMENTS.md) section 2.3. Run
sheet that uses the result: [B1_MT5_ENG_RUN_SHEET.md](../B1_MT5_ENG_RUN_SHEET.md).

Paste the block into DeepSeek, opened in `d:\Bybit Scalping`.

```text
ROLE: MAKER on Bybit AI Exec. Read AGENTS.md, docs/05-operations/TOKEN_POLICY.md,
docs/06-plans/B1_MT5_REQUIREMENTS.md (sections 1a and 2.3) and
specs/b1-btcusdt-h4-v1.json "rules" (read only; never edit specs/).
Do not open, launch or compile anything in MT5. Results are ENGINEERING_ONLY (D28).

BUILD
1. mt5/strategies/B1/B1_Trend_EA.mq5 - B1-C rules exactly as the spec "rules":
   closed bars only (act once per new bar, never bar 0); long if close > prior-55
   high (signal bar excluded) AND close > EMA(200); short mirror; EMA seeded with
   the first bar of the available history, alpha 2/201; no signal before bar index
   210; entry at signal-bar close (in the Tester: market order on the first tick
   of the next bar, and log the signal close as the reference price); stop =
   opposite 55 channel, fixed; exit: stop touched first, else close beyond prior-20
   low/high, exit at that close; same bar both -> stop; one position; next signal
   from the bar after exit. Inputs: lot size only (owner sets; never optimised);
   55/20/200 are constants, not inputs. Must refuse to run outside the Tester
   (MQL_TESTER false -> INIT_FAILED).
   On deinit in the Tester, write to FILE_COMMON:
   - B1_bars_<symbol>.csv: every closed bar used (server time, O,H,L,C), same
     columns as data/BTCUSDT_240m_bars.csv;
   - B1_trades_<symbol>.csv: signal time, side, reference entry, stop, exit time,
     exit price, exit reason (STOP/TRAIL/END).
2. scripts/b1_mt5_parity.py: read those two CSVs, run scripts/backtest_trend.py's
   backtest on the exported bars (same rules, EMA seeded from the first exported
   bar), compare trade for trade on (signal time, side, exit time, exit reason) and
   prices within one point. Print a table and exit non-zero on any difference.
3. tests/test_b1_mt5_parity.py: synthetic bars + a hand-built EA trades CSV:
   match -> pass; shifted exit, wrong side, missing trade -> each fails.
4. Fill the rule-mapping sheet in B1_MT5_REQUIREMENTS.md 2.3 with the MQL5
   function implementing each row.

ACCEPT: EA source compiles in principle (no MT5 here: say so, do not claim it);
parity tests pass; full suite once; check_docs. No commit.
FINAL REPORT (max 12 lines): files, test totals incl. failures, any spec rule
you could not express in MQL5. "Maker work for the Checker, not a PASS."
```

Then: Codex checks the code against the spec rows; after Claude's first compile
and Tester run (run sheet steps 1-6), Codex checks the parity output.
