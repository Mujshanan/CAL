# P1 implementation review — 2026-12-23

**Branch:** `integration/selective-port-2026-12`  
**Scope:** source and test review only  
**Status:** Review findings; no runtime, schema, or verdict changes

## 1. Confirmed implementation paths

The Python verifier (`cal-verify/python/cal_verify.py`) and Rust verifier (`cal-verify/rust/src/main.rs`) implement the same unsafe sequence:

1. Build row maps from the canonical CSR input.
2. Accept mirrored entries when their absolute difference is no greater than `symmetry_tolerance` (default `1e-12`).
3. Calculate each row's off-diagonal absolute sum using ordinary binary64 arithmetic.
4. Calculate Gershgorin lower and upper bounds with ordinary subtraction and addition.
5. Compare certificate claims against those computed values and permit PASS when all later checks pass.

The stored matrix digest and residual calculation both refer to the original CSR matrix. The code does not explicitly symmetrize the matrix. This operator identity should be preserved by any correction.

## 2. Two distinct soundness obligations

### 2.1 Symmetry

The tolerance comparison is not an exact symmetry test. The frozen counterexample demonstrates that a matrix can pass this check while its symmetric part is indefinite.

For the narrow `gershgorin-spd-v1` contract, the simplest semantics are exact represented symmetry: every stored entry must equal its mirrored entry numerically; an absent sparse entry is zero. Any nonzero mismatch must be rejected irrespective of the former tolerance. Python and Rust must agree on signed-zero treatment and sparse-zero handling.

The old `symmetry_tolerance` field is part of the current input digest. Removing or changing it is therefore a contract/digest compatibility decision, not a silent implementation-only edit.

### 2.2 Floating-point enclosure

Even with exact symmetry, the current Gershgorin arithmetic is not outward-rounded:

- `sum(abs(v))` may round downward, making the lower bound too large.
- `diagonal - off_sum` may round upward, again making the lower bound too large.
- `diagonal + off_sum` may round downward, making the upper bound too small.
- `upper / lower` may round downward, making the condition bound too small.

The verifier currently checks certificate conservativeness relative to these computed binary64 values, not to rigorously enclosed real bounds. Exact symmetry by itself does not close this gap.

A valid P1 correction therefore needs either:
- a reviewed, cross-language outward-enclosure implementation for every bound-producing operation and derived ratio; or
- a fail-closed contract downgrade so this certificate kind cannot produce an SPD PASS until such arithmetic is implemented and validated.

Do not describe ordinary binary64 estimates as rigorous outward-rounded bounds.

## 3. Current test and CI limitations

- Python has nine test functions in `cal-verify/tests/test_vectors.py`. They include frozen-vector checks and selected malformed-input / certificate-claim cases.
- Rust currently has no unit tests: the observed `cargo test` output was `0 passed; 0 failed`.
- The dedicated runner does exercise the compiled Rust executable against every frozen vector and compares verdict/reason, Python/Rust parity, and evidence for non-ABSTAIN results.
- The current run reports 14 vectors. The approximate-symmetry counterexample is included, but its expected PASS is intentionally a diagnostic baseline and must not be interpreted as an acceptable result.
- CI uses the moving `stable` Rust toolchain.
- The workflow resolves dependencies during execution; no committed `Cargo.lock` currently fixes the full dependency graph.

## 4. Additional implementation acceptance tests

Before P1 can close, require at least:

1. Counterexample changes from false PASS to FAIL or ABSTAIN in both implementations.
2. Exact symmetric, strictly diagonally dominant SPD input remains PASS only under a sound enclosure path.
3. Exact symmetric indefinite and non-diagonally-dominant inputs cannot PASS this certificate.
4. Mirrored mismatch below, at, and above the former tolerance is rejected.
5. Scale-varied mismatch tests, including subnormal and very small matrices.
6. Missing mirrored sparse entries, explicit zero entries, +0.0/-0.0, and duplicate/ordering validation.
7. Adversarial row-sum tests for cancellation, accumulation, overflow, underflow, subnormals, and rounding direction.
8. High-precision independent oracle checks for every lower/upper enclosure and condition ratio.
9. Rust unit tests in addition to the shared executable vectors.
10. Clean-checkout CI with exact Rust toolchain pin and committed lockfile.

## 5. Scope and release boundary

This review makes no runtime or schema changes and does not authorize a merge or release. CAL `main` remains untouched. The integration branch remains an isolated review target. Independent numerical review is still required after implementation.
