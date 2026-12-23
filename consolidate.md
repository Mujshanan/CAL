# CAL — Repository Consolidation Contract

**Status:** authoritative repository map and consolidation policy  
**Scope:** current `main` repository layout; this document does not authorize a runtime or contract migration.

## Product ownership

CAL owns generic admission, authorization, execution/verification contracts, scoped decisions, evidence integrity, provenance and assurance lifecycle rules. It does not own solver calculations, Tessera workflow orchestration, domain-specific engineering acceptance, geometric research or application UI.

## Consolidated repository map

| Path | Status and ownership | Boundary |
|---|---|---|
| `src/cal/` | Authoritative CAL 0.19.0 Python core | Keep generic; preserve public APIs, evidence formats and Tessera sidecar compatibility. |
| `tests/` | Core regression and compatibility suite | Existing fixtures and assertions are controlled; do not weaken to obtain green CI. |
| `schemas/`, `docs/` | Core schemas, API, security and architecture records | Version serialized contracts independently of package version. |
| `CAL-ML-OPT-002/` | Separate research benchmark with Python and Rust implementations | Its Rust crate is benchmark-scoped, not a Rust CAL core. Preserve benchmark versioning and golden vectors. |
| `cal-verify/` | Separate sparse-solve evidence verifier, Python/Rust implementations, frozen vectors and Lean proof package | Its PASS is limited to its declared certificate contract; no general FEM or engineering correctness claim. |
| `experiments/` | Research-only structural ML reference harness | Not a production service or core runtime dependency. Preserve benchmark scope, seeds, denominators and limitations. |
| `.github/workflows/` | Core CI plus focused subproject workflows | Keep focused jobs; repository-wide CI provides an integrated conformance entry point. |
| `docs/migration/` | Extraction provenance, inventory, ownership and licensing audit | Historical source snapshots and provenance records are immutable unless an auditable amendment is made. |
| `development/` | Canonical roadmap and PR reconciliation register | Avoid parallel, contradictory roadmaps. |

The repository is consolidated as one Git project with distinct subproject boundaries. It is not a monolithic runtime, and the presence of Rust and Lean subprojects does not establish a Rust/Python dual-core architecture.

## External interfaces

- **Tessera:** consumes pinned CAL schemas and compatibility interfaces; it may submit evidence but cannot issue authoritative CAL verdicts. Its dependency pin and source are outside this repository's change scope.
- **MovingSpace:** remains an independent engineering/research implementation and evidence producer; it is not absorbed into CAL.
- **GHRS–SCALE:** supplies domain/formal enclosure contracts; CAL checks submitted evidence against declared obligations without claiming to prove the underlying engineering theorem.
- **Actus:** consumes versioned CAL interfaces for its declared vertical slice; it is not part of this repository.
- **Structural-Certificate-Lifecycle:** remains a research/theory counterpart and has no implicit authority over CAL runtime.

## Non-negotiable consolidation rules

1. Keep `src/cal/` the authoritative core until a separately approved architecture decision and migration plan authorize otherwise.
2. Preserve all public interfaces, serialized evidence, schema versions, frozen vectors, historical compatibility adapters and regression fixtures.
3. Keep producer and verifier implementations independent where the contract requires independence.
4. Bind verdicts to the declared claim, scope, revision, policy, verifier and evidence identity.
5. Missing, stale, malformed, unauthorized, untrusted or unsupported evidence must never produce PASS; preserve the contract-specific FAIL/ABSTAIN distinction.
6. Do not invent a global verdict precedence rule. Precedence is defined only by the specific versioned contract that implements it.
7. Do not move domain-specific engineering logic into the CAL core or introduce dependencies on Tessera or MovingSpace.
8. Do not modify extraction snapshots, provenance manifests, ownership statements or license inventory without a traceable audit amendment.
9. Keep research benchmarks clearly labeled and prevent their dependencies from entering the core package.
10. Treat green CI as evidence for the declared tests only, not as security certification or engineering approval.

## Validation entry points

- `make check`: authoritative core tests, lint and wheel build.
- `make check-all`: core, CAL-ML-OPT-002, CAL-VERIFY and structural ML-004 Python/Rust validation, frozen-vector parity, lint and core wheel build.
- Lean proof validation: `.github/workflows/cal-verify-formal.yml` and the repository-wide `formal-proof` CI job.
- Tessera compatibility: dedicated `tessera-compatibility` CI job against the pinned Tessera revision.

A command is reported as passing only when it actually completes successfully. The exact-head CI run is the authoritative evidence for a committed revision; local inability to run a dependency/toolchain must be reported explicitly.

## Consolidation decisions

CAL remains a standalone source of truth for assurance contracts and runtime. MovingSpace and Actus remain separate. The benchmark, verifier and experiments remain isolated subprojects within this repository. This consolidation reconciles ownership, documentation and validation without rewriting runtime modules or changing contract semantics.
