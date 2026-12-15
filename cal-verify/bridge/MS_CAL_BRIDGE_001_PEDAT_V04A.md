# MS-CAL-BRIDGE-001 — PEDAT-V04A Mathematical Certificate Contract

**Status:** proposed contract; not yet implemented, Lean-verified, or production-certified.

## 1. Purpose

Define the first controlled bridge from MovingSpace's PEDAT-V04A sensitivity-error theorem to CAL's deterministic evidence-verification kernel.

The target theorem is:

\[
\|\dot e\|_V \leq \sqrt{\beta^2\delta_{0,V}^2+\bar{\delta}_1^2}.
\]

This inequality is admissible only when all theorem assumptions hold and every supplied quantity on the right is a justified upper bound. A numerical estimate is not automatically a certified upper bound.

## 2. Trust boundaries

| Component | Responsibility | Does not establish |
|---|---|---|
| MovingSpace | Define variational problem and compute witnesses | Correctness of its floating-point implementation |
| Lean/Mathlib | Prove abstract implications from formal premises | That measured inputs satisfy premises or that floating-point arithmetic is sound |
| Python reference | Transparent parsing and reference decisions | Independent mathematical proof |
| Rust CAL kernel | Validate contract, hashes, supported evidence, and fail-closed decisions | General FEM solver correctness or code compliance |
| Independent numerical oracle | Cross-check selected quantities | A proof without a rigorous error bound |

No component may silently promote an estimate or assertion into a theorem premise.

## 3. Mathematical premises

The theorem identifier is PEDAT-V04A-CLOSURE-001.

- A1: pulled-back bilinear forms are bounded and operator-norm differentiable at the reference parameter.
- A2: continuous and discrete solution paths are strongly differentiable in the declared Hilbert space.
- A3: the derivative form satisfies the localized bound with declared constant beta and seminorm.
- A4c: exact Galerkin orthogonality holds on the declared trial subspace near the reference parameter.
- CLOSURE: continuity and density justify extending the relevant identities and bounds to the closure of the trial subspace.

The certificate identifies the Hilbert/energy norm, trial-space identity, reference parameter, direction, and interpretation of each error quantity.

The conclusion is an upper bound:
\[
E_{sens}\leq \sqrt{\beta^2\delta_{0,V}^2+\bar\delta_1^2}.
\]
All inputs must be nonnegative, finite, and independently justified upper bounds. If any input is only an estimate, the certificate class is INDICATIVE, never CERTIFIED.

## 4. Logical payload schema

This is a logical contract, not yet a frozen wire schema.

```json
{
  "contract": "MS-CAL-BRIDGE-001",
  "contract_version": "0.1.0",
  "theorem": {
    "id": "PEDAT-V04A-CLOSURE-001",
    "version": "0.1.0",
    "formal_artifact_digest": "sha256:<64-lowercase-hex>"
  },
  "problem": {
    "problem_digest": "sha256:<64-lowercase-hex>",
    "reference_parameter_digest": "sha256:<64-lowercase-hex>",
    "direction_digest": "sha256:<64-lowercase-hex>",
    "space_and_norm_id": "identifier",
    "trial_space_digest": "sha256:<64-lowercase-hex>"
  },
  "premises": {
    "A1_operator_differentiability": "established|violated|unknown",
    "A2_solution_differentiability": "established|violated|unknown",
    "A3_localized_derivative_bound": "established|violated|unknown",
    "A4c_exact_galerkin_orthogonality": "established|violated|unknown",
    "closure_extension": "established|violated|unknown"
  },
  "bounds": {
    "beta_upper": 0.0,
    "localized_state_error_upper": 0.0,
    "orthogonal_derivative_upper": 0.0,
    "derivative_error_upper": 0.0,
    "numeric_encoding": "IEEE754-binary64"
  },
  "bound_evidence": [
    {
      "quantity": "beta_upper",
      "method": "analytic|interval|validated-numerics|heuristic",
      "evidence_digest": "sha256:<64-lowercase-hex>"
    }
  ],
  "computation": {
    "implementation_id": "identifier",
    "implementation_version": "version",
    "source_digest": "sha256:<64-lowercase-hex>",
    "environment_digest": "sha256:<64-lowercase-hex>"
  },
  "independent_checks": [],
  "certificate_class": "CERTIFIED|INDICATIVE",
  "payload_digest": "sha256:<64-lowercase-hex>"
}
```

