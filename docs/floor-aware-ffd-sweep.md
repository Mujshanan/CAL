# Floor-aware FFD sweep benchmark

This is a synthetic, reproducible workflow benchmark, not a validated building
model or production FFD implementation.

## Workflow

1. Geometry gate: missing geometry witnesses produce ABSTAIN; non-positive
   Jacobian, non-monotone story datums, and interface discontinuity are rejected
   before screening or reference evaluation.
2. Screening: predictions and uncertainty envelopes are separate from exact
   reference values. The shortlist retains robust interval-front candidates,
   near-boundary candidates, regime-ceiling candidates, and candidates without
   usable predictions. There is no hard truncation because a cap can discard a
   true Pareto point.
3. CAL/GHRS: the existing CAL pipeline runs in reference-oracle mode. Its
   allowable bounds are numerical error tolerances, not structural capacities.
   Reference outputs are cached once per candidate. ABSTAIN, GHRS_RESET and
   FAIL_BOUNDS are never promoted to PASS.
4. Structural assessment: exact drift, moment, axial and derivative-sensitive
   utilizations are checked independently.
5. Final Pareto: only exact, structurally feasible candidates with CAL PASS are
   admitted. An exhaustive exact baseline measures front preservation.

## Limitations

The screening envelopes and reference function are synthetic. Their presence
does not authenticate a real model or establish real-world validation coverage.
Replace the reference function with an independently validated FEM/Ritz
solver and supply independently validated screening envelopes before using
this pattern on actual FFD designs. This example is not a building-code check
and does not cover buckling, second-order response, connection design,
nonlinearity, load combinations, or professional design approval.

Run: python -m pytest tests/test_floor_aware_ffd_sweep.py
