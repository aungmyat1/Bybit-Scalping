"""Parts of the owner's ag-edgelab system, ported for B1 diagnosis.

REPORT-ONLY. Nothing in this package changes a gate, a threshold, the frozen
B1 spec, or the trial ledger. See docs/03-methodology/EDGELAB_PORT.md.

- funnel: six-phase decision funnel with first-reject logging.
- robustness: pre-OOS robustness gate (splits, bootstrap, concentration,
  causality attacks).
- holdout: sealed window registry (UNSEEN until opened once).
"""
