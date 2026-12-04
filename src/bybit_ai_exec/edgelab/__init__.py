"""Parts of the owner's ag-edgelab system, ported for B1 diagnosis.

REPORT-ONLY. Nothing in this package changes a gate, a threshold, the frozen
B1 spec, or the trial ledger. See docs/03-methodology/EDGELAB_PORT.md.

- funnel: six-phase decision funnel with first-reject logging.
- robustness: pre-OOS robustness gate (splits, bootstrap, concentration,
  causality attacks).
- holdout: sealed window registry (UNSEEN until opened once).

FD-1a additions (D34; tooling on synthetic fixtures, no campaign):

- stage1: window scoring (setup density, range over round-trip cost, counts).
- stage2: pair ranking inside a window, plus the unfiltered baseline.
- stage_config: the versioned config whose `sample_floor` and `n_definition`
  are deliberately null while OD-b is open.
- guard: holdout/protected-data refusal and the `funnel_dev` scratch ledger.

See docs/03-methodology/FD1A_FUNNEL_STAGES.md.
"""
