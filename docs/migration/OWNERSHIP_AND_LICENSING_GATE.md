# CAL Ownership and Licensing Gate

**Recorded:** 2026-12-09  
**Repository:** Mujshanan/CAL

## Contributor ownership statement

The repository owner has stated in this project conversation that no one else contributed to the CAL code, tests, or documentation in the historical MovingSpace development.

This is recorded as the owner's self-attestation for the extraction workflow. It is not an independent legal audit and does not establish ownership of third-party dependencies, copied snippets, generated assets, or materials originating outside the owner's work.

## Licence decision

**Approved by the repository owner: Apache License 2.0.**

- The complete licence text is in the repository-root LICENSE file.
- Package metadata declares the SPDX identifier Apache-2.0.
- The licence is intended to apply to CAL-owned code and documentation in this repository.
- Third-party materials retain their own applicable licence terms and notices.

This records the owner's licence selection. It is not legal advice or a substitute for checking the provenance and licence compatibility of imported material.

## Historical source and extraction review

The selected CAL 0.19.0 source snapshot is MovingSpace commit
`87e64cb7e8f894528a3edb905e3d922a93c4bec6`. The package inventory identified
18 CAL modules and 17 CAL-related test modules. The destination branch imports
those modules and tests, adds the legacy CAL 0.10.0 sidecar compatibility
module and its original regression suite, and includes destination-specific Tessera
protocol and authorization-restoration regression tests.

The source and destination blob comparison for the 18 package modules and
legacy sidecar is recorded in
`docs/migration/EXTRACTION_PROVENANCE_0_19_0.md`. The initial static import
scan found one runtime dependency, cryptography, and no vendored third-party
Python package.

The review remains qualified: historical design documents, fixtures,
generated assets, and the complete source/documentation history have not
received an independent legal/provenance audit. Preserve upstream dependency
notices and do not import material with unclear provenance.

## Extraction gate

- [x] Owner states there are no other contributors to the historical CAL work.
- [x] Owner approves Apache-2.0 for CAL-owned work.
- [x] Destination LICENSE and package metadata declare Apache-2.0.
- [x] Initial 0.19.0 source inventory and direct dependency scan recorded.
- [x] Selected CAL package and test files imported into the destination branch.
- [x] Source/destination blob comparison recorded for all 18 package modules and the legacy sidecar.
- [x] Destination wheel build/install, tests, and lint pass on Python 3.11 and 3.12.
- [x] Current Tessera CAL sidecar integration tests passed against the preceding CAL implementation head.
- [x] Fresh CI run #74 passed after importing the original sidecar suite and adding validated authorization-history restoration (Python 3.11/3.12, wheel build/install, tests, Ruff, and Tessera sidecar integration).
- [ ] Full provenance review of historical docs, fixtures, generated assets, and source history completed.
- [ ] Independent legal review completed (not required for technical CI; remains an explicit external review limitation).
- [ ] Release notes, supported API inventory, SBOM, and dependency-lock strategy completed.
- [ ] Production threat model and operational security review completed.

A successful CI run is not proof of domain correctness, provider independence,
production readiness, or legal clearance.

## Current decision

The extraction branch has passed the current package, test, lint, and Tessera sidecar CI checks. It is suitable for continued review and integration testing, but it is not approved as a published release. Keep downstream dependency pins
unchanged until a separate consumer migration is reviewed and approved.
