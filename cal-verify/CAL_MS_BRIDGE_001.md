# MS-CAL-BRIDGE-001 — PEDAT-V04A certificate contract

**Status:** contract design / implementation target. This document does not claim that the Lean theorem, estimator, certificate serializer, or Rust acceptance path is implemented.

## 1. Purpose

Define the boundary by which a MovingSpace sensitivity-error result may be presented to the CAL verification kernel. The first target is PEDAT-V04A, including its closure-based form. The bridge transports a *claim, premises, witnesses, and validation results*; it does not turn a numerical estimate into a proof.

The bridge is intentionally narrower than a general theorem registry. It does not certify a finite-element model, a physical structure, a solver, or regulatory compliance.

## 2. The theorem contract

For a real Hilbert space with reference inner product induced by the coercive form b₀, let W be the closure of the represented Galerkin subspace. Under the theorem's differentiability, localized operator-derivative bound, and exact Galerkin-orthogonality assumptions, the target conclusion is

    ‖ė‖ ≤ sqrt(β² δ₀,V² + δ̄₁²).

The certificate must identify the exact theorem revision and the interpretation of every norm and quantity. In particular:

- β is an upper bound for the localized bilinear-form derivative relative to the declared energy norm.
- δ₀,V bounds the localized baseline error in the declared seminorm.
- δ̄₁ bounds the orthogonal component of the continuous solution derivative relative to W.
- the right-hand side is a theorem-derived upper bound only when all three inputs are themselves valid upper bounds and every theorem premise is established.

A floating-point value for any quantity is not, by itself, an upper-bound certificate.

## 3. Required premise groups

The bridge records each premise as one of: `PROVED`, `CHECKED`, `UNSUPPORTED`, or `MISSING`. Only `PROVED` or explicitly permitted, independently validated `CHECKED` premises can be accepted under a theorem policy. The policy must state which class each premise requires; the kernel must not silently upgrade CHECKED to PROVED.

### A. Mathematical premises

1. The reference form b₀ defines the declared Hilbert/energy norm and is coercive on the declared space.
2. The family b̂ₜ is operator-norm differentiable at the reference parameter, with b̂₀=b₀.
3. The continuous and discrete solution paths are strongly differentiable in the declared ambient space.
4. The localized derivative bound holds for all required arguments and extends to W by the declared continuity/density argument.
5. Exact Galerkin orthogonality holds on the represented subspace for the required parameter neighborhood, and its extension to W is justified.
6. The derivative of the discrete solution belongs to W, with the closure argument recorded.

The certificate must reference the formal theorem artifact and proof build identity for any premise claimed as Lean-proved. A source file name alone is not a proof identity.

### B. Discretization and space premises

- identify the ambient/reference space and represented trial space;
- identify the closure W and projection convention;
- state whether the mesh is fixed on a reference domain, mapped by an ALE/pullback, or remeshed;
- record the exact transport/pullback relation required by the theorem;
- reject arbitrary remeshing as satisfying exact transport unless a separate theorem establishes it;
- distinguish a basis representation from the subspace it spans.

### C. Numerical witness premises

For each β, δ₀,V, and δ̄₁ witness, record:
- value and units/scaling convention;
- whether it is an estimate or a certified upper bound;
- method and implementation version;
- arithmetic/precision and rounding policy;
- quadrature, geometry, coefficient, discretization, and algebraic-solver error treatment;
- source data and content hashes;
- independent validation evidence.

No heuristic indicator, sampled maximum, finite-difference result, or fine-grid difference may be relabelled as a certified upper bound without a justified enclosure argument.

## 4. Certificate data model

The canonical payload should contain these logical groups (the final JSON schema and versioned Rust types are a subsequent implementation task):

| Group | Required content |
|---|---|
| `contract` | schema id/version, theorem id/version, policy id/version |
| `claim` | target inequality, norm convention, reference parameter/direction |
| `domain` | ambient space, reference geometry, trial-space identity, closure/projection convention |
| `premises` | each premise id, status, evidence reference, rationale |
| `witnesses` | β, δ₀,V, δ̄₁ values, bound-kind, units, method and precision |
| `derived` | computed theorem RHS, arithmetic method, outward-rounding/enclosure evidence |
| `provenance` | source revision, input hashes, implementation/build identities, solver metadata |
| `validation` | Lean proof identity, Python reference result, Rust kernel result, independent checks |
| `decision` | kernel verdict and stable reason codes; never caller-supplied as authoritative |

The canonical encoding must be specified before hashing. Hashes bind the exact canonical bytes, schema version, theorem version, policy version, input identities, and evidence references. A digest establishes identity/integrity of bytes, not truth, authorship, or a digital signature.

## 5. Verdict policy

The bridge uses the CAL kernel's fail-closed semantics:

