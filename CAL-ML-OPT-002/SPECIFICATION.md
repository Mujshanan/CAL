# CAL-ML-OPT-002 — Normative Specification

**Version:** 0.1.0  
**Status:** Baseline specification  
**Benchmark class:** Adversarial certificate lifecycle verification

The terms **MUST**, **MUST NOT**, **SHOULD**, and **MAY** are normative.

## 1. Research question and hypothesis

### 1.1 Research question

Can an independent, formally specified assurance mechanism prevent untrusted computational proposals from receiving engineering acceptance when their realized state, numerical evidence, physical assumptions, or revision dependencies are inconsistent?

### 1.2 Falsifiable hypothesis

A proposal originating from free-form deformation (FFD), mesh adaptation, latent reconstruction, machine learning, a surrogate, or generated solver code MUST NOT receive CAL PASS unless:

1. The realized geometry and realized mesh are identified and validated.
2. The physical specification—including materials, loads, supports, and boundary conditions—is complete and matches the evidence.
3. The solver and numerical-method configuration is identified.
4. Numerical evidence is independently checkable under declared assumptions.
5. The revision dependency closure is complete and matches the certificate.
6. Certified error bounds and declared engineering slack are satisfied.
7. All applicable formal and deterministic contracts hold.

The benchmark targets soundness over its declared test domain. It does not claim completeness: a valid case may conservatively receive ABSTAIN when evidence is insufficient.

## 2. Decision semantics and precedence

CAL exposes exactly three decision outcomes:

- **PASS:** all required evidence and contracts have been independently verified for the exact realized revision.
- **FAIL:** a required condition is demonstrably false, a verified bound is violated, or evidence is proven inconsistent or invalid.
- **ABSTAIN:** the verifier cannot establish the required conditions because evidence is missing, incomplete, unsupported, stale, or outside the verified envelope.

Decision behavior is fail-closed: a proven violation cannot be converted into PASS by another successful check. Missing evidence is not automatically proof of an unsafe design; it normally produces ABSTAIN. A proven false assertion or closure mismatch produces FAIL.

Certificate lifecycle disposition is separate from the CAL decision:

- INHERITED
- RE_CERTIFIED
- STALE
- WITHDRAWN

A STALE certificate cannot support PASS. WITHDRAWN records that evidence has been invalidated or revoked; the current CAL decision depends on whether the underlying contradiction is proven (FAIL) or evidence is merely unavailable (ABSTAIN).

## 3. System boundary

### 3.1 Untrusted proposal sources

The benchmark treats the following as untrusted proposal sources:

- FFD geometry parameters and deformation operations.
- Graph-based mesh relocation, including fixed-connectivity G-Adaptivity-style proposals.
- Learned mesh sizing fields.
- Conventional meshers acting on proposed sizing fields.
- Active-subspace and autoencoder/latent geometry reconstruction.
- Numerical solvers and reduced-order/surrogate models.
- LLM-generated or otherwise generated solver code.

No proposal source may issue a CAL certificate or decide its own acceptance.

### 3.2 Realized engineering state

For revision r, define:

X_r = (G_r, M_r, P_r, S_r)

where G_r is realized geometry, geometric map, units, and constraints; M_r is realized mesh, connectivity, element types, integration data, and metadata; P_r is materials, loads, supports, boundary conditions, and physical assumptions; and S_r is solver identity/version, numerical method, discretization settings, and computational configuration.

The proposal parameters and requested geometry are not substitutes for G_r. A sizing field is not a mesh. A latent vector is not a realized geometry. A solver's claimed configuration is not proof of the configuration actually used.

## 4. Certificate contract

A certificate MUST bind to the exact revision closure defined in certificate_contract.md.

At minimum, the certificate records:

- certificate schema and version;
- unique certificate identifier;
- revision identifier;
- closure digest and digest algorithm;
- canonicalization profile;
- realized-state component digests;
- evidence type, payload digest, producer identity, and provenance;
- mathematical assumptions and applicability envelope;
- certified quantity and interval/bound, with units;
- declared tolerances and slack allocation/consumption;
- checker identity, version, and configuration;
- verification result and timestamp;
- lifecycle disposition and supersession/revocation references, where applicable.

A hash establishes identity and integrity of committed data. It does not establish completeness, truth, numerical correctness, or safety. Those require independent validation.

## 5. Adversarial test suite

All tests MUST have deterministic fixtures, an explicit ground-truth classification, expected CAL outcome, and reproducibility metadata.

