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

## Initial historical source review

The CAL 0.19.0 candidate at MovingSpace commit 87e64cb7e8f894528a3edb905e3d922a93c4bec6 was inventoried. The static package/import scan identified one declared runtime dependency, cryptography, and no vendored third-party package. The upstream cryptography project makes its software available under Apache-2.0 OR BSD-3-Clause. The source snapshot contains no root LICENSE/NOTICE/COPYING file and its package metadata records the historical licence as pending.

The initial scan is not a full legal/provenance audit. Review of documentation, fixtures, generated assets and historical source changes remains open. Keep upstream dependency notices and do not import material with unclear provenance.

Detailed findings are in docs/migration/CAL_SOURCE_AND_DEPENDENCY_AUDIT_0_1.md.

## Extraction gate

- [x] Owner states there are no other contributors to the historical CAL work.
- [x] Owner approves Apache-2.0 for CAL-owned work.
- [x] Destination LICENSE and package metadata declare Apache-2.0.
- [x] Initial 0.19.0 source inventory and direct dependency scan recorded.
- [ ] Full provenance review of docs, fixtures, generated assets and historical source completed.
- [ ] Import selected implementation with source-to-destination provenance.
- [ ] Validate destination package and test suite before release.

No historical implementation code has yet been copied into this destination repository.
