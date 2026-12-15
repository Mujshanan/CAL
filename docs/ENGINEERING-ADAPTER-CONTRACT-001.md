# CAL Engineering Adapter Evidence Contract 001

**Status:** Initial implementation proposal  
**Contract version:** `cal.engineering-evidence/1`  
**Owner:** CAL  
**Scope:** Evidence exchange and independent verification for engineering workflows

## 1. Boundary

CAL is not an engineering application adapter host and does not execute CAD systems,
mesh generators, finite-element solvers, or AI agents. External adapters produce
revision-bound artifacts and execution metadata. CAL validates the evidence envelope,
checks its identity and provenance, invokes separately registered verifiers, and
records the resulting decision through its existing authorization and evidence
lifecycle.

Ownership is deliberately split:

| System | Owns |
|---|---|
| Tessera | IFC/CAD/BIM/application adapters, workflow orchestration, agent tools and solver dispatch |
| MovingSpace | Optional research formulations, OpenSeesPy integration, benchmark drivers and independent direct-stiffness reference calculations |
| CAL | Canonical evidence contract, registered verifier boundary, revision binding, invalidation/re-admission and PASS/FAIL/ABSTAIN |
| GHRS-SCALE | Downstream margin/slack and horizon policy; it does not replace CAL verification |

The CAL package contains contracts and policy enforcement, not vendor-specific adapters.

## 2. Required evidence envelope

The Python reference contract is `cal.engineering_evidence`. The envelope contains:

- `schema_version`: currently 1.
- `domain`: namespaced domain such as `structural.fem` or `geometry.mesh`.
- `adapter`: adapter ID, immutable version label, operation and determinism declaration.
- `binding`: project, revision, run, model fingerprint, input hash and configuration hash.
- `artifacts`: unique content-addressed artifact roles, SHA-256 and byte size.
- `checks`: independent verifier statements bound to the exact run-binding hash.

Local paths, mutable URLs, credentials, and unbounded arbitrary runtime objects are not part of the evidence identity. Artifact bytes must be measured by the trusted host or verifier; a producer-supplied digest alone is not proof of artifact contents.

## 3. Mandatory trust rules

1. A solver or CAD adapter is an untrusted producer, not a verifier.
2. Every mandatory check is produced by a separately registered verifier.
3. A check is usable only when its binding hash equals the package's exact run-binding hash.
4. Revision, model, input, or configuration changes create a different binding and invalidate old checks.
5. Missing mandatory checks, stale checks, self-certification, malformed evidence, or unavailable independent verification yield ABSTAIN.
6. Verdict precedence is ABSTAIN > FAIL > PASS.
7. CAL does not infer structural correctness from process exit code, solver convergence, adapter status, or a claimed PASS.
8. A PASS is limited to the exact mandatory checks and policy version evaluated. It is not code compliance, design approval, or professional sign-off.

## 4. P0 engineering vertical slice

The first benchmark is a small three-member truss.

| Producer / system | Responsibility | Trust classification |
|---|---|---|
| OpenSeesPy adapter | Production-path analysis and raw outputs | Untrusted producer |
| Direct-stiffness reference | Independently assembled K, f, displacement and reaction checks | Independent verifier candidate |
| IfcOpenShell adapter | IFC4 parsing, entity extraction and model normalization in Tessera | Untrusted producer |
| CAL | Validate run binding, artifact identity, mandatory check completeness and verdict policy | Assurance boundary |

IfcOpenShell belongs in Tessera's ingestion boundary, not as a dependency of CAL. OpenSeesPy and the direct-stiffness implementation belong outside CAL. The first integration should compare normalized engineering model identity, run OpenSeesPy, independently assemble and solve the small reference problem, and submit both result artifacts and verifier statements to CAL.

## 5. Initial mandatory check set

The first structural benchmark should require policy identifiers equivalent to:

- `model_identity`: normalized model and revision match the admitted input.
- `equilibrium`: independent equilibrium/residual check.
- `displacement_parity`: production and independent reference displacement comparison.
- `reaction_parity`: support reaction comparison.
- `artifact_provenance`: model, configuration, solver and output bytes match their declared digests.

The exact numerical tolerances, units, sign conventions, element assumptions and solver settings belong in a separately versioned benchmark policy. They must not be hard-coded as universal CAL rules.

## 6. Adapter conformance requirements

An adapter integration must provide:

- A stable adapter ID and exact version.
- A declared operation and typed input/output schema.
- A deterministic or nondeterministic execution declaration.
- A revision-bound run identity.
- Content-addressed artifacts with measured byte lengths.
- A complete execution receipt, including errors and termination status.
- No ability to mint independent verifier identities or sign its own checks.
- Contract, mutation, replay, stale-revision and adversarial tests.

A failed adapter execution is not evidence of physical infeasibility. An unavailable verifier is not a PASS. An unrecognized format or operation is ABSTAIN.

## 7. Invalidation model

At minimum, invalidate affected checks when any of these change:

- IFC/CAD source bytes or normalized model fingerprint.
- Geometry, connectivity, mesh, section, material or support definitions.
- Loads, combinations, units, coordinate conventions or boundary conditions.
- Solver, element formulation, numerical settings or analysis operation.
- Adapter, verifier, policy, schema or dependency/runtime identity.

The host integration must calculate the dependency graph and request recertification. CAL must not assume that an unchanged filename means unchanged engineering state.

## 8. Non-claims

This contract does not establish correctness of a solver, reference implementation, IFC interpretation, structural model, numerical tolerance, code check, or engineering decision. Hashes establish byte identity, not truth. Independent verifier identity and execution require deployment trust configuration. The contract is an evidence admission boundary, not a substitute for domain-specific engineering verification or human approval.
