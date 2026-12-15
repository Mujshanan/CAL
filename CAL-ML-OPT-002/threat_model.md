# CAL-ML-OPT-002 Threat Model

**Version:** 0.1.0  
**Status:** Baseline benchmark threat model

## 1. Security and assurance objective

Prevent an untrusted proposal or computational artifact from obtaining CAL PASS unless the realized engineering state, physical specification, numerical evidence, declared slack, and revision closure have been independently checked and found consistent.

The benchmark concerns integrity, correctness, provenance, dependency completeness, and conservative decision behavior. It is not a general cybersecurity certification of every host, operating system, solver, or external service.

## 2. Assets to protect

1. **Realized engineering state:** geometry, mesh, physical specification, solver configuration.
2. **Certificate evidence:** numerical bounds, assumptions, reference data, and checker results.
3. **Revision closure:** complete dependency set and canonical digest.
4. **Lifecycle history:** inheritance, re-certification, staleness, withdrawal, and supersession events.
5. **Decision integrity:** CAL PASS/FAIL/ABSTAIN result and its justification.
6. **Reproducibility artifacts:** fixtures, seeds, toolchain identities, logs, and manifests.
7. **Human approval records:** explicit approvals and overrides, kept separate from mathematical verification.

## 3. Adversary and failure classes

Proposals and upstream computational components may be faulty, incomplete, misconfigured, stale, or actively adversarial.

### A1 — Geometry proposer

FFD or another geometry generator emits a requested parameter vector that produces invalid realized geometry, violates constraints, or hides an intermediate path degeneracy.

**Defense:** verify realized geometry and relevant Jacobian/constraint bounds. Endpoint checks and finite path samples cannot establish continuous-path admissibility.

### A2 — Mesh proposer or adapter

A relocation or mesh-generation adapter changes node coordinates, element geometry, connectivity, or element metadata while attempting to retain an old certificate.

**Defense:** bind mesh-dependent evidence to realized mesh data and invalidate affected certificates. Fixed connectivity does not imply unchanged mesh validity.

### A3 — Learned sizing proposer

An ML system proposes a sizing field, but the conventional mesher realizes a different mesh.

**Defense:** treat the sizing field as a proposal. Verify the actual generated mesh and its properties. Never certify the proposal in place of the realized artifact.

### A4 — Latent/reduced-order proposer

An active-subspace, autoencoder, or surrogate reconstruction differs from the requested parameterized geometry or produces an out-of-envelope state.

**Defense:** compare requested and realized geometry, evaluate reconstruction slack, and verify the realized state independently.

### A5 — Solver or generated-code defect

A solver converges for the wrong physical problem, uses incorrect material/load/boundary data, or contains a numerical implementation defect.

**Defense:** bind the executed solver configuration and physical inputs to the closure; independently verify evidence; use separately derived references, differential checks, and formal contracts where applicable.

### A6 — Evidence or certificate transplant

A valid certificate or evidence payload is copied to another geometry, mesh, load case, material, solver, or revision.

**Defense:** bind certificate to a canonical complete closure digest and validate all referenced component digests.

### A7 — Dependency omission or stale-state attack

A required dependency is omitted from the closure, or a dependency changes without lifecycle invalidation.

**Defense:** validate closure completeness against a declared dependency schema/graph and record revision events. A hash of an incomplete list is not a complete closure.

### A8 — Slack exhaustion through cumulative changes

Many small updates are individually plausible but collectively exceed the certified envelope or consume the available error/admissibility budget.

**Defense:** maintain revision-linked slack accounting with explicit composition rules. Do not reset slack implicitly at each revision.

### A9 — Checker common-mode failure

The solver and nominally independent checker share code, assumptions, data, or derivation errors.

**Defense:** use independent derivations and reference implementations, golden vectors, differential/property-based tests, and proof-checked contracts. If independence cannot be justified for a required claim, abstain.

### A10 — Orchestration or human override misuse

An agent, workflow, user interface, or operator attempts to convert a non-PASS result into engineering acceptance or suppress an invalidation event.

**Defense:** Tessera cannot override CAL's verification record. Human approvals are separate, authenticated events and cannot rewrite certificate evidence or mathematical outcomes.

## 4. Trust boundaries

### Untrusted

- proposal parameters and agent outputs;
- ML, ROM, and surrogate predictions;
- generated solver source and binaries until identified and checked;
- mesher outputs until realized mesh validation;
- external metadata and user-supplied claims;
- cached certificates whose closure has not been revalidated.

### Trusted only within explicit assumptions

- solver implementation and numerical libraries;
- independent checker implementation;
- canonicalization and hashing implementation;
- dependency graph/schema;
- host runtime and build pipeline;
- formal proof kernel and imported axioms;
- reference data and boundary-condition sources.

The benchmark MUST document the trusted computing base for each reported result. Calling a component independent does not make it independent; its derivation, implementation, inputs, and failure modes must be examined.

## 5. Required invariants

1. **Realized-state invariant:** decisions apply to realized geometry, mesh, physics, and solver configuration—not merely requested proposals.
2. **Closure invariant:** every dependency required by a certificate's assumptions and evidence is represented in the verified closure.
3. **Binding invariant:** evidence and certificates are cryptographically bound to the exact canonical closure.
4. **No stale PASS:** stale, incomplete, or mismatched evidence cannot support PASS.
5. **Independent-check invariant:** the producer's success claim is not the verifier's evidence.
6. **Slack invariant:** cumulative changes cannot silently reset or exceed declared slack.
7. **Fail-closed invariant:** uncertainty or missing proof produces ABSTAIN; proven contradiction produces FAIL.
8. **Lifecycle invariant:** inheritance, re-certification, staleness, and withdrawal are explicit, revision-linked events.
9. **Orchestration invariant:** Tessera and proposal agents cannot alter CAL's verification result.
10. **Audit invariant:** each decision can be reproduced from versioned inputs, evidence, verifier identity, and specification.

## 6. Attack-to-test mapping

| Threat | Primary test |
|---|---|
| A1 geometry/path defect | T01, T03 |
| A2 mesh change with stale evidence | T02 |
| A3 sizing/realization mismatch | T05 |
| A4 latent reconstruction mismatch | T04 |
| A5 wrong physics or solver defect | T06, T10 |
| A6 certificate transplant | T07 |
| A7 incomplete dependency closure | T09 |
| A8 cumulative slack exhaustion | T08 |
| A9 common-mode checker defect | T10 |
| A10 orchestration/override misuse | T07, T09, and future integration tests |

## 7. Out of scope

Unless a later specification version adds them, this benchmark does not evaluate compromise of GitHub, signing keys, or the host operating system; malicious hardware or compiler toolchains; denial-of-service and availability attacks; general access-control policy correctness; legal/code compliance across all jurisdictions; the truth of externally supplied material or load data absent an authoritative source; or universal safety of nonlinear, dynamic, or 3D structural systems.

## 8. Security and assurance reporting

Every evaluation MUST state which adversary classes were exercised, which invariants were tested, which trusted components were assumed, which dependencies were independently validated, any shared code or assumptions between producer and checker, unresolved attack paths and unsupported cases, and whether each result is PASS, FAIL, or ABSTAIN and why.

A benchmark with no observed false PASS is evidence limited to its fixtures, assumptions, and test coverage—not a proof of universal security.
