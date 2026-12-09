# CAL Source-to-Destination Path Manifest 0.1

**Source snapshot:** `Mujshanan/MovingSpace@87e64cb7e8f894528a3edb905e3d922a93c4bec6`  
**Legacy compatibility source:** `Mujshanan/MovingSpace@466d234358b5191636ee3a7625cbd2ec0891e88b`  
**Destination:** `Mujshanan/CAL`  
**Status:** selected implementation and inventoried tests imported on the open extraction PR branch; not merged or released.

## 1. Python package mapping

The 18 CAL 0.19.0 package files under `src/cal/` are present in the destination branch. The source and destination blob IDs are compared in [EXTRACTION_PROVENANCE_0_19_0.md](EXTRACTION_PROVENANCE_0_19_0.md).

The only intentional package-source divergence is `src/cal/governance.py`: the destination adds a read-only `AuthorizationService.grants` property that returns a defensive mapping snapshot. The corresponding regression test is in `tests/test_cal_governance.py`.

The legacy `src/cal/external_assurance.py` module is copied from the 0.10.0 source snapshot and is byte-identical to that source blob. It is retained to support the existing Tessera sidecar API.

## 2. Test mapping

The 17 CAL-related historical test modules inventoried at the 0.19.0 source commit are included in the destination branch:

- `tests/test_cal_anchor_service.py`
- `tests/test_cal_anchoring.py`
- `tests/test_cal_core.py`
- `tests/test_cal_execution_evidence.py`
- `tests/test_cal_governance.py`
- `tests/test_cal_governance_ledger.py`
- `tests/test_cal_ledger.py`
- `tests/test_cal_lifecycle.py`
- `tests/test_cal_multi_anchor.py`
- `tests/test_cal_policy_store.py`
- `tests/test_cal_provider_backup.py`
- `tests/test_cal_provider_policy.py`
- `tests/test_cal_provider_service.py`
- `tests/test_cal_supervised_engine.py`
- `tests/test_cal_supervisor.py`
- `tests/test_cal_witness_policy.py`
- `tests/test_cal_witnessing.py`

The destination imports the original CAL 0.10.0 `tests/test_cal_external_assurance.py` regression suite. It adds `tests/test_cal_tessera_sidecar_compat.py` for direct admission, artifact attestation, result verification, and ledger closure, plus `tests/test_cal_authorization_restore.py` for validated restoration of persisted authorization history. A read-only cross-repository CI job also runs Tessera's current `tests/test_cal_structural_integration.py` against the CAL PR head.

This test inventory is not a claim that every test from every historical CAL branch or development stage has been imported.

## 3. Explicit exclusions

Do not import:
- MovingSpace package code outside `src/cal/`;
- MovingSpace research, PEDAT, numerical benchmarks, Lean files or toolchain;
- Tessera code or structural-engineering-specific adapters;
- historical repository-level MovingSpace package metadata, README, CI workflow, or unrelated test files without a separate destination-specific review;
- any design document, fixture, image, diagram or generated asset until its provenance and destination relevance have been checked.

## 4. Import controls

1. The selected source commits are immutable references for this extraction.
2. Source and destination blob IDs are recorded for the package modules; the legacy sidecar is mapped to its own source commit.
3. Destination packaging metadata, licence, README and CI are destination-specific and are not copied from MovingSpace.
4. The 0.10.0 compatibility module is retained as a separate API surface and tested against the Tessera protocol.
5. Tests are run in the destination package and wheel; historical source CI is not substituted for destination validation.
6. Any further compatibility changes must be documented separately from untouched imported source files.

## 5. Release-blocking review

The 19 historical CAL design documents have not been individually reviewed for third-party text, diagrams, excerpts, generated assets or attribution. They are excluded from this extraction. Review and select them individually before any later import.

**Current result:** 18 CAL 0.19.0 package modules, 17 inventoried historical test modules, one legacy 0.10.0 compatibility module, and the original 0.10.0 sidecar regression suite and two destination regression modules are present on the open extraction PR branch. The PR remains draft and unmerged.
