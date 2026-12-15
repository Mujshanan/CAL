# CAL 0.19.0 extraction provenance

## Source snapshots

The CAL 0.19.0 package source is imported from MovingSpace commit
`87e64cb7e8f894528a3edb905e3d922a93c4bec6` (source tree
`38e478ff456100e9fec39c3d769270a4d3b9f94c`).

The compatibility module `src/cal/external_assurance.py` is based on the
MovingSpace CAL 0.10.0 source at commit
`466d234358b5191636ee3a7625cbd2ec0891e88b`.

## Initial package snapshot comparison

The table below records the initial 0.19.0 snapshot comparison. Matching Git
blob IDs mean the file contents were byte-identical at that point in the
extraction. Later hardening changes are listed separately below.

| Destination path | Source blob (MovingSpace) | Initial destination blob (CAL) | Initial result |
|---|---|---|---|
| `src/cal/__init__.py` | `6f3a7ec6e1641e320892bc5beb7625539bd97e83` | `6f3a7ec6e1641e320892bc5beb7625539bd97e83` | identical |
| `src/cal/anchor_service.py` | `3d88b66f8b6d84efa8df87db98c4a3a2b2e28c94` | `3d88b66f8b6d84efa8df87db98c4a3a2b2e28c94` | identical at initial import |
| `src/cal/anchoring.py` | `190d525d2fd2961d38514c67dd57225fb69b2de2` | `190d525d2fd2961d38514c67dd57225fb69b2de2` | identical |
| `src/cal/attestation.py` | `02a456660cf1ad663fc641ef93a15b57fdc022aa` | `02a456660cf1ad663fc641ef93a15b57fdc022aa` | identical |
| `src/cal/contracts.py` | `31a6e784e38937a59e11521d2b383506ddbc50f0` | `31a6e784e38937a59e11521d2b383506ddbc50f0` | identical at initial import |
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

## Post-snapshot hardening and additive contracts

The current integration candidate contains deliberate destination changes after
the initial snapshot. These are not byte-identical imports and must be reviewed
as first-party changes:

| Path | Original source blob | Current integration blob | Change |
|---|---|---|---|
| `src/cal/anchor_service.py` | `3d88b66f8b6d84efa8df87db98c4a3a2b2e28c94` | `6329bfdd56b15c35415eca78894d730cdb0666f0` | Reject non-finite/non-positive timeouts; cap HTTP response reads at 64 KiB. |
| `src/cal/contracts.py` | `31a6e784e38937a59e11521d2b383506ddbc50f0` | `c7c2a0635ca477ff7df9ec69fdcbb68887c2b529` | Validate typed status/verdict fields, mapping types, SHA-256 identities and detach caller-owned JSON mappings. |
| `src/cal/governance.py` | `8cb56ebafaf89ca61dfb8449109c933257983a9a` | `a9d0678ac36c88a007508f3976ada25248878e5b` | Add defensive grants snapshot and validated restoration of authorization event history. |
| `src/cal/external_assurance.py` | `caef8cd7593a34f7bb2655e62c207e426ad7d7ca` | `5c3dc7f9977031edb4864f42109547c1617a5a42` | Route persisted authorization history through the validated public restoration method. |
| `src/cal/provider_service.py` | `85be904143585720f7f65560a25210cbc9285b31` | `b648f8430391bb9e04eb4e3110c9eb7255c93923` | Reject non-finite and non-positive SQLite and HTTP timeouts. |

The SBC-01 sensitivity-evidence implementation is additive work from CAL PR #12,
not part of the historical 0.19.0 source snapshot:

- `src/cal/sbc01.py` — `14fc88ec29d5885b498ab3fddd932ba42a1d4cae`
- `src/cal/verdict.py` — `924d23f70ee8395ab107f09f722cad5ea1a6e0bc`
- `docs/SBC-01_SENSITIVITY_EVIDENCE_CONTRACT.md` — `9d4d2355c965d02123e1f9c079ceea33d731e506`

SBC-01 is an applicability and margin contract. It does not calculate
sensitivities, prove PEDAT-V04A or another sensitivity theorem, or certify a
structural design. The mathematical result and theorem remain owned by
MovingSpace; CAL validates the supplied typed evidence and trust bindings.

The destination also includes regression tests for authorization restoration,
SBC-01, generic verdict resolution, direct Tessera sidecar compatibility and
finite positive provider-store/provider-client timeout validation. The current
provider timeout test blob is `f7a920fcf6aabb9258f5f0f958d3332a10d06cff`.
The original CAL 0.10.0 external-assurance regression suite remains separately
preserved.

## Scope and limitations

This is a snapshot import, not a history-preserving subtree migration. The
initial source inventory covered 18 CAL 0.19.0 package modules and 17
CAL-related historical test modules. The destination additionally contains
the legacy sidecar module, later hardening changes, SBC-01, and destination
compatibility tests.

The 19 historical CAL design documents, fixtures, diagrams and generated
assets were excluded. This record does not claim that every historical test,
design document, fixture or development artifact from all MovingSpace
branches has been migrated or legally reviewed. See
`PROVENANCE_AUDIT_ADDENDUM_0_1.md` and
`OWNERSHIP_AND_LICENSING_GATE.md` for the remaining gates.

MovingSpace and Tessera branches, tags and PRs were not changed by this
extraction. Tessera's dependency pin remains unchanged in the application;
the CAL CI compatibility job pins the reviewed Tessera main commit separately.
