# OD-3 exposure audit (2026-12-03)

Authority: [D31](../01-charter/DECISIONS.md). Scope: inspect existing local
metadata, recorded exposure and admissions. No new market data, Tester run,
candidate experiment or protected-result inspection was performed for this audit.

**Result: NO_PROTECTED_VERIFICATION_POPULATION_ESTABLISHED.** OD-5 remains
deferred until a protected population exists. This is an exposure/readiness
finding, not a strategy verdict or an admission decision.

## Evidence inspected

- [HOLDOUT_EXPOSURE.md](../evidence/HOLDOUT_EXPOSURE.md), including the D23 correction.
- [B1_MT5_REQUIREMENTS.md](./B1_MT5_REQUIREMENTS.md), especially recorded donor admissions.
- [B1_FORWARD_PREREGISTRATION.md](./B1_FORWARD_PREREGISTRATION.md), D14-D16 readiness.
- [MT5 exposure snapshot](../../mt5/backtest/edgelab_exposure.json), a local import,
  not a live audit of all donor repositories.
- [MT5 segments](../../mt5/backtest/run_segments.csv),
  [configuration](../../mt5/backtest/config.json) and
  [gate status](../../mt5/backtest/gate_status.json).
- Existing BTC/ETH/SOL H4 manifests; only known DEVELOPMENT history was replayed
  separately by C-1. No proposed unused population was opened.

## Population inventory

| Population | Recorded status / exposure | Verification readiness |
|---|---|---|
| BTCUSDT H4, 2020-07-12 04:00 to 2026-12-02 16:00 UTC, 14,008 bars | Existing baseline, grid and diagnosis use the history; C-1 also replayed the current file. Hash `85bf3403abad83431e7ca86f45770a582e3ef9efdf49d86720e70a091789ba26` | Exposed DEVELOPMENT; refreshed bytes are not a new holdout |
| ETHUSDT H4, 2021-03-15 00:00 to 2026-12-01 04:00 UTC, 12,524 bars | Existing transfer/research work and C-1 comparisons. Hash `40409ee3ba4667dc7c76af848b36151d377d06ce9e0969a615b5ee9fdd40da9b` | Exposed; no protected slice established |
| SOLUSDT H4, 2021-10-15 00:00 to 2026-12-01 04:00 UTC, 11,240 bars | Existing transfer/research work and C-1 comparisons. Hash `6f5b37e28126fda490a1baab755ce840598ffbf627938c4e05715907b9ac8e47` | Exposed; no protected slice established |
| BTC period 2026-06-16 to 2026-12-01 previously called a holdout | D23 records baseline, grid, deflation and diagnosis exposure | Not unseen; moving window boundaries cannot restore it |
| VT BTCUSD engineering history | Donor admission recorded REJECT; D28/D29 permit engineering only. Same market dates do not become independent merely through another broker | Not admissible edge evidence under the recorded scope |
| VT ETHUSD donor export | Recorded EXCLUDED, header-only | No qualifying data population |
| VT FX/gold donor history, 2025-01-02 to 2026-09-01 | Requirements document records admission for counts/DEV only, commission OPEN, dates not selected. Source file was not independently re-exported or requalified here | Not an established unseen population; another instrument also needs a separate claim/contract |
| Imported C3 and SESSION_TRADE_V2 OOS, 2017-09-01 to 2017-12-01 | Local exposure snapshot lists both as CONSUMED | Do not recycle for related model selection; consult source lineage for any other proposed claim |
| Future D16 B1 observations | Readiness and final freeze must precede eligible signals under the existing registration | A future route for frozen B1, not a population automatically inherited by new children |
| Other periods/instruments not examined here | Exposure and admission unknown | UNKNOWN is not UNSEEN; no unused status asserted |

## Registry and authority findings

1. `run_segments.csv` contains a header and no named DEV/VAL/HOLD segments.
2. `config.json` has `data_admission_csv: null` and names
   `mt5/backtest/holdout_windows.jsonl`, which is absent in this checkout.
   No protected MT5 verification window was therefore established by these records.
3. The gate record still says no B1 EA exists, although an EA source file is now
   present. This is stale metadata, not proof of readiness. No gate, manifest or
   frozen input was modified by this audit.
4. The local donor exposure snapshot is not proof that all other branches,
   sessions or repositories have never inspected a proposed population.
5. Tooling permission under D31 does not authorize a real research contract,
   verification run, data collection/admission or strategy change.

## Required evidence before OD-5 can proceed

- Identify the specific strategy/claim, instrument, data identity and date interval.
- Audit prior inspection and selection across the relevant sessions, branches and
  imported research. Absence from one ledger is insufficient.
- Establish admission, provenance, clock, coverage and cost assumptions for that
  population without inspecting its performance for candidate selection.
- Register the protected evidence and access policy, including any final holdout
  required by the evaluation policy. Verify that registration actually exists.
- Preserve the population from development access; before any verification is
  authorized, prove it did not inform development or selection.
- Only then obtain OD-5 approval of the named contract, experiments, budget,
  selection/stop policy and promotion criteria. The current audit does not grant it.

A later audit may establish a suitable historical or future population. This
audit does not claim that all possible history is exhausted; it finds that none
is presently established by the inspected local records. No new dates or symbols
were invented to remove the blocker.