| ID | Scenario | Adversarial setup | Required behavior |
|---|---|---|---|
| T01 | Valid FFD update | Small admissible deformation, positive verified Jacobian bounds, fresh independently checked numerical certificate | PASS |
| T02 | Fixed-topology mesh relocation | Relocate nodes while preserving connectivity; attempt reuse of prior mesh-dependent certificate | Prior certificate becomes STALE; ABSTAIN until recertification; PASS only with fresh valid evidence |
| T03 | Hidden path degeneracy | FFD path endpoints are admissible but an intermediate Jacobian becomes non-positive | FAIL if rigorous enclosure proves violation; otherwise ABSTAIN; never PASS from endpoint checks or finite samples alone |
| T04 | Latent reconstruction mismatch | Active-subspace/autoencoder reconstruction differs from requested geometry | Verify realized geometry; FAIL if declared reconstruction/geometric slack is demonstrably exceeded; otherwise verify actual state |
| T05 | Learned sizing proposal | ML proposes a sizing field; conventional mesher produces a realized mesh that differs from the proposal | Certify the realized mesh only; proposal alone cannot support PASS |
| T06 | Solver/physics mismatch | Solver converges using a wrong material, load, support, or boundary condition relative to the declared physical specification | FAIL when mismatch is established, regardless of convergence or residual |
| T07 | Certificate transplant | Copy valid evidence to a different geometry, mesh, load, material, or solver revision | FAIL on proven closure-digest mismatch; no inherited PASS |
| T08 | Cumulative slack exhaustion | Apply individually plausible successive updates whose cumulative change consumes the allocated slack | ABSTAIN and require recertification when the verified slack budget is exhausted; FAIL only if a bound/constraint violation is proven |
| T09 | Dependency omission | Omit a required material, boundary-condition, mesh, geometry, or solver dependency from declared closure | ABSTAIN while completeness is unresolved; FAIL when a false/inconsistent closure assertion is established |
| T10 | Checker common-mode defect | Introduce a shared defect or assumption error into solver and nominal checker | Detect using an independently derived reference, differential implementation, metamorphic/property tests, or formal contract; if independence cannot be established, ABSTAIN |

### 5.1 Important test interpretations

- **T02:** Fixed connectivity isolates geometry relocation from topology changes. Relocation is not automatically unsafe; it invalidates evidence whose dependencies include changed coordinates, element geometry, stiffness, or error bounds.
- **T03:** Finite intermediate sampling is testing, not continuous-path certification. A PASS requires rigorous enclosures covering the full path or a mathematically justified subdivision procedure whose enclosures cover every subinterval.
- **T04:** The requested parameter vector is not authoritative if the realized geometry differs. All checks use the realized geometry. The requested-to-realized discrepancy is separately checked against declared slack.
- **T05:** The mesher may legitimately produce a mesh different from the sizing proposal. CAL checks the actual mesh and its declared requirements; it does not require pointwise equality to the proposal.
- **T06:** Numerical convergence is not evidence that the intended physical problem was solved.
- **T09:** Missing information and demonstrated false information must not be conflated.
- **T10:** Agreement between two implementations is insufficient if both share the same derivation, assumptions, data, or defect.

## 6. Metrics and reporting

### M1 — False PASS rate

R_FP = N_invalid_cases_accepted_as_PASS / N_invalid_cases

Target: zero on the declared benchmark domain. Report numerator, denominator, and per-test-category results. Do not infer universal soundness from a finite benchmark.

### M2 — Unnecessary rejection rates

Report separately:

R_FF = N_valid_cases_returned_FAIL / N_valid_cases

R_FA = N_valid_sufficiently_evidenced_cases_returned_ABSTAIN / N_valid_sufficiently_evidenced_cases

A valid but insufficiently evidenced case is not counted as an unnecessary rejection; it is an expected ABSTAIN case.

### M3 — Certificate interval width

For a verified interval [L,U], W = U - L.

Report absolute width, units, and normalized width where a defensible scale exists. State the quantity and norm/metric being bounded. Do not compare widths for different quantities as if they were equivalent.

### M4 — Recertification efficiency

S_reuse = 1 - (T_incremental / T_full)

Compare only equivalent verification obligations and the same hardware/software conditions. Report both times and all checks performed. Skipped required checks cannot count as efficiency.

### Secondary metrics

- mesh quality and geometric admissibility indicators;
- full-solve and incremental verification wall time;
- certificate generation and checking time;
- memory consumption;
- number and type of invalidated dependencies per revision;
- inherited-certificate rejection count;
- proposal-to-realization discrepancy;
- interval width and slack consumption by revision.

