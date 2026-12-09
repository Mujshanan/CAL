# CAL Source-to-Destination Path Manifest 0.1

**Source snapshot:** `Mujshanan/MovingSpace@87e64cb7e8f894528a3edb905e3d922a93c4bec6`  
**Destination:** `Mujshanan/CAL`  
**Status:** prepared mapping only; no historical implementation files copied.

## 1. Python package mapping

| Source path | Destination path | Treatment |
|---|---|---|
| `src/cal/__init__.py` | `src/cal/__init__.py` | Import selected 0.19.0 snapshot unchanged initially |
| `src/cal/anchor_service.py` | `src/cal/anchor_service.py` | Same |
| `src/cal/anchoring.py` | `src/cal/anchoring.py` | Same |
| `src/cal/attestation.py` | `src/cal/attestation.py` | Same |
| `src/cal/contracts.py` | `src/cal/contracts.py` | Same |
| `src/cal/engine.py` | `src/cal/engine.py` | Same |
| `src/cal/governance.py` | `src/cal/governance.py` | Same |
| `src/cal/ledger.py` | `src/cal/ledger.py` | Same |
| `src/cal/lifecycle.py` | `src/cal/lifecycle.py` | Same |
| `src/cal/multi_anchor.py` | `src/cal/multi_anchor.py` | Same |
| `src/cal/policy_store.py` | `src/cal/policy_store.py` | Same |
| `src/cal/provider_backup.py` | `src/cal/provider_backup.py` | Same |
| `src/cal/provider_policy.py` | `src/cal/provider_policy.py` | Same |
| `src/cal/provider_service.py` | `src/cal/provider_service.py` | Same |
| `src/cal/runtime.py` | `src/cal/runtime.py` | Same |
| `src/cal/supervisor.py` | `src/cal/supervisor.py` | Same |
| `src/cal/witness_policy.py` | `src/cal/witness_policy.py` | Same |
| `src/cal/witnessing.py` | `src/cal/witnessing.py` | Same |

The exact source blob SHA and byte count for each package file are recorded in [CAL_SOURCE_AND_DEPENDENCY_AUDIT_0_1.md](CAL_SOURCE_AND_DEPENDENCY_AUDIT_0_1.md). Destination blob SHA values will be recorded only after import.

## 2. Test mapping

| Source path | Destination path | Treatment |
|---|---|---|
| `tests/test_cal_anchor_service.py` | `tests/test_cal_anchor_service.py` | Import with selected package tests |
| `tests/test_cal_anchoring.py` | `tests/test_cal_anchoring.py` | Same |
| `tests/test_cal_core.py` | `tests/test_cal_core.py` | Same |
| `tests/test_cal_execution_evidence.py` | `tests/test_cal_execution_evidence.py` | Same |
| `tests/test_cal_governance.py` | `tests/test_cal_governance.py` | Same |
| `tests/test_cal_governance_ledger.py` | `tests/test_cal_governance_ledger.py` | Same |
| `tests/test_cal_ledger.py` | `tests/test_cal_ledger.py` | Same |
| `tests/test_cal_lifecycle.py` | `tests/test_cal_lifecycle.py` | Same |
| `tests/test_cal_multi_anchor.py` | `tests/test_cal_multi_anchor.py` | Same |
| `tests/test_cal_policy_store.py` | `tests/test_cal_policy_store.py` | Same |
| `tests/test_cal_provider_backup.py` | `tests/test_cal_provider_backup.py` | Same |
| `tests/test_cal_provider_policy.py` | `tests/test_cal_provider_policy.py` | Same |
| `tests/test_cal_provider_service.py` | `tests/test_cal_provider_service.py` | Same |
| `tests/test_cal_supervised_engine.py` | `tests/test_cal_supervised_engine.py` | Same |
| `tests/test_cal_supervisor.py` | `tests/test_cal_supervisor.py` | Same |
| `tests/test_cal_witness_policy.py` | `tests/test_cal_witness_policy.py` | Same |
| `tests/test_cal_witnessing.py` | `tests/test_cal_witnessing.py` | Same |

The legacy 0.10.0 sidecar regression suite is intentionally separate: `tests/test_cal_external_assurance.py` will be added alongside the compatibility module after its API restoration is implemented and reviewed. It is not part of the 17-test 0.19.0 source inventory.

## 3. Explicit exclusions

Do not import:
- MovingSpace package code outside `src/cal/`;
- MovingSpace research, PEDAT, numerical benchmarks, Lean files or toolchain;
- Tessera code or structural-engineering-specific adapters;
- historical repository-level `pyproject.toml`, README, CI workflow, or unrelated test files without a separate destination-specific review;
- any design document, fixture, image, diagram or generated asset until its provenance and destination relevance have been checked.

## 4. Import controls

1. Copy the selected package and test files from the immutable source commit, not from a moving branch.
2. Preserve source bytes in the initial import; do not mix compatibility edits into the extraction commit.
3. Record source commit, source tree SHA, source path, source blob SHA, destination path and destination blob SHA for every imported file.
4. Keep destination packaging metadata, licence, README and CI owned by the CAL repository; do not overwrite them with MovingSpace metadata.
5. Keep the 0.10.0 compatibility adapter in a separate commit after the 0.19.0 import.
6. Run the destination test matrix after import. A successful historical source run is not destination validation.

## 5. Release-blocking review

The 19 historical CAL design documents have not yet been individually reviewed for third-party text, diagrams, excerpts, generated assets or attribution. This manifest therefore excludes them from the first source import. They may be selected individually after review; do not bulk-copy the docs directory.

**Current result:** path mapping is prepared for 18 package files and 17 tests. Implementation transfer has not begun.
