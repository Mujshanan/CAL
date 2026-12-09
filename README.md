# CAL — Certified Automation Loop

**Project:** open-source, headless Python verification library  
**Status:** extraction development; destination validation pending  
**Version line:** 0.1 development baseline  
**License:** Apache-2.0

CAL is a domain-independent verification and execution-assurance library. It gives Python applications a consistent way to define requirements, authorize operations, identify executions, evaluate verification evidence, record provenance, and produce explicit outcomes.

CAL is designed to run without a graphical interface. It does not require Rhino, Grasshopper, a desktop application, a cloud service, or a particular engineering solver. Its core should remain lightweight and importable as a normal Python package.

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

This repository is being established as the canonical home for CAL. The current pull request establishes the repository foundation, architecture boundaries, migration inventory, and licensing. The extraction branch contains the CAL 0.19.0 package snapshot, the 0.10.0 external-assurance compatibility module, and the historical CAL test suite. Destination validation remains pending.

- Historical CAL development exists on feature branches in [MovingSpace](https://github.com/Mujshanan/MovingSpace).
- CAL 0.19.0 at commit 87e64cb7e8f894528a3edb905e3d922a93c4bec6 has been selected as the canonical extraction candidate.
- The source inventory and direct dependency review are recorded in [the source and dependency audit](docs/migration/CAL_SOURCE_AND_DEPENDENCY_AUDIT_0_1.md).
- The initial scan found one runtime dependency, cryptography; no vendored third-party package was identified. Full provenance review of documentation and source history remains a release gate.
- Tessera's existing cal.external_assurance integration comes from CAL 0.10.0 and is absent from 0.19.0. It must be reconciled separately; Tessera's current dependency pin remains unchanged.
- The implementation, tests, and design history must be migrated and validated before CAL claims a usable release.
- No production certification or independent correctness guarantee is claimed.

## Repository map

- src/cal/ — Python package.
- tests/ — CAL-owned tests.
- docs/architecture/ — architecture and ownership decisions.
- docs/migration/ — source inventory, provenance, and migration gates.
- .github/workflows/ — continuous integration.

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

Install the development package with pip install -e ".[dev]" and run tests with python -m pytest.

The initial CI checks package import and test infrastructure only. It does not validate the historical CAL implementation, which has not yet been migrated.

## Governance and architecture

- [Architecture and ownership](docs/architecture/BOUNDARIES_0_1.md)
- [Compatibility policy](docs/architecture/COMPATIBILITY_POLICY_0_1.md)
- [Extraction and provenance manifest](docs/migration/EXTRACTION_MANIFEST_0_1.md)
- [Source inventory](docs/migration/CAL_SOURCE_INVENTORY_0_2.md)
- [Source and dependency audit](docs/migration/CAL_SOURCE_AND_DEPENDENCY_AUDIT_0_1.md)
- [Branch lineage audit](docs/migration/CAL_BRANCH_LINEAGE_AUDIT_0_1.md)
- [Ownership and licensing gate](docs/migration/OWNERSHIP_AND_LICENSING_GATE.md)
- [Apache License 2.0](LICENSE)


## Historical implementation import

This development branch imports the CAL 0.19.0 kernel from the MovingSpace
source snapshot documented in
`docs/migration/EXTRACTION_PROVENANCE_0_19_0.md`. It also retains the CAL
0.10.0 `cal.external_assurance` API for downstream compatibility.

The import is a development snapshot, not a release. The historical test suite
is only partially imported at this stage. Do not use this branch as a release
or update downstream dependency pins until destination CI, full test coverage,
and Tessera integration tests pass.

Install the development package with:

```bash
python -m pip install -e ".[dev]"
python -m pytest
ruff check src/cal tests
```
