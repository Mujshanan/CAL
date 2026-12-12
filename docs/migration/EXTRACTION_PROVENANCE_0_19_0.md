# CAL 0.19.0 extraction provenance

## Source snapshots

The CAL 0.19.0 package source is imported from MovingSpace commit
`87e64cb7e8f894528a3edb905e3d922a93c4bec6` (source tree
`38e478ff456100e9fec39c3d769270a4d3b9f94c`).

The compatibility module `src/cal/external_assurance.py` is imported from
MovingSpace commit `466d234358b5191636ee3a7625cbd2ec0891e88b` to retain the
CAL 0.10.0 external-assurance API used by Tessera.

## Package file blob comparison

The source and destination blob IDs below were fetched from the immutable
source commit and the CAL extraction branch. Matching Git blob IDs mean the
file contents are byte-identical.

| Destination path | Source blob (MovingSpace) | Destination blob (CAL) | Result |
|---|---|---|---|
| `src/cal/__init__.py` | `6f3a7ec6e1641e320892bc5beb7625539bd97e83` | `6f3a7ec6e1641e320892bc5beb7625539bd97e83` | identical |
| `src/cal/anchor_service.py` | `3d88b66f8b6d84efa8df87db98c4a3a2b2e28c94` | `3d88b66f8b6d84efa8df87db98c4a3a2b2e28c94` | identical |
| `src/cal/anchoring.py` | `190d525d2fd2961d38514c67dd57225fb69b2de2` | `190d525d2fd2961d38514c67dd57225fb69b2de2` | identical |
| `src/cal/attestation.py` | `02a456660cf1ad663fc641ef93a15b57fdc022aa` | `02a456660cf1ad663fc641ef93a15b57fdc022aa` | identical |
| `src/cal/contracts.py` | `31a6e784e38937a59e11521d2b383506ddbc50f0` | `31a6e784e38937a59e11521d2b383506ddbc50f0` | identical |
| `src/cal/engine.py` | `addeb8b362222b06eb949407731583f6011bae10` | `addeb8b362222b06eb949407731583f6011bae10` | identical |
| `src/cal/governance.py` | `8cb56ebafaf89ca61dfb8449109c933257983a9a` | `1bf3177502123df93724411372a176917006a77c` | compatibility edit |
| `src/cal/ledger.py` | `692176f0efd7dc2131b94921ef65cd9fa6f07241` | `692176f0efd7dc2131b94921ef65cd9fa6f07241` | identical |
| `src/cal/lifecycle.py` | `e364ab5ce5c48d9e22c7e2927397e0b68c378abe` | `e364ab5ce5c48d9e22c7e2927397e0b68c378abe` | identical |
| `src/cal/multi_anchor.py` | `46dff781a801cd4f0f0a7929b1be794b1ead24f8` | `46dff781a801cd4f0f0a7929b1be794b1ead24f8` | identical |
| `src/cal/policy_store.py` | `b4470883961d407af157e7adfc84c72124458ff5` | `b4470883961d407af157e7adfc84c72124458ff5` | identical |
| `src/cal/provider_backup.py` | `c3833dfb3c587e1f694837f1d3fbc9dcb1572bf3` | `c3833dfb3c587e1f694837f1d3fbc9dcb1572bf3` | identical |
| `src/cal/provider_policy.py` | `4dfd0aef91a9baf24a667172c40a993f7cd76175` | `4dfd0aef91a9baf24a667172c40a993f7cd76175` | identical |
| `src/cal/provider_service.py` | `85be904143585720f7f65560a25210cbc9285b31` | `85be904143585720f7f65560a25210cbc9285b31` | identical |
| `src/cal/runtime.py` | `b937cb30f761ed900a5e025cb05d1634df6edb53` | `b937cb30f761ed900a5e025cb05d1634df6edb53` | identical |
| `src/cal/supervisor.py` | `8a2e7b2f1569c1cef559f0712051f824631a3a41` | `8a2e7b2f1569c1cef559f0712051f824631a3a41` | identical |
| `src/cal/witness_policy.py` | `b2acdfcb06b19ea6e5681ceef60f1d201ff55ff2` | `b2acdfcb06b19ea6e5681ceef60f1d201ff55ff2` | identical |
| `src/cal/witnessing.py` | `0078b3015ca1fd0e1c4bd33d451f07436fa75cbc` | `0078b3015ca1fd0e1c4bd33d451f07436fa75cbc` | identical |

The `governance.py` destination change adds a read-only
`AuthorizationService.grants` property that returns a defensive mapping
snapshot for the existing Tessera adapter. Its regression test is in
`tests/test_cal_governance.py`.

## Legacy compatibility module

| Destination path | Source blob (MovingSpace CAL 0.10.0) | Destination blob (CAL) | Result |
|---|---|---|---|
| `src/cal/external_assurance.py` | `caef8cd7593a34f7bb2655e62c207e426ad7d7ca` | `caef8cd7593a34f7bb2655e62c207e426ad7d7ca` | identical |

The compatibility module is retained as a separate legacy API surface. The original
CAL 0.10.0 regression suite is also imported at
`tests/test_cal_external_assurance.py` (source blob `0d6e3f2ce2b37769d18b9a043526debeebe913e4`; destination blob `0d6e3f2ce2b37769d18b9a043526debeebe913e4`). It covers durable restart, idempotency, trusted-root rejection, single-use admission, and a two-process NDJSON round trip. The destination adds `tests/test_cal_tessera_sidecar_compat.py` and `tests/test_cal_authorization_restore.py`; the current Tessera integration test suite is also run in a read-only cross-repository CI job.

## Scope and limitations

This is a snapshot import, not a history-preserving subtree migration. The
blob comparison covers the 18 CAL 0.19.0 package modules and the one legacy
compatibility module. The 17 inventoried CAL 0.19.0 historical test files and the CAL 0.10.0 external-assurance regression test were imported. The destination also adds a direct sidecar compatibility test and authorization-history restoration tests.
This document does not claim that every historical test, design document,
fixture, or development artifact from all MovingSpace branches has been
migrated or legally reviewed.

MovingSpace and Tessera branches, tags, and PRs have not been changed by this
extraction. Tessera's dependency pin remains unchanged.
