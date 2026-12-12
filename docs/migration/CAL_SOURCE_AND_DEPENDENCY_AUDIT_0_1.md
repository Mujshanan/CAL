# CAL Historical Source and Third-Party Audit 0.1

**Audit date:** 2026-12-09  
**Destination:** Mujshanan/CAL  
**Audited source:** Mujshanan/MovingSpace  
**Selected candidate snapshot:** `87e64cb7e8f894528a3edb905e3d922a93c4bec6` (historical CAL 0.19.0)  
**Source tree SHA:** `38e478ff456100e9fec39c3d769270a4d3b9f94c`  
**Audit status:** source inventory and direct-dependency review completed; legal provenance review remains qualified by the limitations below.

## 1. Snapshot selection

Select CAL 0.19.0 at commit `87e64cb7e8f894528a3edb905e3d922a93c4bec6` as the canonical implementation candidate for extraction.

Reasons:
- It is the latest complete CAL implementation snapshot identified in the audit.
- The source repository recorded passing Python 3.11 and 3.12 CI for this baseline.
- It contains the expanded execution, evidence, artifact, runtime, authorization, ledger, witness, policy, and recovery implementation.
- It includes the CAL-owned test suite for those modules.
- It is a coherent immutable commit, rather than a collection of unmerged branch heads.

This is a source-selection decision, not a claim that the extracted destination package has passed its own tests.

## 2. Exact source inventory

The recursive Git tree for the selected commit was not truncated.

- CAL package files: 18
- CAL package source bytes: 268,633
- CAL-related test files: 17
- CAL design documents: 19
- Root LICENSE / NOTICE / COPYING files: none found

### Package file inventory and Git blob identities

| Source path | Blob SHA | Bytes |
|---|---|---:|
| src/cal/__init__.py | 6f3a7ec6e1641e320892bc5beb7625539bd97e83 | 4,836 |
| src/cal/anchor_service.py | 3d88b66f8b6d84efa8df87db98c4a3a2b2e28c94 | 26,685 |
| src/cal/anchoring.py | 190d525d2fd2961d38514c67dd57225fb69b2de2 | 19,118 |
| src/cal/attestation.py | 02a456660cf1ad663fc641ef93a15b57fdc022aa | 4,148 |
| src/cal/contracts.py | 31a6e784e38937a59e11521d2b383506ddbc50f0 | 3,148 |
| src/cal/engine.py | addeb8b362222b06eb949407731583f6011bae10 | 19,323 |
| src/cal/governance.py | 8cb56ebafaf89ca61dfb8449109c933257983a9a | 7,989 |
| src/cal/ledger.py | 692176f0efd7dc2131b94921ef65cd9fa6f07241 | 30,283 |
| src/cal/lifecycle.py | e364ab5ce5c48d9e22c7e2927397e0b68c378abe | 7,940 |
| src/cal/multi_anchor.py | 46dff781a801cd4f0f0a7929b1be794b1ead24f8 | 18,348 |
| src/cal/policy_store.py | b4470883961d407af157e7adfc84c72124458ff5 | 32,348 |
| src/cal/provider_backup.py | c3833dfb3c587e1f694837f1d3fbc9dcb1572bf3 | 14,221 |
| src/cal/provider_policy.py | 4dfd0aef91a9baf24a667172c40a993f7cd76175 | 15,645 |
| src/cal/provider_service.py | 85be904143585720f7f65560a25210cbc9285b31 | 20,203 |
| src/cal/runtime.py | b937cb30f761ed900a5e025cb05d1634df6edb53 | 5,954 |
| src/cal/supervisor.py | 8a2e7b2f1569c1cef559f0712051f824631a3a41 | 16,502 |
| src/cal/witness_policy.py | b2acdfcb06b19ea6e5681ceef60f1d201ff55ff2 | 9,744 |
| src/cal/witnessing.py | 0078b3015ca1fd0e1c4bd33d451f07436fa75cbc | 12,198 |

### CAL test inventory

- tests/test_cal_anchor_service.py
- tests/test_cal_anchoring.py
- tests/test_cal_core.py
- tests/test_cal_execution_evidence.py
- tests/test_cal_governance.py
- tests/test_cal_governance_ledger.py
- tests/test_cal_ledger.py
- tests/test_cal_lifecycle.py
- tests/test_cal_multi_anchor.py
- tests/test_cal_policy_store.py
- tests/test_cal_provider_backup.py
- tests/test_cal_provider_policy.py
- tests/test_cal_provider_service.py
- tests/test_cal_supervised_engine.py
- tests/test_cal_supervisor.py
- tests/test_cal_witness_policy.py
- tests/test_cal_witnessing.py

The tests are CAL-specific. MovingSpace numerical/PEDAT benchmarks and Lean formalization are not part of this inventory and must not be copied into CAL.

## 3. Third-party code and licence review

The recursive source tree contains no root licence/notice file and no separately named vendor or third-party source directory. The inspected CAL Python modules contain ordinary imports from the Python standard library, imports between CAL modules, and the declared cryptography dependency. No vendored third-party Python package was identified in this inventory and import review.

