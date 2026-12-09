# CAL 0.1 — Architecture and ownership boundaries

**Status:** proposed baseline for review

## Purpose

CAL is an open-source, headless Python verification and execution-assurance library. It provides reusable contracts and mechanisms for authorization, execution identity and lifecycle, independent verification, evidence recording, artifact provenance, checkpoints, and recovery.

CAL is imported and called by other Python applications. Its minimal core must not require a GUI, Rhino, Grasshopper, a structural solver, a network service, or a particular operating system. Optional integrations must remain outside the core import path.

CAL does not establish that a domain model is physically correct merely because a workflow completed or its evidence is internally consistent.

## Responsibility allocation

| Concern | Owner |
|---|---|
| Authorization contracts and policy evaluation | CAL |
| Execution identity and lifecycle | CAL |
| Verification protocol and verdict aggregation | CAL |
| Evidence ledger, provenance and closure checks | CAL |
| Artifact attestation and integrity checks | CAL |
| Checkpoint, recovery and anti-rollback primitives | CAL |
| Structural model, loads and combinations | Tessera |
| Structural solver dispatch and engineering algorithms | Tessera |
| Structural code equations and engineering acceptance | Tessera / qualified engineering methods |
| Moving-space mathematics, PEDAT and sensitivity estimators | MovingSpace |
| Mathematical benchmarks and formal proofs | MovingSpace |
| Domain-specific verifier implementation | Owning application or separately versioned verifier package |

## Conceptual lifecycle

The lifecycle is a conceptual state model, not yet a claim about the exact historical implementation:

PROPOSED → AUTHORIZED → RUNNING → VERIFIED → RECORDED

Exceptional paths must be explicit: REJECTED, FAILED, ABSTAINED, and INTERRUPTED. A rejected or interrupted run must never be represented as a successful verification closure.

## Trust and safety invariants

- Authorization is explicit, scoped and bound to the relevant operation and version identity.
- Execution identity binds inputs, outputs, executor identity and relevant software/configuration revisions.
- Verification is distinct from execution; a producer's own success flag is not independent verification.
- PASS requires every required assurance condition to be satisfied.
- Missing, malformed, unavailable or unverifiable evidence fails closed (normally ABSTAIN or rejection, not PASS).
- Evidence records identify their provenance and can be independently checked for consistency.
- Human approval remains external wherever professional judgment or legal responsibility is required.

## Non-goals

CAL is not a structural solver, FEM engine, optimization algorithm, mathematical research library, graphical workflow application, generic workflow orchestrator, or a substitute for engineering review. CAL does not promise secure hardware isolation, distributed consensus, WORM storage, immutable cloud storage, or protection against an administrator who can rewrite all evidence and recompute its hashes.

## Module strategy

The minimal core should remain small and dependency-light. Optional capabilities (remote witnesses, external anchors, provider integrations, recovery adapters and transport sidecars) must be separately documented, testable and disableable. Network transports and provider-specific clients must not be required to import or use the core contracts.

## Interface strategy

Public interfaces are versioned. Applications depend on released CAL interfaces, not internal module paths or feature branches. Breaking changes require a new major interface version or a documented compatibility adapter. Tessera's currently pinned historical interface must be preserved until a replacement passes its integration tests.