- **ABSTAIN** if a required premise is missing, unsupported, malformed, stale, unbound, or not established at the required assurance level; if a witness is only heuristic where a certified bound is required; or if the theorem/policy/schema version is unsupported.
- **FAIL** only when the contract is applicable, evidence is sufficient to evaluate the claimed condition, and a required condition is demonstrably violated.
- **PASS** only when every required premise and witness is validated and the derived bound is conservatively computed under the declared arithmetic policy.

Do not interpret ABSTAIN as a mathematical counterexample. Do not interpret PASS as physical-model validation or engineering approval. A GHRS_RESET control-plane disposition is not a theorem verdict and must remain outside this three-valued mathematical certificate result.

## 6. Division of responsibility

### Lean

Proves abstract mathematical propositions from explicit premises. It does not automatically prove that concrete floating-point inputs satisfy those premises, that JSON was parsed correctly, or that a Rust computation implements the theorem.

### Python

Provides orchestration, a transparent reference calculation, test-vector generation, and independent comparison. Agreement with Rust is implementation conformance evidence, not a mathematical proof.

### Rust kernel

Validates schema and canonical inputs, premise status policy, hashes/provenance bindings, witness admissibility, conservative derived arithmetic, and fail-closed verdict rules. The kernel must not accept a caller-provided PASS as evidence.

### Independent numerical validation

Checks concrete witnesses against independent calculations, manufactured solutions, finite-difference sweeps, refinement studies, and error accounting. A numerical check is not promoted to a proof unless its own enclosure/rounding assumptions are established.

## 7. Differential-testing plan

The eventual conformance suite must distinguish three separate test families:

1. **Mathematical theorem tests:** Lean compiles the abstract theorem and premise implications.
2. **Reference/kernel contract tests:** Python and Rust consume identical canonical certificate vectors and agree on parsing, admissibility, derived quantities, verdicts, and reason codes.
3. **Numerical witness tests:** independently generated cases test whether supplied witnesses actually satisfy their claimed upper-bound obligations.

Shared vectors should include valid certificates, missing premises, unsupported theorem revisions, heuristic-only estimates, under-reported bounds, changed input hashes, stale proof/build identities, invalid domains, non-finite values, and arithmetic edge cases.

Do not claim three-way differential parity for the full theorem merely because Lean builds while Python and Rust agree. The Lean artifact currently proves conditioning/coercivity results in a separate sparse-solver formalization; the MovingSpace PEDAT theorem has not yet been formalized in Lean. The test report must name exactly which propositions and executable interfaces each tool checks.

## 8. Acceptance criteria for MS-CAL-BRIDGE-001

- [ ] Freeze theorem statement and assumptions against the MovingSpace research document.
- [ ] Assign stable premise identifiers and assurance levels.
- [ ] Define canonical schema and versioning.
- [ ] Define certified-bound versus heuristic-estimate types.
- [ ] Define theorem RHS calculation with conservative arithmetic requirements.
- [ ] Bind theorem, policy, inputs, witnesses, and proof/build artifacts by canonical hashes.
- [ ] Add Python reference validator and adversarial vectors.
- [ ] Add matching Rust contract validation and parity runner.
- [ ] Add a Lean formalization of the abstract PEDAT-V04A theorem, or explicitly leave Lean proof status as NOT_FORMALIZED.
- [ ] CI builds the Lean package and runs Python/Rust vectors; report results by assurance layer.
- [ ] Document limitations and ensure ABSTAIN on every unsupported proof-to-witness transition.

## 9. Non-goals

This milestone does not:
- prove the concrete FEM discretization is physically correct;
- certify arbitrary mesh adaptation/remeshing;
- prove floating-point soundness merely from real-number Lean theorems;
- validate a posteriori estimators before their reliability assumptions and constants are proved;
- provide digital signatures or identity attestation;
- certify structural safety, code compliance, or a complete design.

## 10. Current baseline and next implementation sequence

The current MovingSpace repository documents PEDAT-V04A analytically and includes finite-dimensional moving-Galerkin and subspace-kinematics test oracles. Its current Lean source is only a basic example; the PEDAT theorem is not yet Lean-verified. CAL's existing Lean work addresses conditioning and coercivity/positive-definiteness obligations, while the sparse numerical verifier has Python/Rust parity vectors. Those are useful foundations but are not this bridge.

Implementation order:
1. formalize the abstract PEDAT theorem in a dedicated Lean module with explicit assumptions;
2. freeze the certificate schema and premise IDs;
3. implement the Python reference validator and shared adversarial vectors;
4. implement matching Rust parsing/validation and conservative arithmetic;
5. connect the existing numerical witness producers only after independent validation;
6. add CI and publish assurance-layer-specific reports.

Until those steps pass, this document is a design contract, not an implemented CAL capability.
