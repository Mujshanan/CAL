# CAL — Certified Automation Loop

**Project:** open-source, headless Python verification and execution-assurance library  
**Status:** extraction development; not yet released  
**Package version:** 0.19.0 extraction candidate  
**License:** Apache-2.0

CAL is a domain-independent verification and execution-assurance library. It gives Python applications a consistent way to define requirements, authorize operations, identify executions, evaluate verification evidence, record provenance, and produce explicit outcomes.

CAL is designed to run without a graphical interface. It does not require Rhino, Grasshopper, a desktop application, a cloud service, or a particular engineering solver. Its core is a normal Python package.

## What CAL is — and is not

- **Is:** a reusable verification kernel for Python applications and automated workflows.
- **Is:** independent of the system that performs the underlying computation.
- **Is:** responsible for assurance contracts, verification protocol, evidence integrity, provenance, and execution records.
- **Is not:** a structural solver, FEM engine, optimization package, or engineering design application.
- **Is not:** a graphical workflow builder or a replacement for professional engineering judgment.
- **Does not claim:** that internally consistent evidence proves that the underlying model or result is physically correct.

## Intended integrations

- **Tessera** owns structural engineering workflows, structural models, solver dispatch, code checks, and engineering acceptance.
- **MovingSpace** owns numerical research, moving approximation spaces, PEDAT, sensitivity estimators, mathematical benchmarks, and formal proofs.
- **CAL** provides the shared, domain-independent verification and evidence layer.

Other Python applications should be able to use CAL without depending on Tessera or MovingSpace. Solver-specific and domain-specific integrations belong in adapters or separate packages, not in the CAL core.

## Current state

The standalone repository contains the selected CAL 0.19.0 source snapshot, the CAL 0.10.0 external-assurance compatibility module, the inventoried CAL test modules, and destination-specific packaging and CI.

- The 0.19.0 implementation source is imported from MovingSpace commit `87e64cb7e8f894528a3edb905e3d922a93c4bec6`.
- The compatibility module is imported from MovingSpace commit `466d234358b5191636ee3a7625cbd2ec0891e88b`.
- File-level source and destination blob identities are recorded in [the extraction provenance](docs/migration/EXTRACTION_PROVENANCE_0_19_0.md).
- The selected source inventory and dependency review are recorded in [the source and dependency audit](docs/migration/CAL_SOURCE_AND_DEPENDENCY_AUDIT_0_1.md).
- Latest full CI run [#49017781915](https://github.com/Mujshanan/CAL/actions/runs/49017781915) passed on Python 3.11 and 3.12, including wheel build/install, tests, Ruff, CycloneDX runtime SBOM generation/upload, and the read-only Tessera sidecar integration job. It also validates the pinned GitHub Actions, pinned Tessera revision, and CI dependency constraints snapshot. The tested head was `bf00cd9e91bbc6473329845a3f60dca44b1b4095`; subsequent changes are documentation-only.
- The 17 inventoried CAL 0.19.0 test modules and the original CAL 0.10.0 sidecar regression suite are included, alongside destination compatibility and authorization-restoration tests. This is not a claim that every test or development artifact from every historical branch has been migrated.
- Tessera's dependency pin has not been changed. Its integration is tested against the CAL PR branch only.
- This branch is an extraction candidate, not a published release or production certification.

## Repository map

- `src/cal/` — Python package.
- `tests/` — CAL-owned tests and compatibility regression tests.
- `docs/architecture/` — architecture and ownership decisions.
- `docs/migration/` — source inventory, provenance, and migration gates.
- `.github/workflows/` — continuous integration.

## Design principles

1. Keep the core headless, Python-first, solver-independent, and dependency-light.
2. Keep domain-specific correctness checks in the owning application or verifier adapter.
3. Separate execution from verification; a producer's success flag is not independent verification.
4. Fail closed: missing, malformed, or insufficient evidence must never produce PASS.
5. Bind decisions to explicit requirements, versions, identities, and content-addressed evidence.
6. Preserve human authority for consequential engineering and operational approval.
7. Make trust limitations explicit: hashes and hash chains are tamper-evident mechanisms, not proof of correctness, WORM storage, or protection against privileged rewriting.
8. Keep optional network, remote-witness, and recovery capabilities separate.

## Development

Python 3.11+.

Install the development package and run the tests:

```bash
python -m pip install -e ".[dev]"
python -m pytest
ruff check src/cal tests
```

The CI matrix also builds a wheel, installs that wheel, and tests the installed distribution on Python 3.11 and 3.12. Passing CI is not a claim of production readiness or independent correctness certification.

## Governance and architecture

- [Candidate public API inventory](docs/API_REFERENCE_0_1.md)
- [Security model and threat boundaries](docs/SECURITY_MODEL_0_1.md)
- [Architecture and ownership](docs/architecture/BOUNDARIES_0_1.md)
- [Compatibility policy](docs/architecture/COMPATIBILITY_POLICY_0_1.md)
- [Extraction and provenance manifest](docs/migration/EXTRACTION_MANIFEST_0_1.md)
- [Source inventory](docs/migration/CAL_SOURCE_INVENTORY_0_2.md)
- [Source and dependency audit](docs/migration/CAL_SOURCE_AND_DEPENDENCY_AUDIT_0_1.md)
- [Branch lineage audit](docs/migration/CAL_BRANCH_LINEAGE_AUDIT_0_1.md)
- [Ownership and licensing gate](docs/migration/OWNERSHIP_AND_LICENSING_GATE.md)
- [Apache License 2.0](LICENSE)

## Historical implementation import

The imported source is a snapshot, not a history-preserving subtree migration. The historical test inventory has been imported selectively; the complete history and all historical design documents have not been migrated. See the provenance and ownership gates before considering a release.


## Agent execution contract v1

The `cal.agent_execution` module adds a bounded runtime policy layer to the
existing CAL 0.19.0 kernel. It enforces:
- explicit agent role/operation allow-lists;
- immutable run, template, preset, threshold, and budget configuration;
- split/probe/local resource accounting;
- at most one retry for transient I/O, runner timeout, or malformed proposer output;
- no retry for deterministic engineering errors or terminal FAIL/ABSTAIN;
- finite-value validation and deterministic worst-case enclosure checks;
- ABSTAIN > FAIL > PASS aggregation;
- pre-stamp invariants, canonical SHA-256 manifest binding, and a separate quarantine record for malformed inputs;
- ABSTAIN/FAIL retraining isolation; and
- separate computational artifact status and EoR professional approval.

### Artifact-status precedence

The source contract's statements that every SHADOW row is `SHADOW_ONLY` and
every ABSTAIN/FAIL row is `DRAFT_UNVERIFIED` conflict for a single status field.
The runtime gives the mode-specific rule precedence:
- `shadow`: every artifact is `SHADOW_ONLY`; verdict and reason codes still route to triage.
- `certified_pilot`: ABSTAIN/FAIL are `DRAFT_UNVERIFIED`; only an approved-template
  PASS with a well-formed evidence digest may become `CERTIFIED`.

`CERTIFIED` means computational compliance with the pinned gate and recorded evidence.
It is not EoR approval, site approval, or permission to issue controlled documents.
The professional approval state remains independently `PENDING`, `APPROVED`, or
`REJECTED`.

The runtime binds canonical payloads with SHA-256. It does not authenticate agent
identities, independently prove solver correctness, validate the engineering adequacy
of enclosure bounds, or replace the EoR. Those responsibilities remain with host
identity services, independent verifiers, GHRS–SCALE's validated mathematical
contracts, and the EoR.