Values are placeholders. The frozen schema must define canonical serialization, units, exact numeric representation, overflow behavior, and digest computation. Compute the payload digest with the digest field omitted to avoid self-reference.

## 5. Conservative arithmetic

Ordinary binary64 evaluation of the square-root expression is not automatically an upper enclosure.

A certified implementation must use exact rational arithmetic with a justified square-root enclosure, outward-rounded interval arithmetic with documented guarantees, or another formally justified conservative routine. Otherwise classify the result as INDICATIVE.

Reject NaN, infinities, negative bounds, overflow, unsupported encodings, and inconsistent units.

## 6. Decision semantics

This is certificate validation, not design approval.

- ABSTAIN: missing/unknown premise, malformed payload, unsupported proof/evidence method, digest mismatch, untrusted bound, or unsupported arithmetic.
- FAIL: an explicitly violated premise, demonstrably false supplied inequality, or proven content/digest mismatch.
- PASS: every premise and evidence item is validated, arithmetic is conservative, and the theorem conclusion is satisfied.
- INDICATIVE: a non-certifying classification; it must map to ABSTAIN whenever certification is requested.

For aggregate verdicts, precedence is ABSTAIN before FAIL before PASS. GHRS_RESET remains a separate control-plane disposition, not a theorem result.

## 7. Provenance

Bind each certificate to the contract/schema version, theorem/version/formal artifact digest, problem/reference parameter/direction/norm/trial-space digests, implementation/source/environment, each bound's evidence and method, independent checks, and canonical payload digest.

A changed problem, geometry, mesh/trial space, direction, theorem artifact, implementation, or bound evidence invalidates the certificate unless a specific reuse rule establishes irrelevance.

A hash establishes identity relative to a canonicalization rule; it does not establish truth, authorship, or authenticity. Digital signatures are separate future work.

## 8. Lean/Python/Rust conformance

### Lean
Formalize the abstract premise bundle and theorem implication. Prove that all premises imply the sensitivity-error bound, that the bound is nonnegative, and that unknown or missing premises cannot construct a certified result. The current MovingSpace Lean file is only a scaffold; PEDAT-V04A has not yet been Lean-verified.

### Python
Implement a transparent reference validator with strict type/finite-number checks, premise validation, theorem/version allowlisting, evidence-method classification, conservative arithmetic policy, canonical digest verification, and deterministic reason codes.

### Rust
Implement the production contract independently. Require exact agreement with Python on verdict and reason code. Reject unknown enums, unsupported versions, absent premises, malformed evidence, and unsupported arithmetic.

### Shared adversarial vectors
Include: valid all-premises-established case; each premise unknown and violated independently; heuristic bounds; negative/NaN/infinite values; overflow; unsupported numeric encoding; wrong theorem/version/formal digest; changed problem/direction/trial-space digest; payload digest mismatch; insufficient derivative-error bound; INDICATIVE requested as CERTIFIED; unknown fields/enums.

Python and Rust must agree exactly on verdict and reason code. Lean consumes the mathematical subset within its formal domain. Do not describe Lean as executing the complete floating-point JSON verifier unless that executable bridge is implemented and tested.

## 9. Acceptance criteria

- [ ] Freeze and version the wire schema.
- [ ] Map every theorem assumption to an explicit payload field.
- [ ] Compile PEDAT-V04A in Lean with no placeholders.
- [ ] Document the theorem-to-payload soundness argument.
- [ ] Pass shared vectors in Python and Rust.
- [ ] Obtain exact Python/Rust differential agreement.
- [ ] Check the formal mathematical subset in Lean.
- [ ] Publish canonicalization and digest test vectors.
- [ ] Run Lean, Python, Rust, and differential checks in CI.
- [ ] Document that this does not establish physical-model correctness.

## 10. Non-goals

This contract does not certify arbitrary FEM mesh or geometry correctness, physical adequacy of material/support/loading assumptions, arbitrary remeshing, floating-point soundness without a rounding enclosure, solver convergence from a small residual alone, structural code compliance, or overall structural safety.

## 11. Implementation order

1. Freeze premise names and theorem statement.
2. Formalize and compile PEDAT-V04A in Lean.
3. Define canonical JSON and digest vectors.
4. Implement Python reference validation.
5. Implement Rust validation.
6. Add shared adversarial vectors and differential tests.
7. Add CI and submit a draft PR.

No production PASS claim is permitted until all acceptance criteria are satisfied.
