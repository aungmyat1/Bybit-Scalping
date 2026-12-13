# Check: EdgeLab port (B1 diagnosis)

**Verdict: FAIL (E1 robustness fidelity; E6 docs check reports 2 orphans). E2, E3 (answered), E4 and E5 PASS.** The numbers are right and nothing frozen changed. But the robustness `PASS` only happens because the port drops two EdgeLab blocking rules, and `EDGELAB_PORT.md` does not say so.

Checker: temporary stand-in (D10/D12). I did not write the work. Read-only on everything except this file. Scratch work was done under the session scratchpad (`chk_el/chk.py`). Source compared against: the `ag-edgelab` copy in the session scratchpad.

Subject (untracked): `src/bybit_ai_exec/edgelab/{__init__,funnel,robustness,holdout}.py`, `scripts/b1_edgelab_report.py`, `docs/evidence/B1_EDGELAB_DIAGNOSIS.md`, `tests/test_edgelab_port.py`, `docs/03-methodology/EDGELAB_PORT.md`.

## E1 Fidelity: FAIL

- **Funnel vs. backtest: PASS.** On the real file `data/BTCUSDT_240m_bars.csv` (13,999 H4 bars), `funnel.run_funnel` gives 149 trades and `backtest_trend.backtest` gives 149. All shared keys match exactly, trade by trade: `side`, `r`, `entry_utc`, `stop_frac` and `bars_held`. The mean is +0.2210R. The report's own equality test compares only side, r and entry_utc. I checked all five keys.
- **Robustness vs. EdgeLab `verification/pre_oos`: FAIL (material deviations are not disclosed).**
  - EdgeLab `contract.py` sets `MIN_POOLED_OBSERVATIONS = 200` and `MIN_DISTINCT_SYMBOLS = 2`. In `gate.py` (sample_sufficiency, around lines 195-212), falling short of either gives `INSUFFICIENT_SAMPLE`. A blocking axis that cannot be evaluated (lines ~436-450) gives `INSUFFICIENT_EVIDENCE`, not `PRE_OOS_PASS`.
  - The port instead uses `V1_MIN_TRADES` (100) and turns the missing symbol axis into the soft diagnosis `SYMBOL_AXIS_NOT_EVALUABLE`. Under EdgeLab's own gate, B1 (149 trades, 1 symbol) would be **INSUFFICIENT_EVIDENCE**, not PASS.
  - `EDGELAB_PORT.md` sec. 2 says "Same 100-trade constant", which is true only of V1. Sec. 3 says the symbol axis "cannot run", but not that EdgeLab treats that as blocking. Neither section says the PASS depends on these relaxations.
  - Other differences are undisclosed or only partly disclosed. The bootstrap is `backtest_trend`'s (2,000 draws, seed 7, one-sided 5th percentile), not EdgeLab `statistics/bootstrap.py` (5,000 draws, seed 20251005, 95% CI). Sec. 1 credits `statistics/bootstrap.py`. The tail test is a top-decile share; EdgeLab uses a winsorised sign flip plus a mean/median ratio. EdgeLab's leave-one-out relative-delta cap (0.50) and per-year minimum of 20 observations are not ported. 2020 has n=7, which is below that minimum, and it is the year that holds 41.6% of positive yearly R.
  - EdgeLab's attacks (`attacks.py`, `c3_v1_adversarial.py`) target labels, lineage and hashes. The port's A1-A3 signal-path attacks are new code. Sec. 2 correctly marks them "New", but sec. 1 credits them to `verification/*adversarial*`.
- **Holdout: PASS.** It matches the claim: append-only, hash-chained, open-once, and SEEN can never be opened.
- **"Not ported" list:** honest as far as it goes, but incomplete for the reasons above.
- **Required fix:** state in EDGELAB_PORT.md sec. 2-4 and in the diagnosis that under EdgeLab's frozen contract B1 is `INSUFFICIENT_EVIDENCE` (n < 200, 1 symbol), and that the port's PASS comes from relaxing those floors. Alternatively, port the floors.

## E2 Independent recompute: PASS (no mismatches)

I recomputed every figure from the `backtest()` trades with my own code:

