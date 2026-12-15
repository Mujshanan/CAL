# CAL extraction manifest 0.1

**Status:** CAL 0.19.0 package and inventoried tests imported on the open draft branch `extraction/cal-0.19.0-apache`. CI run #78 passed on head `8d5ecbd137146ba14dc2f38f1b003473ce9cb331`, including both runtime SBOM artifacts and Tessera compatibility. The branch is not merged or released.

## Source repositories

- Destination: [Mujshanan/CAL](https://github.com/Mujshanan/CAL)
- Historical development source: [Mujshanan/MovingSpace](https://github.com/Mujshanan/MovingSpace)
- Current consumer: [Mujshanan/Tessera](https://github.com/Mujshanan/Tessera)

## Canonical source candidate

**Selected:** CAL 0.19.0 at MovingSpace commit `87e64cb7e8f894528a3edb905e3d922a93c4bec6`.

- Recursive Git tree SHA: `38e478ff456100e9fec39c3d769270a4d3b9f94c`.
- 18 CAL Python package files; 17 CAL 0.19.0 historical test files; 19 CAL design documents.
- Source Python package total: 268,633 bytes.
- The destination imports the 18 package modules, 17 inventoried 0.19.0 test modules, and the original 0.10.0 sidecar regression module. It adds two destination-specific regression modules and retains the legacy 0.10.0 sidecar module.
- Source/destination package blob comparisons are recorded in [EXTRACTION_PROVENANCE_0_19_0.md](EXTRACTION_PROVENANCE_0_19_0.md).

## Historical compatibility baseline

| Item | Source reference | Meaning |
|---|---|---|
| CAL 0.10.0 | MovingSpace commit `466d234358b5191636ee3a7625cbd2ec0891e88b` | Historical package revision used by Tessera |
| CAL 0.19.0 | MovingSpace commit `87e64cb7e8f894528a3edb905e3d922a93c4bec6` | Selected implementation candidate |
| CAL-020 design | MovingSpace commit `cc6a2f8456109fc1d3e294c78b744b8ef5dccf57` | External execution admission design; not itself an implementation |
| Tessera integration | Tessera main at audit time | Uses historical CAL 0.10.0 `cal.external_assurance` interface |

The 0.19.0 source snapshot does not contain `cal.external_assurance`. The destination retains the 0.10.0 module and its original regression suite as a separate compatibility surface. A defensive `AuthorizationService.grants` property and validated public `AuthorizationService.restore_events` method support the existing adapter without private-list mutation. Direct protocol, restoration, historical sidecar, and current Tessera integration tests are included. Tessera's dependency pin remains unchanged; this extraction does not modify Tessera.

## Extraction boundary

Included:
- the 18 CAL-owned Python package files from the selected 0.19.0 snapshot;
- the 17 inventoried CAL historical test modules;
- the 0.10.0 `cal.external_assurance` compatibility module;
- one destination compatibility regression test;
- destination-specific packaging, documentation, and CI.

Excluded:
- MovingSpace benchmarks, result data, Lean files and toolchain;
- MovingSpace-specific package metadata and unrelated project README content;
- non-CAL tests, data, and research artifacts;
- historical design documents, fixtures, images, diagrams, or generated assets pending individual provenance review;
- Tessera source and dependency-pin changes.

## Dependency and licence review

- The selected source declares one runtime dependency: `cryptography>=42`.
- Inspected package imports otherwise use Python standard-library modules or CAL modules.
- Development dependencies are pytest and ruff; build requirements are setuptools and wheel.
- The source repository has no root LICENSE/NOTICE/COPYING file and its package metadata says licence decision pending.
- The owner approved Apache-2.0 for owner-authored CAL work in the destination repository.
- The initial source-tree/import scan identified no vendored third-party package. This is not a substitute for full provenance review of docs, fixtures, generated files and source history.
- Preserve upstream dependency notices where required; do not copy third-party code into CAL without a separate licence check.

## Validation

Latest confirmed CI run #78 passed on the current extraction head:
- Python 3.11 and 3.12 tests, wheel build and installation, and Ruff;
- CycloneDX 1.6 runtime SBOM generation and upload for both Python versions;
- read-only cross-repository Tessera CAL sidecar integration tests.

The two SBOM ZIP artifacts were downloaded and inspected. See `PROVENANCE_AUDIT_ADDENDUM_0_1.md` for the qualified provenance findings and remaining release gates.

## Explicit exclusions and protections

- No deletion, renaming or rewriting of MovingSpace branches or pull requests.
- No changes to Tessera's current CAL pin or source.
- No import of domain-specific structural mechanics or MovingSpace research mathematics.
- CAL-owned work in this destination repository is selected for Apache-2.0. This does not override third-party licences.
- Do not claim a usable release until API, provenance, security, packaging, and consumer-integration gates are complete.

## Completion checklist

- [x] Exact 0.19.0 source commit and recursive tree identified.
- [x] CAL-owned package/test file inventory recorded.
- [x] Direct runtime and development dependencies inventoried.
- [x] Initial source-tree/import scan completed; no vendored package identified.
- [x] Owner's contributor statement recorded; Apache-2.0 selected for CAL-owned work.
- [x] Initial CAL 0.10.0-to-0.19.0 API dependency and behavior map documented.
- [x] CAL 0.19.0 package files and 17 inventoried historical test modules imported.
- [x] Legacy 0.10.0 sidecar module and its original regression suite retained.
- [x] Public authorization-history restoration method and regression tests added.
- [x] Source/destination blob comparison recorded for all 18 package modules, the legacy sidecar, and its historical test module.
- [ ] Updated-head CI passes after compatibility hardening and documentation corrections.
- [ ] Full provenance review of historical documentation, fixtures, generated files and source history completed.
- [x] Candidate public API inventory documented; stability review remains open.
- [ ] SBOM, dependency-lock strategy, changelog and release notes completed.
- [x] Initial security model and threat-boundary note documented; deployment-specific threat model and independent operational security review remain open.
- [ ] Release approved explicitly by the repository owner.
