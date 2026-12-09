# CAL extraction manifest 0.1

**Status:** CAL 0.19.0 package and test snapshot imported on `extraction/cal-0.19.0-apache`; destination CI and compatibility validation pending.

## Source repositories

- Destination: [Mujshanan/CAL](https://github.com/Mujshanan/CAL)
- Historical development source: [Mujshanan/MovingSpace](https://github.com/Mujshanan/MovingSpace)
- Current consumer: [Mujshanan/Tessera](https://github.com/Mujshanan/Tessera)

## Canonical source candidate

**Selected:** CAL 0.19.0 at MovingSpace commit `87e64cb7e8f894528a3edb905e3d922a93c4bec6`.

- Recursive Git tree SHA: `38e478ff456100e9fec39c3d769270a4d3b9f94c`.
- 18 CAL Python package files; 17 CAL-specific test files; 19 CAL design documents.
- Source Python package total: 268,633 bytes.
- Source repository CI was recorded as passing on Python 3.11 and 3.12. Destination CI must run independently after import.

The full file/blob inventory, dependency review, and qualifications are in [CAL_SOURCE_AND_DEPENDENCY_AUDIT_0_1.md](CAL_SOURCE_AND_DEPENDENCY_AUDIT_0_1.md).

## Historical compatibility baseline

| Item | Source reference | Meaning |
|---|---|---|
| CAL 0.10.0 | MovingSpace commit `466d234358b5191636ee3a7625cbd2ec0891e88b` | Historical package revision used by Tessera |
| CAL 0.19.0 | MovingSpace commit `87e64cb7e8f894528a3edb905e3d922a93c4bec6` | Selected implementation candidate |
| CAL-020 design | MovingSpace commit `cc6a2f8456109fc1d3e294c78b744b8ef5dccf57` | External execution admission design; not itself an implementation |
| Tessera integration | Tessera main at audit time | Uses historical CAL 0.10.0 `cal.external_assurance` interface |

The 0.19.0 package does not contain `cal.external_assurance`. Do not replace Tessera's current pin until a compatible adapter and end-to-end tests pass. The API comparison and migration gates are recorded in [CAL_COMPATIBILITY_MAP_0_1.md](CAL_COMPATIBILITY_MAP_0_1.md). The sidecar has not yet been ported or executed against 0.19.0.

## Extraction boundary

Include:
- the 18 CAL-owned Python package files from the selected 0.19.0 snapshot;
- the 17 listed CAL tests;
- CAL-specific documentation after checking for third-party material and correcting source-repository references;
- the CAL test workflow after CI hardening.

Exclude:
- MovingSpace benchmarks, result data, Lean files and toolchain;
- MovingSpace-specific package metadata and unrelated project README content;
- non-CAL tests, data, and research artifacts;
- any external material whose provenance or licence cannot be established.

## Dependency and licence review

- The selected source declares one runtime dependency: `cryptography>=42`.
- The inspected package imports otherwise use Python standard-library modules or CAL's own modules.
- Development dependencies are pytest and ruff; build requirements are setuptools and wheel.
- The source repository has no root LICENSE/NOTICE/COPYING file and its package metadata says licence decision pending.
- The owner has approved Apache-2.0 for owner-authored CAL work in the destination repository.
- The initial source-tree/import scan identified no vendored third-party package. This is not a substitute for full provenance review of docs, fixtures, generated files and source history.
- Preserve upstream dependency notices where required; do not copy third-party code into CAL without a separate licence check.

## Migration method

1. Freeze the exact source commit, tree SHA, source paths and blob hashes.
2. Import CAL-owned package and test files from this exact snapshot, initially without source edits.
3. Record source-to-destination path/hash provenance in the migration commit.
4. Update package metadata for CAL's destination name, Apache-2.0 licence and headless Python positioning.
5. Run destination tests on Python 3.11 and 3.12; source CI success is not destination validation.
6. Reconcile CAL 0.10.0's external-assurance interface in a separate compatibility change.
7. Only after independent validation should Tessera and MovingSpace update dependency pins.

## Explicit exclusions and protections

- No deletion, renaming or rewriting of MovingSpace branches or pull requests.
- No changes to Tessera's current CAL pin or integration during extraction foundation.
- No import of domain-specific structural mechanics or MovingSpace research mathematics.
- CAL-owned work in this destination repository is selected for Apache-2.0. This does not override third-party licences.
- Do not claim a usable release until destination tests, packaging, compatibility and provenance gates pass.

## Completion checklist

- [x] Exact 0.19.0 source commit and recursive tree identified.
- [x] CAL-owned package/test file inventory recorded with blob hashes.
- [x] Direct runtime and development dependencies inventoried.
- [x] Initial source-tree/import scan completed; no vendored package identified.
- [x] Owner's contributor statement recorded; Apache-2.0 selected for CAL-owned work.
- [x] Initial CAL 0.10.0-to-0.19.0 API dependency and behavior map documented.
- [ ] Full provenance review of documentation, fixtures, generated files and historical source completed.
- [ ] Draft PR history reconciled without losing unique work.
- [x] CAL 0.19.0 package files and 17 CAL-specific test files imported; source blob hashes retained in Git history and this branch's file metadata.\n- [ ] Full source-to-destination provenance manifest committed.
- [ ] Destination CI passes.
- [ ] Tessera compatibility integration passes.
- [ ] Reproducible package build and install validated.
- [ ] Release and migration notes reviewed.
