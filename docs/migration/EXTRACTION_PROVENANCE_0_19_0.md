# CAL 0.19.0 extraction provenance

This branch imports CAL-owned Python source from MovingSpace commit
`87e64cb7e8f894528a3edb905e3d922a93c4bec6`.

The compatibility module `src/cal/external_assurance.py` is imported from
MovingSpace commit `466d234358b5191636ee3a7625cbd2ec0891e88b` to retain the
CAL 0.10.0 external-assurance API used by Tessera.

Original source blob IDs:
- `src/cal/__init__.py`: `6f3a7ec6e1641e320892bc5beb7625539bd97e83`
- `src/cal/contracts.py`: `31a6e784e38937a59e11521d2b383506ddbc50f0`
- `src/cal/engine.py`: `addeb8b362222b06eb949407731583f6011bae10`
- `src/cal/lifecycle.py`: `e364ab5ce5c48d9e22c7e2927397e0b68c378abe`
- `src/cal/governance.py`: `8cb56ebafaf89ca61dfb8449109c933257983a9a`
- `src/cal/ledger.py`: `692176f0efd7dc2131b94921ef65cd9fa6f07241`
- `src/cal/attestation.py`: `02a456660cf1ad663fc641ef93a15b57fdc022aa`
- `src/cal/runtime.py`: `b937cb30f761ed900a5e025cb05d1634df6edb53`
- `src/cal/supervisor.py`: `8a2e7b2f1569c1cef559f0712051f824631a3a41`
- `src/cal/anchoring.py`: `190d525d2fd2961d38514c67dd57225fb69b2de2`
- `src/cal/anchor_service.py`: `3d88b66f8b6d84efa8df87db98c4a3a2b2e28c94`
- `src/cal/multi_anchor.py`: `46dff781a801cd4f0f0a7929b1be794b1ead24f8`
- `src/cal/witnessing.py`: `0078b3015ca6f0e1c4bd33d451f07436fa75cbc`
- `src/cal/witness_policy.py`: `b2acdfcb06b19ea6e5681ceef60f1d201ff55ff2`
- `src/cal/policy_store.py`: `b4470883961d407af157e7adfc84c72124458ff5`
- `src/cal/provider_policy.py`: `4dfd0aef91a9baf24a667172c40a993f7cd76175`
- `src/cal/provider_service.py`: `85be904143585720f7f65560a25210cbc9285b31`
- `src/cal/provider_backup.py`: `c3833dfb3c587e1f694837f1d3fbc9dcb1572bf3`
- `src/cal/external_assurance.py`: `caef8cd7593a34f7bb2655e62c207e426ad7d7ca`

This is a snapshot import, not a history-preserving subtree migration.
MovingSpace and Tessera branches, tags and PRs have not been changed.
Tests and release checks must pass in this destination before publication.
