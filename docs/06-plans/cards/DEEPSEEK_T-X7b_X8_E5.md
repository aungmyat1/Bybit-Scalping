# DeepSeek batch: T-X7b, T-X8, T-E5 (Maker)

Authority: [D29](../../01-charter/DECISIONS.md). Plan: [B1_MT5_FUNNEL.md](../B1_MT5_FUNNEL.md).
One batch, one Codex Checker round ([TOKEN_POLICY.md](../../05-operations/TOKEN_POLICY.md)).
Paste the block into DeepSeek, opened in `d:\Bybit Scalping`.

```text
ROLE: MAKER on Bybit AI Exec. Read AGENTS.md, docs/05-operations/TOKEN_POLICY.md,
docs/06-plans/B1_MT5_FUNNEL.md, docs/06-plans/B1_MT5_REQUIREMENTS.md 2.3,
docs/03-methodology/EDGELAB_PORT.md (sections 1 and 6) and
specs/b1-btcusdt-h4-v1.json "rules" (read only; never edit specs/).
Demo only. Do not open, launch or compile MT5. No network, no .env, no orders,
no commit. Do not edit specs/, gate thresholds, or existing rows of
docs/evidence/trials.jsonl. Every MT5 result is ENGINEERING_ONLY (D28, D29).

CARD T-X7b - B1 EA rework (files: mt5/strategies/B1/B1_Trend_EA.mq5,
scripts/b1_mt5_parity.py, tests/test_b1_mt5_parity.py, B1_MT5_REQUIREMENTS.md 2.3)
1. Failing test: tests/test_b1_mt5_parity.py::test_a_trail_on_the_final_bar_is_not_labelled_end
   fails at line 430 ("the fixture must not also touch the stop": close 99.39,
   stop 99.25). Decide whether the fixture or the code is wrong; fix the
   fixture only if the rule is right, and say which in the report.
2. Make InpEntry (default 55), InpExit (20), InpEma (200) Tester inputs. No other
   new inputs. InpLots stays owner-set, never optimised. Update the header
   comment (it currently says "constants, not inputs") to cite D29.
3. Data checks: CopyRates return count == requested, else skip the bar and log;
   check SERIES_SYNCHRONIZED before reading; closed bars only (never bar 0).
4. On deinit also write B1_funnel_<symbol>.csv to FILE_COMMON: bar time,
   last phase reached, first-reject rule id using the ids in EDGELAB_PORT 1
   (FLAT_V1, HISTORY_READY_V1, DONCHIAN55_BREAKOUT_V1, EMA200_ALIGNED_V1,
   STOP_POSITIVE_V1, FILL_AT_SIGNAL_CLOSE_V1) or PASS.
5. b1_mt5_parity.py: accept --entry/--exit/--ema (default 55/20/200) and, when
   the funnel CSV is given, compare per-phase counts and per-bar reject ids with
   src/bybit_ai_exec/edgelab/funnel.py on the same exported bars. Non-zero exit
   on any difference.
6. Tests: non-default cell parity; funnel match; funnel mismatch (one wrong
   reject id) fails; short CopyRates path covered where testable in Python.

CARD T-X8 - Monte Carlo on Tester deals (new: scripts/mt5_monte_carlo.py,
tests/test_mt5_monte_carlo.py)
1. Input: MT5 Tester report export (XML or HTML deals table) or
   B1_trades_<symbol>.csv; trade results in R using the trade's own stop
   distance. Never use account currency or lot size as the unit.
2. N shuffles of trade order (default 2000, fixed seed 7), optional slippage
   noise in R (default 0; value is a CLI argument, no hidden default).
3. Output: p50/p95/p99 max drawdown in R, longest losing streak, the seed and
   N, and the input file sha256. If --tolerance-r is given, also call
   gates.v6_drawdown and print its verdict; without it print "V6 not evaluated
   (no owner tolerance)". Label ENGINEERING_ONLY when the input is from VT.
4. Tests: fixed seed reproducible; known sequence gives known drawdown;
   all-winning input gives 0; empty input is refused.

CARD T-E5 - Funnel metrics gap (files: src/bybit_ai_exec/edgelab/funnel.py,
scripts/b1_edgelab_report.py, a new versioned config
src/bybit_ai_exec/edgelab/funnel_config_v1.json, tests for both)
1. Per rule: selection_effect (PASS minus FAIL) in expectancy R first, win rate
   second; delta_expectancy_vs_parent_r.
2. Per phase and rule: profit_factor, max_drawdown_r, avg_win_r, avg_loss_r.
3. OUTCOME: stop-before-trail %, avg win/loss R per exit type.
4. Diagnostic labels IMPROVING / NEUTRAL / WEAK_FUNNEL_CANDIDATE /
   INSUFFICIENT_SAMPLE from funnel_config_v1.json (sample floor 200 per
   EDGELAB_PORT 2; propose the other thresholds in the config with a
   "PROPOSED - owner to approve before reading" note; do not read the B1
   report before writing them).
5. Report-only: no gate, ledger or B1 status change. Counterfactual FAIL side
   stays labelled hypothetical.
6. Regenerate the B1 EdgeLab report; existing totals must not change.

ACCEPT (all cards): python -m pytest tests -q once at the end (report the
totals as-is, including failures); python scripts/check_docs.py; git status
shows only the files listed above.
FINAL REPORT (max 15 lines): per card - files, what changed, test totals,
anything you could not do. For T-X7b say whether the fixture or the rule was
wrong. State "EA not compiled (no MT5 here)". End with "Maker work for the
Checker, not a PASS."
```

Then: one Codex Checker round on all three cards. After a PASS on T-X7b, Claude
runs F0 under the run sheet with the owner's go-ahead.
