# Concrete Column Vertical Slice — Engineering Contract 0.1

Status: proposed implementation contract for the first end-to-end CAL demonstration.
Scope: one reinforced-concrete column design workflow. This document does not select a design standard or certify a design.

## 1. Objective

Demonstrate that CAL can accept an engineering design proposal, verify the integrity and completeness of its inputs and computation evidence, independently check selected numerical results, and issue a fail-closed decision.

The first vertical slice is deliberately narrow. It is not a general reinforced-concrete design engine, a replacement for a commercial design package, or a claim of code compliance.

## 2. Initial benchmark class

Use the previously established synthetic benchmark RC-COLUMN-001: a prismatic rectangular reinforced-concrete column with:

- section: 400 × 400 mm;
- storey / unsupported length: 3,300 mm;
- concrete: C30, with stated cube strength fcu = 30 N/mm²;
- reinforcement steel: Grade 460;
- nominal cover: 40 mm;
- ultimate actions: Nu = 1,200 kN, Mx = 90 kNm, My = 45 kNm, Vx = 45 kN and Vy = 25 kN;
- frame assumptions: braced reinforced-concrete frame, restrained at both ends, with independently supplied end moments;
- required behavior: biaxial bending and second-order / slenderness treatment;
- defined cross-section dimensions and clear cover;
- specified concrete and reinforcement material properties;
- explicit longitudinal bar layout and transverse reinforcement;
- defined effective length and end/restraint assumptions;
- an explicitly identified analysis method;
- a set of factored axial-force and moment actions, including biaxial actions if supported by the selected design standard;
- design basis: BS 8110-1:1997 with applicable amendments; the exact amendment / project adoption status remains to be fixed. Related material and detailing standards must be explicitly versioned.

The benchmark identity, source, expected results, and independent reviewer must be recorded before implementation tests are frozen.

No numerical design values or code equations are to be inferred from this document.

## 3. Required input contract

Every input is typed, unit-bearing, revisioned, and attributable to a source.

### Geometry
- section shape and dimensions;
- member length and effective length assumptions;
- cover and reinforcement coordinates;
- geometry revision.

### Materials
- concrete strength and constitutive parameters required by the selected standard;
- reinforcement yield strength and constitutive parameters;
- material source and revision.

### Reinforcement
- bar identifiers, diameters, coordinates and grades;
- tie/hoop diameter, spacing, configuration and anchorage assumptions;
- reinforcement schedule revision.

### Actions and analysis
- load cases and combinations;
- axial force and bending moments with sign convention;
- analysis method, solver identity/version and run identifier;
- second-order effects and slenderness treatment;
- source model and analysis revision.

### Design basis
- standard, edition, jurisdiction and amendments;
- resistance factors / partial factors and combination factors;
- design assumptions and explicitly unsupported provisions.

Missing, contradictory, unit-ambiguous, or unsupported inputs must not produce PASS.

## 4. Verification boundaries

### 4.1 Input and provenance verification

CAL must check:
- schema validity and exact unit declarations;
- positive and physically admissible dimensions and material parameters;
- unique object identities and monotonic revisions;
- complete dependency declaration;
- canonical input and manifest digests;
- traceable source, solver, adapter and standard versions.

### 4.2 Analysis evidence

The analysis producer supplies actions and analysis evidence. CAL checks the evidence contract and provenance; it does not infer that a solver is correct merely because its output is well-formed.

Where a linear solve certificate is applicable, the existing cal-verify/1 sparse FEM verifier may be used within its documented Gershgorin certificate domain. Unsupported cases must ABSTAIN.

### 4.3 Section and design checks

A design-code adapter must implement the selected standard's applicable provisions. The adapter must declare:
- supported member and reinforcement configurations;
- equations and clause references;
- applicability conditions and assumptions;
- numerical tolerances and rounding rules;
- unsupported cases.

The first benchmark should include, as applicable to the selected standard:
- axial-flexural resistance;
- uniaxial and biaxial interaction;
- slenderness and second-order effects;
- transverse shear;
- longitudinal reinforcement limits and detailing;
- transverse reinforcement and confinement detailing.

No check may be silently omitted. An unsupported required check forces ABSTAIN.

