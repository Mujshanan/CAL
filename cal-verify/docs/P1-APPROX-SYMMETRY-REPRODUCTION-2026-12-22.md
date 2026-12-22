# P1 executable-path counterexample reconstruction

**Date:** 2026-12-22  
**Baseline:** CAL main at audit baseline `13bc959638c9bef7735c9d12da9accca204af5e2`  
**Tracking:** [Issue #55](https://github.com/Mujshanan/CAL/issues/55)  
**Status:** Complete certificate/provenance input reconstructed and statically traced through both implementations; not yet executed by the Python/Rust binaries or CI.

## Finding

The 2x2 approximate-symmetry concern can be completed into a syntactically valid `cal-verify/1` case. The current Python and Rust source both use the same tolerance-only symmetry condition, then compute Gershgorin bounds from the original nonsymmetric matrix. The remaining certificate, residual, refinement and provenance checks do not reject the constructed case.

Use:

```json
{
  "schema_version": "cal-verify/1",
  "matrix": {
    "n": 2,
    "indptr": [0, 2, 4],
    "indices": [0, 1, 0, 1],
    "data": [1.001e-13, 1.0e-13, 1.0e-12, 1.0001e-12]
  },
  "rhs": [0.0, 0.0],
  "solution": [0.0, 0.0],
  "policy": {
    "max_backward_error": 1e-12,
    "symmetry_tolerance": 1e-12,
    "refinement_monotonic_slack": 1e-12
  },
  "conditioning_certificate": {
    "kind": "gershgorin-spd-v1",
    "matrix_sha256": "5c66e58d7dc158de668afa9fc9e4dd6060d3ea5b04c333c02b59981bc0e9b7cb",
    "lambda_min_lower_bound": 9.999999999996928e-17,
    "lambda_max_upper_bound": 2.0001e-12,
    "condition_number_upper_bound": 20001.000000006145
  },
  "refinement_log": [
    {"iteration": 0, "residual_inf": 0.0}
  ],
  "provenance": {
    "solver_id": "p1-counterexample",
    "solver_version": "1.0",
    "run_id": "approx-symmetry-2x2",
    "source_revision": "p1-audit",
    "input_sha256": "45022c9b2c344009005971948dbbed0ede723c694c4aeb78ce1bba2cd536b4fb"
  }
}
```

## Reconstructed checks

- Mirrored-entry difference: approximately `9e-13`, below the `1e-12` symmetry tolerance; the source check therefore accepts the matrix as symmetric.
- Gershgorin lower bound: approximately `9.999999999996928e-17`, strictly positive.
- Gershgorin upper bound: `2.0001e-12`.
- Declared condition bound equals the computed ratio `upper/lower` (approximately `20001.000000006145`).
- Zero RHS and zero submitted solution give zero residual and zero backward error under the current implementation's zero-denominator branch.
- The one-entry refinement log matches the computed residual.
- The matrix and input digests above use the verifier's documented binary encoding (little-endian uint64 and binary64).

The symmetric part has eigenvalues approximately `-1.60533520e-13` and `1.26073352e-12`. Thus its quadratic form is indefinite even though the reconstructed verifier checks are all satisfied.

## Interpretation and validation boundary

This reconstruction establishes a concrete, fully populated input that appears to satisfy every Python and Rust source-level predicate and is expected to return `PASS / ALL_CHECKS_PASSED`. It is **not yet an end-to-end reproduction**: neither executable has been run on this exact JSON, and no new frozen vector or CI result is claimed.

Next validation should run this exact case against both binaries from a clean checkout and preserve the outputs. If either implementation differs, investigate parity before changing the expected outcome. The contract correction should then require exact canonical symmetry or certify a separately defined symmetric operator consistently across the residual and conditioning calculations.

No runtime source, schema, fixture or workflow was modified by this reconstruction.


## Frozen-vector integration — 2026-12-22

The complete case has now been added to the shared current-main vector format on the integration branch:

- ID: `approx-symmetry-indefinite-part-false-pass`
- `vectors.json`: includes the complete reconstructed input.
- `expected.json`: records the **current implementation behavior** `PASS / ALL_CHECKS_PASSED`. This is diagnostic evidence, not an approved expected assurance verdict. When the contract is corrected, change this expectation to the required fail-closed outcome.
- Commits: vector `142c1f1f52061f7f5d25bd20597653c420e48f71`; expected map `aa4d9070cbd24c13bcf04228fae56d383d12d059`.

The generic CAL CI workflow passed on both vector commits: [run 51173188824](https://github.com/Mujshanan/CAL/actions/runs/51173188824) and [run 51173193808](https://github.com/Mujshanan/CAL/actions/runs/51173193808). **These are not verifier-vector execution results:** the generic workflow's pytest configuration is restricted to root `tests/`, while the frozen verifier suite is under `cal-verify/tests/`. The dedicated `CAL-VERIFY-001` workflow has not yet produced a run for this new head, so Python/Rust execution and parity remain unconfirmed.

The verifier workflow's push trigger was extended on the integration branch to include `integration/**` branches, in addition to main, so future verifier changes on this integration branch can run the dedicated gate. This is CI configuration only; no verifier implementation changed. Commit: `b2ec3d55e16b242f7958b84612bf65a2be527f94`.

**Conclusion:** the source-level counterexample is now a frozen, fully populated diagnostic vector, but it is not yet an end-to-end executable reproduction. Keep P1 blocked and do not treat the diagnostic `PASS` expectation as accepted.


## End-to-end reproduction confirmed — 2026-12-22

The dedicated verifier workflow completed successfully on commit `b2ec3d55e16b242f7958b84612bf65a2be527f94`, which includes this frozen vector:

- [CAL-VERIFY-001 run 51173501443](https://github.com/Mujshanan/CAL/actions/runs/51173501443)
- Python verifier tests: passed.
- Rust tests: passed.
- Rust release build: passed.
- Frozen Python/Rust vector runner: passed.
- Exact runner output: `PASS: 14 frozen vectors; Python, Rust and expected outcomes agree`.

The runner's success is a **test-harness success**, not an assurance success. It confirms that both implementations return the diagnostic expected result `PASS / ALL_CHECKS_PASSED` for `approx-symmetry-indefinite-part-false-pass`. The symmetric part of the matrix remains indefinite (minimum eigenvalue approximately `-1.60533520e-13`). The false-PASS is now end-to-end reproduced in both implementations.

**P1 release gate remains BLOCKED.** Required correction: reject approximate symmetry for this certificate or define and certify one exact symmetric operator consistently for the conditioning and residual semantics; update the shared vector to require ABSTAIN/FAIL; add tolerance-boundary and scale tests; rerun both implementations and all vectors; obtain independent numerical review. No verifier implementation has yet been corrected.
