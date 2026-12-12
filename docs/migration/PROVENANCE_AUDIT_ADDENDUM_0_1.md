# CAL provenance and licensing audit addendum 0.1

**Audit date:** 2026-12-12  
**Repository / branch:** `Mujshanan/CAL`, `extraction/cal-0.19.0-apache`  
**Audited head:** `8d5ecbd137146ba14dc2f38f1b003473ce9cb331`  
**Decision:** qualified provenance review; keep PR #2 draft and unmerged.

## Confirmed evidence

1. The selected CAL 0.19.0 implementation snapshot is MovingSpace commit `87e64cb7e8f894528a3edb905e3d922a93c4bec6`, tree `38e478ff456100e9fec39c3d769270a4d3b9f94c`. The legacy CAL 0.10.0 compatibility module is sourced from `466d234358b5191636ee3a7625cbd2ec0891e88b`.
2. The extraction provenance table records matching source/destination Git blob IDs for 17 of 18 CAL 0.19.0 modules, the legacy sidecar module, and its historical regression test. The sole 0.19.0 module divergence is `governance.py`, whose read-only grants property and validated event restoration are documented compatibility changes.
3. The selected source commit and the sampled compatibility-source commit identify the repository owner as Git author and committer. The owner’s no-other-contributors statement is recorded in `OWNERSHIP_AND_LICENSING_GATE.md`. This is a self-attestation, not an independent authorship or legal audit.
4. The historical MovingSpace source snapshot has no root LICENSE, NOTICE, or COPYING file; its package metadata used a pending/proprietary licence placeholder. Apache-2.0 in this destination therefore relies on the owner’s separate approval and applies only to CAL-owned work. It does not relicense third-party material.
5. The initial source-tree/import inspection found no vendored third-party Python package and identified `cryptography>=42` as the direct runtime dependency. This was a static inspection, not exhaustive source-history or embedded-content review.
6. GitHub Actions run [#78](https://github.com/Mujshanan/CAL/actions/runs/48335595575) passed for Python 3.11 and 3.12, wheel build/install, tests, Ruff, runtime SBOM generation/upload, and the Tessera sidecar compatibility job.
7. Both uploaded CycloneDX 1.6 SBOM artifacts were downloaded and inspected. Both declare CAL 0.19.0 as Apache-2.0 and report cryptography 51.0.1 as Apache-2.0 OR BSD-3-Clause, with cffi and pycparser also present. The Python 3.11 environment additionally lists setuptools. The SBOMs describe the installed environment and tool-reported licence metadata; they do not constitute independent licence verification or a dependency lock.

## Findings requiring follow-up

- The 19 historical CAL design documents, fixtures, diagrams and generated assets are excluded from this extraction. They have not been individually reviewed for third-party text, copied snippets, attribution or licensing. Do not import them without item-level review.
- The full source and documentation history has not been independently audited. The selected source line is 267 commits ahead of and 26 commits behind MovingSpace main, so it is a divergent historical branch line rather than a clean mainline release. The recorded source-to-destination blob manifest gives strong file-level traceability for package code, but does not establish a complete rights review of every historical contribution or development artifact.
- No dependency lock or reproducible dependency-resolution policy exists yet. The SBOM artifacts do not replace one.
- CI actions use mutable major-version tags (`actions/checkout@v4`, `actions/setup-python@v5`, `actions/upload-artifact@v4`); the Tessera compatibility job checks out `main`. Pin actions and the consumer revision to immutable SHAs in a separate CI-hardening change.
- No independent legal review or deployment-specific operational security review has been completed.

## Release disposition

- **Provenance traceability:** adequate for the inventoried package snapshot, with one documented compatibility edit.
- **Ownership/licence basis:** owner-attested for CAL-owned work; not independently verified.
- **Third-party source/content clearance:** incomplete for historical docs, fixtures, generated assets and full source history.
- **SBOM evidence:** generated, uploaded and inspected for Python 3.11 and 3.12.
- **Reproducibility and CI supply-chain hardening:** incomplete.
- **Release approval:** not granted.

Keep PR #2 draft. Do not merge, tag, publish, or change Tessera's dependency pin on the basis of this audit alone.


## Follow-on code/API review hardening

After the qualified provenance review, the extraction received a focused contract-boundary and CI supply-chain hardening change:
- `ExecutionResult` and `VerificationResult` now reject untyped status/verdict values and detach JSON-compatible output/evidence mappings at construction.
- `RunRecord` validates result object types and SHA-256 identity fields.
- `AnchorHTTPClient` now caps response reads at 64 KiB and rejects non-finite/non-positive timeouts.
- CI actions are pinned to verified immutable release commit SHAs; Tessera compatibility checks a fixed commit rather than moving `main`; workflow token permissions are restricted to contents read.
- Regression tests cover malformed enum values, caller-mutation isolation, non-JSON output, oversized HTTP responses and invalid timeouts.

These changes are pending CI on the new branch head. They do not complete a full independent code review, dependency locking, legal clearance, or production security assessment.