### 4.4 Independent numerical check

At least one critical section-capacity calculation must be independently implemented or independently reproduced. The two implementations must not share the same calculation routine.

Record:
- input fingerprint;
- producer and checker identities and versions;
- intermediate quantities needed for review;
- numerical residuals and tolerances;
- final comparison and disposition.

Agreement between implementations is evidence of consistency, not proof that the selected engineering model or code interpretation is correct.

## 5. Formal assurance allocation

Lean should formalize properties of the assurance contract, including:
- dependency completeness relative to declared runtime reads;
- revision invalidation;
- evidence-to-artifact fingerprint binding;
- successful-check requirement for recertification;
- rejection of stale verification records;
- fail-closed behavior for missing or unsupported evidence.

Rust should implement the deterministic verifier for:
- schema and unit-contract enforcement;
- canonical fingerprint construction;
- dependency and revision checks;
- evidence lifecycle transitions;
- checker-result and artifact binding;
- deterministic PASS / FAIL / ABSTAIN decisions.

Python should orchestrate the engineering workflow and adapters. Solver and design-code calculations remain outside the trusted CAL verifier unless separately verified.

A Lean theorem about the abstract contract does not by itself prove that Rust, Python, an external solver, or a code adapter implements that contract. Correspondence must be supported by shared golden vectors, differential tests, code review and targeted implementation verification.

## 6. Decision semantics

- PASS: every required check in the declared, supported contract passed, and evidence is current and complete.
- FAIL: a supported check demonstrates a violated requirement.
- ABSTAIN: evidence is missing, stale, ambiguous, unsupported, numerically inconclusive, or outside the declared applicability domain.

PASS is scoped to the exact benchmark, design basis, inputs, revisions, tools and checks recorded in the evidence manifest. It is not a general declaration of structural safety or professional approval.

## 7. Required adversarial cases

The first test suite must include:
1. missing or ambiguous units;
2. changed concrete strength after analysis;
3. changed reinforcement layout after capacity verification;
4. missing load combination;
5. stale analysis revision;
6. mismatched artifact or manifest digest;
7. verification result from an earlier recomputation;
8. failed or non-independent checker;
9. unsupported slenderness or biaxial interaction case;
10. numerical disagreement beyond the declared tolerance;
11. omitted required design check;
12. invalid or unsupported design-standard edition.

Cases 1–12 must never result in PASS. Expected FAIL versus ABSTAIN must be specified per case.

## 8. Acceptance gates

The vertical slice is complete only when all gates pass:

- [ ] Benchmark and source are identified and independently reviewed.
- [ ] Design standard, edition and applicable provisions are selected.
- [ ] Versioned input and evidence schemas are frozen.
- [ ] Lean proofs compile in pinned CI with no admitted proofs.
- [ ] Rust verifier passes unit, property and adversarial tests.
- [ ] Lean/Rust shared golden vectors agree.
- [ ] Independent section-capacity check agrees within declared tolerances.
- [ ] Analysis and design evidence are bound to exact input and artifact fingerprints.
- [ ] All unsupported or stale cases fail closed.
- [ ] A human engineering review records the final disposition.

## 9. Explicit exclusions for version 0.1

- General-purpose RC column design across all standards.
- Automatic interpretation of drawings or IFC as authoritative design input.
- Nonlinear finite-element solver verification in full generality.
- Automatic professional approval or autonomous issue-for-construction.
- Treating hashes, compiler success, test coverage or model agreement as standalone proof of engineering correctness.

## 10. Decisions required before numerical implementation

The following are intentionally unresolved and must be selected from the benchmark source rather than guessed:

1. Exact adopted BS 8110-1:1997 amendment status and the applicable editions of referenced material / detailing standards.
2. Final longitudinal-bar and link arrangement for RC-COLUMN-001, plus an independently reviewed reference calculation. The geometry, material strengths, cover and ultimate actions above are the established synthetic baseline.
3. Analysis method, effective-length factors, end-restraint representation and treatment of slenderness / second-order effects.
4. Independent reference calculation and reviewer.
5. Which checks are mandatory for the first benchmark and which are explicitly out of scope.