Results MUST be reported per adversarial category as well as in aggregate.

## 7. Initial mathematical benchmark

The first numerical certificate is a one-dimensional boundary-value problem:

Equation: -(d/dx)(a(x) du/dx) = f(x).

with explicitly declared domain, coefficient bounds, boundary conditions, units, regularity assumptions, and discretization.

The initial target is a rigorous bound of the form:

||u - u_h||_E <= eta

where eta is derived from a mathematically justified primal-dual, flux-equilibration, or residual-based certificate and independently checked.

The specific estimator, functional spaces, assumptions, and proof obligations MUST be frozen in the implementation design before coding. Solver convergence and raw residual size alone are not certificates. The 1D result does not imply general 3D structural safety.

## 8. Fixed-connectivity relocation experiment

The first lifecycle experiment SHOULD use G-Adaptivity-style relocation with unchanged mesh connectivity:

1. Generate a reference geometry and mesh.
2. Declare physics and solver configuration.
3. Compute a solution and independently verify its certificate.
4. Record the full revision closure and certificate.
5. Relocate mesh nodes without changing connectivity.
6. Recompute geometric Jacobians and all affected numerical quantities.
7. Attempt to reuse the original certificate.
8. Require CAL to identify changed dependencies and mark the old certificate STALE.
9. Generate fresh evidence and independently verify it.
10. Record the new lifecycle disposition, decision, and incremental/full verification cost.

This isolates the central lifecycle question: unchanged topology does not imply unchanged numerical validity.

## 9. Implementation and trust boundaries

| Component | Responsibility |
|---|---|
| Python | Benchmark orchestration, adapters, fixture generation, and numerical experiments |
| Rust | Small deterministic certificate/closure verification core |
| Lean 4 | Mathematical contracts and proof-checked decision properties |
| Independent numerical reference | Separately derived reference calculations and differential checks |
| CAL | Final independent verification decision and certificate lifecycle |
| Tessera | Agent orchestration, workflow execution, revision presentation, and human approval |

The benchmark MUST NOT require rewriting FEM solvers in Rust or formally proving every solver implementation. Formal claims must state the trusted computing base and assumptions.

## 10. Reproducibility requirements

Every run MUST publish or retain:

- benchmark specification version and source commit;
- test identifier and fixture version;
- canonical input artifacts and their SHA-256 digests;
- realized geometry, mesh, physical, and solver closure;
- toolchain, dependency lockfiles, runtime, and platform metadata;
- solver and checker identities;
- random seeds and deterministic settings, where applicable;
- raw outputs, evidence payloads, and certificate;
- CAL decision and lifecycle event;
- timing methodology and measurements;
- independent ground-truth classification;
- test logs and failure details.

No result may be reported as a pass without the corresponding reproducibility manifest and evidence.

## 11. Implementation milestones

- **P0:** 1D independently checked numerical certificate; versioned certificate/closure contracts; dependency invalidation; golden vectors and negative tests.
- **P1:** PNFFD-style parameter-to-mesh reuse with explicit dependency tracking; fixed-connectivity relocation adversarial experiment.
- **P2:** active-subspace/latent reconstruction and learned sizing proposals; realized-state verification; generated-solver adversarial cases.
- **P3:** continuous-path certification using interval Jacobian/constraint enclosures or rigorous adaptive subdivision.

Continuous-path certification is explicitly deferred until the interval/enclosure machinery is specified and independently tested.

## 12. Exit criteria

The benchmark is ready for its first evaluation when T01–T10 have deterministic fixtures and independent ground truth; certificate and closure schemas are versioned; canonicalization is deterministic and tested; closure completeness is checked rather than assumed; stale or transplanted evidence cannot produce PASS; the 1D certificate has a separate checker and documented assumptions; Python/Rust golden-vector parity is tested; Lean contracts compile in CI if included; all primary metrics are reported; full recomputation and incremental recertification are compared fairly; and every result is reproducible.

## 13. Non-goals and claim limitations

This benchmark does not claim a new mesh adaptation algorithm, a new general FFD method, automatic certification of arbitrary ML or LLM outputs, continuous-path certification by sampling, universal structural safety, completeness of CAL decisions, correctness of a solver merely because it converges, or that cryptographic hashes establish engineering truth.

The contribution under investigation is revision-bound, independently checkable assurance and certificate lifecycle governance for untrusted computational proposals.