| figure | claimed | recomputed |
|---|---|---|
| Buy | +0.383R n=79 | +0.3826R n=79 |
| Sell | +0.039R n=70 | +0.0386R n=70 |
| 2025 | -0.070R | -0.0698R (n=29) |
| 2020 share of positive yearly R | 41.6% | 41.56% |
| mean without 2020 | +0.130R | +0.1296R |
| top-decile share of net R | 160% | 160.3% |
| mean without best 3 | +0.046R | +0.0464R |
| bootstrap lower | +0.031R | +0.0311R (own loop = backtest_trend = port) |
| EMA-rejected | -0.117R n=39 | -0.1174R n=39 |

The EMA-rejected figure was recomputed from the funnel's candidate list, so it is not a fully independent simulation.

## E3 +0.029R vs -0.006R: the two measure different things

- **+0.029R** is the mean of the last 61 trades of the frozen base cell (55/20/200) on the full history. Entries start 2024-08-23. I recomputed it as +0.0291R.
- **-0.006R** comes from `docs/evidence/walk-forward/WALK_FORWARD_B1_BTCUSDT.md`, folds train6-train9 (test windows 2024-06-26 to 2026-06-16). Their trade counts are 16+16+17+12 = 61, and their totals are -0.16-2.12-0.52+2.42 = -0.38R, so -0.38/61 = -0.006R. **All four folds traded the walk-forward-selected cell 40/20/250, not the base cell.**
- So the two numbers differ in rule (40/20/250 vs 55/20/200) and in window. The 61 count matching is a coincidence.
- **Correct attribution:** `docs/04-strategies/B1_TREND.md:87` and `B1_FORWARD_PREREGISTRATION.md:12` both say "last four test windows".
- **Misattributions:**
  - The frozen spec field `specs/b1-btcusdt-h4-v1.json` `baseline.recent_61_trades_mean_net_r: "-0.006"` labels a walk-forward (other-cell) figure as the base rule's recent 61 trades. This was already flagged as untraceable in `CHECK_TA_CODEX.md`.
  - `B1_FORWARD_PREREGISTRATION.md:65` calls it "the recent flat stretch", which is ambiguous.
  - `scripts/b1_edgelab_report.py` sets `RECENT_N = 61` with the comment "the spec baseline's own recent 61 trades figure". It then reports +0.029R in the diagnosis (line 40) and EDGELAB_PORT.md sec. 4 without saying that the spec's -0.006R measures something else. Readers will see the two as contradictory.
  - The spec is frozen, so this needs a doc note (owner decision), not a spec edit.

## E4 Governance: PASS

- **Frozen files untouched.** `git status` / `git diff HEAD` show no change under `specs/`, `src/bybit_ai_exec/gates.py`, `docs/03-methodology/TRIAL_LEDGER.md`, `data/` or existing `scripts/`.
  - Out-of-subject docs are also modified in the tree: DECISIONS, OBJECTIVE, plans, STATUS, `evidence/README.md`, plus a new `HOLDOUT_EXPOSURE.md`. These are not part of this check.
- **New thresholds are labelled.** `TEMPORAL_MAX_SHARE` 0.50 and `TAIL_TOP_DECILE_MAX_SHARE` 1.00 are labelled "set ... after B1's history had been read", "not preregistered", "inform and do not decide", with owner approval needed. This appears in both the robustness.py docstring and EDGELAB_PORT.md sec. 2. Both are soft in code: neither is in `HARD`.
- **PASS is not presented as edge verification.** EDGELAB_PORT.md sec. 2 and the diagnosis sec. 3 both carry that wording. The relaxation in E1, though, makes the PASS stronger than EdgeLab's own verdict would be.
- **Proposals are labelled correctly.** They are marked PROPOSED, as new spec/spec_id/trial, owner approval and preregistration first, forward-only (sec. 5).
- **Holdout registry, tested myself:**
  - a second `open` of an opened window was refused ("already opened; refusing a second open");
  - an `open` of a window registered SEEN was refused ("is SEEN; it is not a holdout");
  - re-registering a window was refused;
  - a tampered line was detected ("event hash mismatch").

## E5 Lookahead attacks: PASS (with a coverage caveat)

I wrote two scratch strategies that peek one bar ahead and did not touch the repo copy.

- **Leak 1:** keep the signal only if the next close is higher.
  - A1, A2 and A3 all FAIL, but with 1 mismatch each out of 12.
- **Leak 2:** compute the signal on the series shifted one bar.
  - A1 FAILs with 2/12 mismatches; A2 and A3 FAIL with 10/12.
- **Result:** the attacks really perturb the future and catch the leak.
- **Caveat:** they sample only 12 of about 12,600 indices, and B1 signals fire on about 1.3% of bars. A leak that touches only signal bars was caught by 1 of 12 picks, which is close to chance. I recommend sampling at signal bars or all indices before relying on a 0-mismatch result.

