# CAL provenance and licensing audit addendum 0.1

**Audit date:** 2026-12-12; integration reconciliation updated 2026-12-15  
**Original audit branch:** `extraction/cal-0.19.0-apache`  
**Merged integration:** PR #28, merge commit `570eb53a159a90c89c702b7e32c77da3da02fca3` on `main`.  
**Disposition:** qualified provenance review; package is integrated but remains unreleased.

## Original confirmed evidence

1. The selected CAL 0.19.0 implementation snapshot is MovingSpace commit `87e64cb7e8f894528a3edb905e3d922a93c4bec6`, tree `38e478ff456100e9fec39c3d769270a4d3b9f94c`. The legacy CAL 0.10.0 compatibility module is sourced from `466d234358b5191636ee3a7625cbd2ec0891e88b`.
2. The initial source/destination comparison recorded 17 of 18 CAL 0.19.0 package modules as byte-identical at the original import point, with the documented `governance.py` compatibility edit. Subsequent hardening changes are enumerated in `EXTRACTION_PROVENANCE_0_19_0.md`; the original 17/18 statement must not be interpreted as a claim about the current integration blob set.
3. The selected source commit and sampled compatibility-source commit identify the repository owner as Git author and committer. The owner's no-other-contributors statement is recorded in `OWNERSHIP_AND_LICENSING_GATE.md`. This is self-attestation, not an independent authorship or legal audit.
4. The historical MovingSpace source snapshot has no root LICENSE, NOTICE or COPYING file; its package metadata used a pending/proprietary licence placeholder. Apache-2.0 in this destination relies on the owner's separate approval and applies only to CAL-owned work. It does not relicense third-party material.
5. The initial source-tree/import inspection found no vendored third-party Python package and identified `cryptography>=42` as the direct runtime dependency. This was a static inspection, not exhaustive source-history or embedded-content review.
6. Earlier GitHub Actions run [#49017781915](https://github.com/Mujshanan/CAL/actions/runs/49017781915) passed on the prior extraction code/CI head `bf00cd9e91bbc6473329845a3f60dca44b1b4095`, including Python 3.11/3.12, wheel build/install, tests, Ruff, SBOM generation/upload and the then-pinned Tessera compatibility job. This run does not validate the new mainline integration commit.
7. The earlier CycloneDX 1.6 SBOM artifacts describe the installed environments and tool-reported licence metadata. They do not constitute independent licence verification or a hash-locked dependency environment.

## Integration reconciliation — 2026-12-15

The mainline integration was constructed from CAL default-branch commit `06ef1c6b3f8014be2b61e039259d3fec9705694c`, with 66 inventoried files added from the extraction branch by Git blob identity. PR #28 merged the resulting current-mainline candidate as `570eb53a159a90c89c702b7e32c77da3da02fca3`. The existing CAL-ML-OPT-002 subproject and its CI remain on the candidate because the new tree was based on current main. The mainline README and reconciliation register are retained and updated rather than replaced with the older extraction README.

The candidate includes the post-snapshot changes listed in `EXTRACTION_PROVENANCE_0_19_0.md`: bounded anchor and provider HTTP responses, finite positive anchor/provider timeouts, stricter execution/evidence contract validation, validated authorization-history restoration, the sidecar adapter update, and SBC-01 typed sensitivity-evidence applicability contract.

The CAL CI compatibility job now pins Tessera main at `ec0c325eadd190c8de75ca355083efd720aea121`, which includes merged Tessera PRs #70–#73 and the updated repository status. The pinned commit's `tests/test_cal_structural_integration.py` exists. Tessera CI run [#49640969241](https://github.com/Mujshanan/Tessera/actions/runs/49640969241) passed its Python tests on that commit.

PR-head workflow [#49642830163](https://github.com/Mujshanan/CAL/actions/runs/49642830163) passed on the final PR head before merge: Python 3.11/3.12 tests, wheel build/install, Ruff, SBOM generation/upload and the pinned Tessera sidecar integration job. Post-merge main CI run [#49643066831](https://github.com/Mujshanan/CAL/actions/runs/49643066831) completed successfully on merge commit `570eb53a159a90c89c702b7e32c77da3da02fca3`.

## Findings requiring follow-up

- The 19 historical CAL design documents, fixtures, diagrams and generated assets are excluded. They have not been individually reviewed for third-party text, copied snippets, attribution or licensing. Do not import them without item-level review.
- The full source and documentation history has not been independently audited. The source-to-destination blob manifest gives file-level traceability for the inventoried package and records later destination changes, but does not establish a complete rights review of every historical contribution or development artifact.
- `requirements/ci-constraints.txt` is a tested CI dependency-resolution snapshot, not a hash-locked, cross-platform release lockfile.
- No independent legal review or deployment-specific operational security review has been completed.
- The package distribution name remains `cal-certified-automation-loop` while the repository identity is Certified Assurance Layer. Resolve this before the first public package release; do not silently rename an already published distribution.
- The Python package is the extracted CAL core in this candidate. The Rust code in CAL-ML-OPT-002 is a separate benchmark implementation, not a Rust rewrite of the CAL core.

## Release disposition

- **Package provenance:** documented at file level, including post-snapshot modifications.
- **Ownership/licence basis:** owner-attested for CAL-owned work; not independently verified.
- **Third-party source/content clearance:** incomplete for historical docs, fixtures, generated assets and full source history.
- **CI supply-chain pinning:** GitHub Actions and the current Tessera compatibility revision are pinned to immutable SHAs.
- **Dependency reproducibility:** CI constraints and SBOMs exist; a hash-locked release environment remains incomplete.
- **Production security review:** not completed.
- **Release approval:** not granted.

PR #28 is merged. Keep the package unreleased until the remaining ownership/provenance, naming, hash-locked dependency, independent operational-security and production threat-model gates are resolved. Do not tag, publish or describe this candidate as production-certified.


## Mainline feature integrations — 2026-12-15

- PR #29 merged revision-bound engineering evidence contracts at `efc2d01ac55ca916d7ac5b30ca1aa51696732ef3`. CI run #49646356155 passed Python 3.11/3.12 tests, wheel/SBOM, lint and Tessera sidecar compatibility.
- PR #30 merged the Tessera graph assurance envelope at `74126f5e71f67c875535c9495b96032aeb86af10`. Final CI run #49647432337 passed after two validation fixes: immutable mapping/list representations are normalized before canonical hashing, and the tests compare against a JSON-compatible source snapshot.
- PR #31 merged the bounded agent execution runtime at `180fdc2d1348afd0d236b5ee1fd40a5dac5aff04`. CI run #49647643385 passed Python 3.11/3.12, wheel/SBOM, lint and Tessera sidecar compatibility. The runtime now reuses CAL's canonical Verdict and hashing functions rather than defining a parallel verdict identity.
- Post-merge main-branch CI also completed successfully for the three merge commits: #49646532545/#49646656572 for PR #29, #49647576976/#49647606711 for PR #30, and #49647882577 for PR #31.

The three integrations are software contracts and policy helpers. They do not independently authenticate verifier identities, validate engineering assumptions, prove FEM correctness, certify structural safety or confer EoR approval. The full Tessera graph admit/execute/verify vertical slice remains unimplemented.
