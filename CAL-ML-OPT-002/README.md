# CAL-ML-OPT-002

**Adversarial Certificate Lifecycle Verification for Parametric Geometry, Adaptive Meshes, and Surrogate-Assisted Structural Computation**

- Specification version: **0.1.0**
- Status: **Research benchmark specification baseline**
- Scope: specification and reproducibility contract; implementation is not implied.

## Purpose

CAL-ML-OPT-002 tests whether untrusted computational proposals can obtain a CAL PASS only when the realized engineering state, physical specification, independently checkable numerical evidence, declared slack, and revision dependency closure agree.

This is an **adversarial assurance and certificate-lifecycle benchmark**, not a mesh-quality contest and not a claim that CAL proves arbitrary structural safety.

## Documents

- [Normative benchmark specification](SPECIFICATION.md)
- [Threat model and trust boundaries](threat_model.md)
- [Certificate and revision-closure contract](certificate_contract.md)
- [Certificate JSON Schema](schemas/certificate.schema.json)
- [Revision-closure JSON Schema](schemas/revision_closure.schema.json)
- [Benchmark-run manifest JSON Schema](schemas/benchmark_run_manifest.schema.json)
- [Executable implementation contract](implementation/CONTRACTS.md)
- [1D equilibrated-flux certificate derivation](implementation/1D_CERTIFICATE.md)
- [1D certificate JSON Schema](schemas/one_d_certificate.schema.json)
- [Rust CAL-CJSON-1 core](implementation/rust/src/lib.rs)
- [Shared Python/Rust canonicalization vectors](fixtures/canonical_golden_vectors.json)
- [T02 fixed-connectivity relocation experiment](implementation/T02_FIXED_CONNECTIVITY.md)

## Governing principle

A proposal is not evidence. A converged computation is not, by itself, a certificate. A certificate is not valid outside the state, assumptions, and dependencies for which it was verified.

FFD, mesh relocation, learned sizing fields, latent reconstruction, surrogate models, and generated solver code are untrusted proposal sources. CAL verifies the **realized** geometry, mesh, physics, solver configuration, evidence, and revision closure.

## Scope boundary

The v0.1.0 specification is accompanied by executable Python contracts, a Rust CAL-CJSON-1 core with shared golden-vector parity, an exact-rational 1D equilibrated-flux prototype, and a fixed-connectivity T02 relocation fixture. T02 is implemented as a 1D lifecycle test, not a general mesh-adaptation algorithm. The remaining adversarial scenarios are not yet fully implemented; the 1D prototype is not Lean-verified; and continuous-path admissibility has not been certified.

## Initial implementation sequence

1. Freeze the benchmark specification and threat model.
2. Implement versioned certificate and dependency-closure contracts.
3. Implement a one-dimensional primal-dual certificate with an independent checker.
4. Implement lifecycle dispositions and revision invalidation.
5. Implement T01–T10 adversarial cases.
6. Evaluate the declared metrics and publish reproducible evidence.

## Repository boundaries

- **CAL** owns certificate validity, independent checking, decision semantics, and lifecycle dispositions.
- **Solver and proposal adapters** produce candidate states and evidence; they do not self-certify.
- **Tessera** orchestrates agents, tools, revisions, and human approvals; it cannot override CAL.
- **MovingSpace** remains a separate mathematical research library for moving-space sensitivity analysis.

## Versioning

Changes to normative assumptions, test definitions, expected outcomes, certificate fields, or metrics require a specification version change and a recorded change log. Results must identify the exact specification version and commit.
