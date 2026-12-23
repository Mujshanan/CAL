# P1 numerical-contract remediation plan

**Date:** 2026-12-22  
**Tracking:** [CAL issue #55](https://github.com/Mujshanan/CAL/issues/55)  
**Status:** Interim fail-closed mitigation implemented on `integration/selective-port-2026-12`; rigorous numerical enclosure remains unimplemented and P1 remains BLOCKED.

## Confirmed defect

The current verifier accepts approximate symmetry within `symmetry_tolerance`, then applies Gershgorin reasoning that requires a symmetric matrix. The frozen case `approx-symmetry-indefinite-part-false-pass` is now an observed false-PASS in both Python and Rust.

Evidence:
- [CAL-VERIFY-001 run 51173501443](https://github.com/Mujshanan/CAL/actions/runs/51173501443)
- Runner output: `PASS: 14 frozen vectors; Python, Rust and expected outcomes agree`.
- Symmetric-part minimum eigenvalue: approximately `-1.60533520e-13`.

A passing parity workflow confirms the defect is shared and reproducible. It does not validate the verdict.

## Interim mitigation (2026-12-23)

Commit `1e9d7a7d00d3af94f2e2ca3440975c2a1a148af8` implements the temporary gate in Python and Rust:

- Require exact equality of each represented matrix entry and its mirrored entry (an omitted entry is interpreted as zero).
- Reject mismatches with `FAIL / MATRIX_NOT_SYMMETRIC`.
- After the existing validation, return `ABSTAIN / GERSHGORIN_OUTWARD_ENCLOSURE_UNAVAILABLE` for the `gershgorin-spd-v1` path. No PASS is issued from the current ordinary floating-point Gershgorin calculations.
- Update the ordinary SPD fixture to ABSTAIN and the reproduced approximate-symmetry counterexample to FAIL.

The updated `CAL-VERIFY-001` run [51378791049](https://github.com/Mujshanan/CAL/actions/runs/51378791049) completed successfully: Python tests, Rust tests, release build, and frozen cross-language vectors all passed. This verifies implementation parity and the interim gate, not the soundness of an outward-rounded numerical certificate.

## Preferred correction: exact symmetric input plus conservative bounds

For certificate kind `gershgorin-spd-v1`:

1. **Require exact represented symmetry.** For every stored (A_{ij}), require the mirrored (A_{ji}) to exist with the same finite binary64 numerical value; treat an absent sparse entry as zero. Do not accept a nonzero mismatch merely because it is below a tolerance. Return `FAIL / MATRIX_NOT_SYMMETRIC` or `ABSTAIN` consistently across Python and Rust.
2. **Keep one operator identity.** The matrix bound, residual (Au-b), matrix digest and certificate must all refer to the same canonical CSR matrix. Do not silently symmetrize one stage while retaining the original matrix in another.
3. **Make floating-point enclosures conservative.** Exact symmetry alone does not make ordinary rounded row sums rigorous. Either use a documented outward-rounded interval implementation for Gershgorin lower/upper bounds and derived condition-number bounds, or explicitly downgrade the certificate so it cannot produce PASS as an SPD proof. Every arithmetic enclosure must round lower bounds downward and upper bounds upward.
4. **Keep unsupported cases fail-closed.** If finite/outward bounds cannot be established, return ABSTAIN. Do not infer SPD from approximate symmetry or from an unverified floating-point estimate.

This preserves the simple semantics of `gershgorin-spd-v1`: a single exactly symmetric matrix with a rigorously positive Gershgorin lower bound.

## Alternative (more complex): certify a separate symmetric operator

If approximate input matrices must be supported, define (S=(A+A^T)/2) as a distinct canonical operator and:
- bind its digest in the certificate;
- compute the conditioning certificate for (S);
- compute residual/backward error against (S), not (A);
- make the solver/operator relationship explicit in the schema and provenance;
- prove or bound any discrepancy between (A) and (S) before using the result.

Do not use the original matrix's Gershgorin bounds as if they were a proof for (S).

## Required tests before P1 can close

### Regression and symmetry
- Existing false-PASS vector must become `ABSTAIN` or `FAIL` in both implementations.
- Exact symmetric positive-definite fixture remains PASS.
- Exact symmetric indefinite fixture cannot PASS.
- Perturb one mirrored entry by values below, equal to and above the old tolerance; all nonzero mismatches must be rejected.
- Exercise multiple matrix scales so a fixed absolute tolerance cannot mask relative asymmetry.
- Test omitted mirrored sparse zeros and signed-zero representations.

### Floating-point enclosure
- Tests for cancellation, subnormal values, overflow, underflow and accumulated row-sum rounding.
- Differential Python/Rust comparison for all verdicts and evidence fields.
- Validate outward-rounded lower/upper bounds against a high-precision independent oracle.

### Release and review
- Re-run all frozen Python/Rust vectors from a clean checkout.
- Pin exact Rust toolchain and commit Cargo.lock before release.
- Independent numerical reviewer signs off the mathematical and floating-point contract.
- Update README/schema to state precisely what the certificate proves and what it does not.

## Acceptance boundary

P1 stays BLOCKED until the corrected verifier cannot PASS the reproduced case, all existing and new vectors pass with Python/Rust parity, the numerical enclosure is justified, exact Rust reproducibility is established, and independent review accepts the contract.

No schema change is made by this mitigation. The production certificate capability is intentionally reduced: `gershgorin-spd-v1` cannot currently produce PASS. P1 remains BLOCKED until the rigorous enclosure and independent review requirements below are met.