## E6 Tests and docs: FAIL (docs)

- `.venv\Scripts\python -m pytest tests -q`: **1260 passed** (104.7 s).
- `scripts/check_docs.py`: 0 broken links, **2 orphans**: `docs/03-methodology/EDGELAB_PORT.md` and `docs/evidence/B1_EDGELAB_DIAGNOSIS.md`. They need links from an index such as `docs/README.md` or `docs/evidence/README.md`.

## Round 2 (after the Maker's rework)

**Verdict: PASS.** The Round 1 failures (E1 robustness fidelity and the 2 check_docs orphans) are fixed. Nothing frozen changed.

1. **Defaults match EdgeLab's blocking rules: PASS.** I compared `robustness.py` with `contract.py` / `preregistration.json` in the EdgeLab source. The default `EDGELAB` mode matches on:
   - at least 200 trades;
   - at least 2 symbols;
   - at least 3 years, each with at least 20 trades (`MIN_COMPARABLE_SAMPLE = 20`);
   - a leave-one-out relative-delta cap of 0.5 for year and symbol (source value 0.5);
   - a top-5%-of-positive-R cap of 0.5 (`max_top_5_pct_positive_r_share` 0.5).

   An axis that cannot be evaluated goes to `blockers`, which gives `INSUFFICIENT_EVIDENCE`. `RELAXED_NON_EDGELAB` is not the default, and the code and printed output label it NON-EDGELAB. Remaining small difference: the port's precedence is causality, then blockers, then hard diagnoses. That is close to, but not literally, EdgeLab's `DIAGNOSIS_PRECEDENCE`, and it does not affect B1.
2. **Regenerated diagnosis: PASS.** It reads `INSUFFICIENT_EVIDENCE`, primary `INSUFFICIENT_SAMPLE` (149 < 200). Secondary diagnoses are `SYMBOL_AXIS_NOT_EVALUABLE` (1 symbol), `YEAR_AXIS_NOT_EVALUABLE` (2020 has n=7), `TAIL_DEPENDENCY`, `ASYMMETRIC_TAIL_DEPENDENCE` and `RARE_LARGE_WINNER`. The relaxed mode result (FAIL, `TAIL_DEPENDENCY`) is printed as "for information only, not EdgeLab's gate".
3. **Attributions in EDGELAB_PORT.md: PASS.**
   - The bootstrap is stated to be this repo's (2,000 draws, seed 7, one-sided).
   - The tail test is stated to "differ in part".
   - A1-A3 are described as "new code inspired by, not copied from" EdgeLab.
4. **Attack sample: PASS, with a qualification.** The sample is every signal bar (558) plus 200 random bars, and A2 uses 24 cutoffs. I ran each of my mutations with seeds 11, 1 and 2.
   - **Round 1 one-bar peek (keep the signal only if the next close is higher):** A1 finds 277/277 mismatches on every seed, and A2 and A3 also fail. It is now caught reliably.
   - **Series shifted one bar:** caught by A1 (558 mismatches) and A3 (437).
   - **New sparse leak (add a Buy on a quiet bar when the next close jumps more than 5%, 8% or 12%; 42, 4 and 1 bars added):** caught by A3 (200 mismatches) on every seed. A2 missed on seed 2 at every threshold. A1 missed at 12% (1 added bar).
   - **On the <1% escape claim:** the bound (1-p)^200 is correct for A1/A3 random coverage of quiet bars. It understates detection, because leaked signals land in the full-history signal set, which the attacks always sample. But **A2 alone is not reliable** for sparse leaks, so the claim holds only with all three attacks together. A "0 mismatches" result from A2 alone should not be cited.
5. **Recent-trades wording: PASS.** The script and diagnosis now say "the base rule's (55/20/200) last 61 trades: +0.029R" and explain that the spec's -0.006R is the walk-forward's last four folds with cell 40/20/250. The frozen spec field itself still carries the misleading label. That is an owner matter.
6. **Governance and suite: PASS.**
   - `git diff HEAD -- specs src scripts data docs/03-methodology/TRIAL_LEDGER.md` is empty, so no spec, gates.py or ledger change.
   - GATES.md gained one link line only.
   - `pytest tests -q`: **1266 passed**.
   - `check_docs.py`: **0 broken links, 0 orphans**.