This is a static source-tree and import review, not a legal opinion or exhaustive provenance proof. Before public release, inspect the complete source and documentation history for copied snippets, embedded fixtures, external text, and generated assets. Preserve all applicable notices if any are found.

The historical source metadata described the package licence as pending/proprietary. It is not the licence for the new CAL destination. The owner has separately approved Apache-2.0 for owner-authored CAL work in the destination repository.

## 4. Dependency inventory

### Runtime

| Dependency | Historical declaration | Purpose / use | Licence review |
|---|---|---|---|
| cryptography | cryptography>=42 | Ed25519 signing and signature verification | Upstream permits Apache-2.0 OR BSD-3-Clause; compatible with use alongside CAL's Apache-2.0 distribution. Preserve upstream notices when redistributing its code; CAL does not vendor it. |

All other imports observed in the 18 CAL package files are Python standard-library modules or relative imports from CAL.

### Development and build

| Dependency | Declaration / source | Scope |
|---|---|---|
| setuptools | build-system >=77 (current destination `pyproject.toml`) | Build tooling |
| wheel | build-system | Build tooling |
| pytest | dev extra >=8 | Tests |
| ruff | dev extra >=0.6 | Lint |
| actions/checkout@v4 | historical CI workflow | CI only |
| actions/setup-python@v5 | historical CI workflow | CI only |

The GitHub Actions are workflow dependencies, not Python runtime dependencies. For hardened CI, pin actions to reviewed immutable commit SHAs in a later CI-hardening change.

## 5. Compatibility finding: Tessera

The historical CAL 0.10.0 source at commit `466d234358b5191636ee3a7625cbd2ec0891e88b` contains `src/cal/external_assurance.py` and `tests/test_cal_external_assurance.py`.

The 0.19.0 snapshot does not contain `cal.external_assurance`. The destination extraction branch therefore retains the 0.10.0 module as a separate compatibility surface. A defensive `AuthorizationService.grants` property was added to satisfy the existing adapter's public interface. The direct CAL protocol regression and the current Tessera integration test suite pass against the CAL PR head. Tessera's dependency pin remains unchanged; these tests validate the proposed branch without changing Tessera.

The 0.10.0 baseline contains 10 CAL package files and 9 CAL-related test files. The 0.19.0 baseline contains 18 package files and 17 CAL-related test files.

## 6. Extraction boundary

Include from the selected 0.19.0 snapshot:
- the 18 files under `src/cal/`;
- the 17 listed CAL tests;
- CAL-specific documentation after reviewing it for external material and correcting repository-specific references;
- the CAL test workflow after hardening action pinning and checking branch triggers.

Exclude:
- MovingSpace benchmarks and results;
- MovingSpace Lean files and toolchain;
- MovingSpace-specific package metadata and unrelated project README content;
- non-CAL tests, data, and research artifacts;
- any external material whose licence or provenance cannot be established.

## 7. Migration procedure

1. Preserve this source commit SHA and every source blob SHA in the migration record.
2. Import CAL-owned package and test files from this exact snapshot without editing their contents during the initial import.
3. Add clear source provenance to the migration commit and retain a source-to-destination path/hash manifest.
4. Update destination packaging metadata for the new package name, Apache-2.0, and headless Python positioning.
5. Run the imported tests in the destination repository on Python 3.11 and 3.12; do not treat historical CI as destination validation.
6. Reconcile the 0.10.0 external-assurance API in a separate compatibility change.
7. Only then consider changing Tessera's dependency pin.

## 8. Known limitations and release gates

- No independent legal audit has been performed.
- No dependency lock has been generated. CI run #78 generated and uploaded CycloneDX 1.6 runtime SBOMs for Python 3.11 and 3.12; both artifacts were downloaded and inspected. They record CAL 0.19.0 as Apache-2.0 and enumerate the installed runtime environment, including cryptography and its transitive dependencies. SBOM metadata is tool-reported declared licensing, not independent legal verification. The Python 3.11 environment also lists setuptools; both include pip bootstrap tooling. These SBOMs do not pin a reproducible dependency resolution.
- Destination wheel build/install, tests, and Ruff pass on Python 3.11 and 3.12 for current PR-head CI run [#74](https://github.com/Mujshanan/CAL/actions/runs/48325416910), including the Tessera sidecar compatibility job.
- The legacy 0.10.0 sidecar module is retained and its current Tessera integration suite passes against the CAL PR head. This is a compatibility test, not a downstream dependency migration.
- Optional network/witness services should remain optional capabilities; the minimal import path should be reviewed for unnecessary eager imports and dependency loading.
- Hash chains and signatures provide integrity and attribution properties within their threat model; they do not by themselves prove domain correctness or guarantee immutable storage.

**Decision:** CAL 0.19.0 remains the selected extraction candidate. The destination branch has passed its current package, test, lint, and Tessera sidecar CI checks. The provenance, licensing, API inventory, SBOM, threat-model, and release gates above remain applicable.
