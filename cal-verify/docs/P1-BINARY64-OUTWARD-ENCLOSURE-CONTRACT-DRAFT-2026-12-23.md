# P1 binary64 outward-enclosure contract — draft

**Date:** 2026-12-23  
**Tracking:** [CAL issue #55](https://github.com/Mujshanan/CAL/issues/55)  
**Status:** PROPOSED FOR NUMERICAL REVIEW — not an approved proof, not an implementation, and not authorization to restore PASS.

## 1. Safety boundary

The `gershgorin-spd-v1` verifier remains fail-closed. Until this contract is implemented, tested against an independent exact/high-precision oracle, and independently reviewed, the verifier must not issue `PASS`.

The current branch checks exact represented symmetry and ultimately returns `ABSTAIN / GERSHGORIN_OUTWARD_ENCLOSURE_UNAVAILABLE`. Ordinary floating-point calculations still occur before that final abstention. They are diagnostic only and must not be described as certified bounds. Any numerical `FAIL` based on those calculations is also not a certified numerical conclusion; until interval decision rules exist, uncertain numerical comparisons should abstain.

## 2. Mathematical object and assumptions

The certificate concerns the exact real symmetric matrix whose entries are the finite binary64 values parsed from the canonical CSR payload. It does not concern an implicitly symmetrized matrix.

Required structural conditions:

- CSR structure is valid, indices are canonical and strictly increasing within each row, and all stored values are finite.
- Every represented entry equals its mirrored entry as a binary64 numerical value; a missing sparse entry denotes exact zero.
- Signed zeros compare equal for symmetry. The matrix digest continues to bind the original serialized binary64 bit patterns; do not silently normalize signed zero in the digest.
- Matrix digest, Gershgorin bounds, residual operator, and certificate all refer to this same CSR operator.
- Duplicate entries, noncanonical structure, NaN, and infinities are rejected or abstained before numerical certification.

## 3. Arithmetic model to be confirmed

Proposed implementation model:

1. Every primitive binary64 addition, subtraction, and division is evaluated as an IEEE-754 binary64 operation in round-to-nearest, ties-to-even.
2. No reassociation, contraction into FMA, fast-math transformation, flush-to-zero, or denormals-are-zero behavior is permitted in a certified arithmetic path.
3. For a finite rounded result (r), define:
   - `down(r) = nextafter(r, -infinity)`
   - `up(r) = nextafter(r, +infinity)`
4. A lower enclosure for a primitive operation is `down(r)`; an upper enclosure is `up(r)`. This deliberately expands by one representable step even when the primitive result is exact.
5. If the primitive result or either required enclosure endpoint is nonfinite, or if the runtime cannot establish the arithmetic assumptions, return `ABSTAIN`.

This one-neighbour expansion is valid only if the primitive operation is correctly rounded under the stated model and gradual underflow is preserved. Those platform/compiler/runtime assumptions require explicit review and executable conformance tests. This draft does not claim they have already been proved for the Python and Rust deployment environments.

## 4. Required directed operations

Implement semantically identical helpers in Python and Rust:

- `add_up(a,b)`: evaluate (r=a+b), return `up(r)`.
- `sub_down(a,b)`: evaluate (r=a-b), return `down(r)`.
- `div_up(a,b)`: require (a\ge 0), (b>0); evaluate (r=a/b), return `up(r)`.
- Absolute value of a finite binary64 value is exact.

For the Gershgorin row (i):

1. Initialize (s_i=+0).
2. For each off-diagonal entry, update (s_i=\operatorname{add\_up}(s_i, |a_{ij}|)).
3. Compute (\ell_i=\operatorname{sub\_down}(a_{ii},s_i)).
4. Compute (u_i=\operatorname{add\_up}(a_{ii},s_i)).
5. Set (L=\min_i\ell_i) and (U=\max_i u_i). Min/max over already-enclosed endpoints require no additional rounding.
6. Only if (L>0), compute (K=\operatorname{div\_up}(U,L)). Require finite (L,U,K).

For an exactly symmetric real matrix, these bounds imply:
[
L\le\lambda_{\min}(A),\qquad
\lambda_{\max}(A)\le U.
]
If (L>0), then (A) is positive definite and its spectral condition number satisfies:
[
\kappa_2(A)\le U/L\le K.
]

The proof obligation is conditional on the arithmetic model in Section 3 and exact symmetry in Section 2.

## 5. Certificate comparison rules

Given the verifier-computed enclosures (L,U,K), require finite certificate claims and check:

- claimed minimum-eigenvalue lower bound (c_L>0) and (c_L\le L);
- claimed maximum-eigenvalue upper bound (c_U\ge U);
- claimed condition upper bound (c_K\ge\operatorname{div\_up}(c_U,c_L)).

If any comparison is malformed, nonfinite, unsupported, or cannot be evaluated under the arithmetic model, abstain. The certificate's condition comparison must not use ordinary round-to-nearest division.

## 6. Other numerical verdict paths

The verifier also computes residuals, infinity norms, backward error, refinement comparisons, and log/residual agreement. These are not covered merely by making Gershgorin arithmetic outward-rounded.

Before any numerical `PASS` is restored, specify interval bounds for every numerical predicate that can affect a verdict. In particular:

- A backward-error upper bound requires an upper enclosure of the residual numerator and a positive lower enclosure of the denominator.
- A numerical `FAIL` requires a conservative lower bound that proves the policy threshold is exceeded; an overlapping interval must yield `ABSTAIN`.
- Refinement monotonicity and final-residual matching require explicit interval/tolerance semantics. A comparison whose interval overlaps the decision boundary must abstain.
- Until those rules are implemented, numerical residual/refinement checks may be diagnostic only and must not be represented as certified.

## 7. Cross-language and oracle acceptance tests

Build a language-neutral fixture corpus consumed by Python and Rust. For each fixture, compare verdict, reason, and every emitted numerical evidence field.

Required adversarial classes:

- Exact symmetric positive-definite and indefinite matrices.
- The frozen approximate-symmetry false-PASS counterexample.
- Mirrored mismatches below, equal to, and above the former tolerance.
- Missing mirrored sparse zeros, explicit zeros, signed zeros, and scale variation.
- Row sums with many terms, near cancellation in diagonal subtraction, and values around adjacent binary64 boundaries.
- Smallest subnormal, subnormal accumulation, underflow to zero, overflow, and nonfinite intermediate results.
- Positive lower bound near zero and condition-ratio division near overflow.
- Permuted but valid canonical rows and malformed/noncanonical CSR inputs.

The independent oracle must compute exact rational results from the binary64 bit patterns (or use a separately reviewed arbitrary-precision interval implementation with rigorously directed rounding). It must verify that every emitted lower endpoint is no greater than the exact value and every emitted upper endpoint is no less than the exact value.

Include boundary-directed property tests: for each primitive operation, generate finite operands across exponent/significand classes, compare the returned enclosure with the exact rational operation, and assert containment. The oracle implementation must not reuse the production helper logic.

## 8. Implementation and release gates

1. Obtain independent numerical review of Sections 2–7 and correct this draft before implementation.
2. Pin the Rust toolchain and commit `Cargo.lock`; verify the actual manifest path before editing.
3. Implement the same primitive semantics in Python and Rust; avoid duplicated or unused calculations.
4. Add Rust unit tests as well as shared executable fixtures.
5. Run clean-checkout CI, including oracle containment and Python/Rust parity.
6. Review every numeric predicate that can produce `FAIL` or `PASS`; remove any unsupported numerical decision path.
7. Keep `gershgorin-spd-v1` unable to issue `PASS` until all gates are met and a separate authorization/review accepts the implementation.

## 9. Explicit non-claims

This draft does not establish that `nextafter` expansion is valid on every target runtime, does not prove residual/backward-error correctness, does not certify solver accuracy or model discrepancy, and does not authorize a merge, release, schema change, or restoration of `PASS`.


## 10. Build-environment baseline recorded — 2026-12-23

The initial Rust build baseline is now pinned on the integration branch: Rust 1.100.1 (commit `20ddd0171`), host `x86_64-unknown-linux-gnu`, runner label `ubuntu-24.04`, immutable GitHub Action commit references, and committed `cal-verify/rust/Cargo.lock`. CI runs Cargo tests and release builds with `--locked`. The pinning change passed CAL-VERIFY-001 run `51411853952` and general CI run `51411854180` on commit `57b44453ac4d5c316d55b9d3a33620656ee77f16`.

This closes the toolchain/lockfile setup item in Section 8 only. It does not establish directed-rounding semantics, target-feature invariance, or numerical enclosure soundness. The next gate remains production primitive conformance against the independent exact-rational oracle, followed by complete residual/refinement enclosure coverage and independent review.


## 11. Candidate primitive test evidence — 2026-12-23

The shared 20-case fixture `cal-verify/vectors/binary64-primitive-vectors.json` now exercises candidate upward addition, downward subtraction, and upward division. Python validates one-sided enclosure against exact rational arithmetic for the fixture and 2,500 deterministic random operand pairs. Rust test-only candidate helpers consume the same fixture and must produce the same endpoint bit patterns. The Rust helper module is compiled only in tests; it is not wired into `verify`.

CI on commit `248f87ae673b2ebcba64312f887434276a1b1798` passed: CAL-VERIFY-001 run `51412621101` and general CI run `51412621038`. This is a primitive conformance prototype only. Production outward-enclosure implementation, full residual/backward-error/refinement interval semantics, and independent numerical review remain required before numerical PASS can be considered.


## 12. Primitive implementation status — 2026-12-23

The candidate helpers now reside in source modules `cal-verify/python/binary64_outward.py` and `cal-verify/rust/src/binary64_outward.rs`. The Python exact-rational tests and Rust fixture tests call these modules directly. The shared fixture contains 27 cases and Python additionally checks 2,500 deterministic random finite operand pairs.

Validation on commit `6240eaa2a7397cc96df40a0af1a33cc34f3b95aa`: CAL-VERIFY-001 run `51413196061` and general CI run `51413196615` passed.

These helpers are **not yet called by `verify`**. They are primitive building blocks only; the Gershgorin row path, global spectral/condition calculations, and all residual/backward-error/refinement verdict predicates still require conservative enclosures. This change does not authorize numerical PASS.


## 13. Gershgorin row helper prototype — 2026-12-23

The candidate primitive modules now include `gershgorin_row(diagonal, off_diagonal)` in both Python and Rust. It accumulates the off-diagonal absolute row sum using `add_up`, then computes the lower endpoint with `sub_down` and the upper endpoint with `add_up`. Non-finite operands, overflow, or non-finite outward endpoints return an unsupported result (`None`), which must map to ABSTAIN if later used by a verifier path.

Validation is layered:

- Python's exact-rational row oracle now calls the production Python helper directly and checks exact containment for curated cases, 1,500 deterministic randomized rows, and a 4,096-term accumulation case.
- A new shared fixture, `cal-verify/vectors/gershgorin-row-vectors.json`, covers empty rows, repeated terms, negative diagonals, subnormals, signed zero, near-one rounding, and overflow abstention.
- Rust calls its production helper against the same fixture and checks exact endpoint bit patterns.
- Rust helper tests, Python exact-rational tests, release build, and the existing frozen verifier vectors all passed on commit `c3e0bbaeaa81ea7c152239467cb31747f91e1eb2`: CAL-VERIFY-001 run `51417188770`; general CI run `51417188764` (Python 3.11, Python 3.12, Tessera sidecar compatibility).

**Boundary:** the row helper remains a candidate building block and is not wired into `verify`. The verifier still abstains on the Gershgorin numerical certificate path. This validates the row-enclosure component on the pinned CI target; it does not yet validate global spectral/condition aggregation, residual/backward-error/refinement enclosures, or authorize numerical PASS.

## 14. Global spectral and condition helper prototype — 2026-12-23

The candidate Python and Rust modules now include global Gershgorin aggregation and an upward-enclosed condition-ratio helper:

- `gershgorin_global(rows)` aggregates the minimum row lower endpoint and maximum row upper endpoint. Empty input or any unsupported row returns no result.
- `condition_number_upper(L,U)` requires finite inputs, (L>0), and (U\ge0), then applies the candidate upward division helper. Invalid inputs or non-finite output return no result.
- The shared fixture `cal-verify/vectors/gershgorin-global-vectors.json` covers a positive two-row case, a diagonal positive case, a nonpositive lower bound, row overflow, and an empty matrix.
- Python checks fixture endpoint bits and exact-rational containment, including 1,200 deterministic randomized matrix/condition cases. Rust checks the same shared fixture and endpoint bit patterns.

Validation on commit `1ccea560bc90d71ea88133b3141dd50069cca1b5` passed: CAL-VERIFY-001 run `51418538227` (Python/Rust parity) and general CI run `51418538243` (Tessera sidecar compatibility, Python 3.11, Python 3.12).

**Boundary:** these global helpers remain candidate building blocks and are not wired into `verify`. The verifier continues to abstain on the Gershgorin numerical certificate path. The result does not validate residual, backward-error, refinement, or certificate-comparison enclosures; it does not establish platform-independent arithmetic assumptions, constitute independent numerical review, or authorize numerical PASS.

## 15. Production numerical-path audit — 2026-12-23

A source-level audit of `cal-verify/python/cal_verify.py` and `cal-verify/rust/src/main.rs` confirms that the candidate outward-enclosure helpers are not yet used by the production verifier. The production path still performs ordinary binary64 operations for:

- Gershgorin off-diagonal row sums, lower/upper endpoints, and the matrix infinity norm;
- the certificate condition comparison (`cert_upper / cert_lower`);
- sparse matrix-vector products and residual infinity norm;
- the backward-error denominator and quotient;
- refinement monotonicity (`previous * (1 + slack) + 1e-30`) and final residual/log matching.

For the inspected path, uncertain numerical checks return ABSTAIN, and a successful traversal still terminates in `ABSTAIN / GERSHGORIN_OUTWARD_ENCLOSURE_UNAVAILABLE`. The source contains no numerical PASS return in this verifier path. Structural integrity mismatches remain the only intended FAIL outcomes. This is containment, not a proof that the intermediate numerical predicates are sound.

Python and Rust currently express the same main numerical predicates, but the production code uses independent ordinary floating-point accumulation and comparison operations rather than the shared candidate enclosure module. Existing frozen-vector parity is verdict/reason parity; it is not an exact-rational audit of every intermediate residual, norm, denominator, or refinement quantity. In particular, certificate division and residual/refinement calculations remain outside the candidate oracle coverage.

**Required next work before integration:** specify interval/enclosure semantics for each listed operation and decision boundary; implement shared semantic fixtures for residual, backward-error, and refinement predicates; verify one-sided exact-rational containment independently; test boundary-overlap => ABSTAIN; and only then consider wiring the candidate helpers into production. No numerical PASS restoration is authorized by this audit.

## 16. Proposed residual and backward-error enclosure semantics — design with partial primitive implementation

This section specifies the next candidate proof obligation. The scalar primitives `mul_down`, `mul_up`, `add_down`, and `div_down` now exist in the Python and Rust candidate modules and are exercised by shared bit-pattern fixtures. The interval composition described below is not implemented and does not alter verifier outcomes.

### 16.1 Primitive implementation boundary

The candidate arithmetic modules implement `mul_down`, `mul_up`, `add_down`, and `div_down`, with the same finite-result, correctly-rounded binary64, gradual-underflow, and one-neighbour expansion assumptions as Section 3. For a primitive rounded result (r), the lower/upper enclosures are `nextDown(r)` and `nextUp(r)`. Overflow, NaN, infinity, or unavailable runtime guarantees yield an unsupported result and therefore ABSTAIN. Absolute value of a finite input binary64 value is exact. These primitives have passed their shared fixture and exact-rational primitive tests; this is not evidence that the composed residual formulas below are correct or implemented.

### 16.2 Sparse residual enclosure

Treat every parsed binary64 matrix, solution, and right-hand-side value as an exact real input. For each CSR product (a_{ij}x_j), compute a product interval ([p^-_{ij},p^+_{ij}]) using `mul_down`/`mul_up`. Accumulate each row dot-product interval with `add_down` on lower endpoints and `add_up` on upper endpoints. Subtract (b_i) using outward addition with (-b_i), obtaining a residual interval ([r_i^-,r_i^+]) guaranteed to contain the exact residual (r_i=(Ax-b)_i), conditional on the arithmetic assumptions.

For each row define:
- residual absolute upper bound (R_i^+=\max(|r_i^-|,|r_i^+|));
- residual absolute lower bound (R_i^-=0) if the interval contains zero, otherwise the distance of the interval from zero.

Then (R^- = \max_i R_i^-) and (R^+ = \max_i R_i^+) enclose the exact infinity norm of the residual. The maximum selection itself requires no rounding.

### 16.3 Backward-error denominator

Compute an interval ([K^-,K^+]) for (\|A\|_\infty) by outward accumulation of absolute row entries and max selection. The input norms (X=\|x\|_\infty) and (B=\|b\|_\infty) are exact maxima of finite binary64 magnitudes. Enclose (D=\|A\|_\infty X+B) as:
- (D^- = \operatorname{add\_down}(\operatorname{mul\_down}(K^-,X),B));
- (D^+ = \operatorname{add\_up}(\operatorname{mul\_up}(K^+,X),B)).

If (D^->0), enclose backward error (\eta=\|Ax-b\|_\infty/D) by (\eta^- = \operatorname{div\_down}(R^-,D^+)) and (\eta^+ = \operatorname{div\_up}(R^+,D^-)). Handle the exact zero-denominator case explicitly; do not infer a finite ratio from an interval containing zero. If denominator positivity cannot be established, abstain.

For a policy threshold (t), a certified in-policy result requires (\eta^+\le t). A proven violation requires (\eta^->t). If the interval overlaps the threshold, return ABSTAIN. The outcome mapping for a proven violation must remain ABSTAIN until the CAL outcome contract explicitly authorizes a numerical FAIL; it must never be converted into PASS by a point estimate.

### 16.4 Required tests before implementation acceptance

- Exact-rational oracle checks for every product, row-dot-product endpoint, residual absolute bound, matrix norm, denominator endpoint, and backward-error endpoint.
- Positive and negative products; cancellation; signed zero; subnormal products; underflow; overflow; long sparse rows; empty rows; zero vectors; zero denominator; and values adjacent to the policy threshold.
- Cases where the interval is wholly below, wholly above, and overlaps the threshold; overlap must always abstain.
- Python and Rust consume identical language-neutral fixtures and match verdict/reason plus all endpoint bit patterns.
- Independent review must validate the interval formulas, zero-denominator semantics, and all arithmetic assumptions before production integration.

**Boundary:** this is a proposed design for the next implementation stage. It is not proof evidence, not production code, and not authorization to restore numerical PASS.


### 16.5 Norm lower-bound correction and zero-denominator rule

The lower enclosure of a nonnegative infinity norm must be clamped at zero. If row-wise lower enclosures are accumulated from zero using `add_down`, outward expansion can produce a small negative value even though the exact row sum is nonnegative. Therefore define:

- `K_minus = max(0, max_i k_i_minus)`, where each `k_i_minus` is the downward-enclosed absolute row sum;
- `K_plus = max_i k_i_plus`, where each `k_i_plus` is the upward-enclosed absolute row sum.

This clamp is sound because the exact matrix infinity norm is nonnegative and each row lower endpoint is already a lower bound. It avoids treating a harmless negative subnormal enclosure as evidence that the norm itself is negative.

The denominator `D = ||A||_inf * ||x||_inf + ||b||_inf` is certifiably positive only when its computed lower endpoint `D_minus > 0`. If the exact denominator is zero, or if the enclosure overlaps zero, the backward-error quotient is undefined or not bounded by the proposed formula; the verifier must ABSTAIN. Do not special-case a zero numerator into a finite backward error when the denominator is zero.

For residual intervals, the row-wise absolute lower bound is zero whenever the interval contains zero; otherwise it is the exact distance of the nearer interval endpoint from zero. Because the endpoints are binary64 values and absolute value is exact, no additional rounding is required for this lower bound. The global residual-norm lower and upper bounds are the maxima of the row-wise lower and upper bounds respectively.

**Required tests:** include a zero matrix/zero vector/zero RHS case (must abstain), a zero matrix with nonzero RHS, a zero residual with strictly positive denominator, and tiny nonnegative row sums whose raw downward enclosure is negative (the clamped norm lower bound must be zero).
