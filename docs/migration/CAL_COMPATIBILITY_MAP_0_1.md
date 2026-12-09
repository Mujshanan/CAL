# CAL 0.10.0 to 0.19.0 Compatibility Map 0.1

**Date:** 2026-12-09  
**Purpose:** record the compatibility surface retained in the standalone CAL extraction branch.

## 1. Fixed references

| Role | Repository reference |
|---|---|
| Destination | `Mujshanan/CAL`, draft branch `extraction/cal-0.19.0-apache` |
| Selected core | `Mujshanan/MovingSpace@87e64cb7e8f894528a3edb905e3d922a93c4bec6` (CAL 0.19.0) |
| Legacy sidecar | `Mujshanan/MovingSpace@466d234358b5191636ee3a7625cbd2ec0891e88b` (CAL 0.10.0) |
| Current consumer pin | `Mujshanan/Tessera` `pyproject.toml`, optional extra `cal`, still pinned to the legacy source commit |

The legacy sidecar is `src/cal/external_assurance.py`, with protocol
`cal.external-assurance/1`. The original regression suite is
`tests/test_cal_external_assurance.py`.

## 2. API dependency map

| Legacy sidecar dependency | 0.19.0 location | Destination status |
|---|---|---|
| `TaskSpec`, `Verdict`, `content_hash` | `cal.contracts` and package exports | Present; the contracts source blob is identical across the two snapshots. |
| `ArtifactAttestation.create` and digest fields | `cal.attestation` | Present; exercised by original and destination protocol tests. |
| `VersionManifest` | `cal.governance` | Present with the six version fields and `manifest_hash` property used by the sidecar. |
| `AuthorizationGrant`, `AuthorizationService`, `AuthorizationEvent` | `cal.governance` | Present. |
| Authorization event restoration | `AuthorizationService.restore_events` | Added as a validated public method. It accepts restoration only into an empty service and verifies event sequence, previous-event linkage, and event hashes. |
| `EvidenceLedger.append/replay/verify/close` | `cal.ledger` | Present; exercised by durable restart and closure tests. |
| Ledger event fields | `LedgerEvent` in `cal.ledger` | Present. |
| `ExternalVerifier`, `ExternalAssuranceService`, `serve_stdio` | `cal.external_assurance` | Retained from the 0.10.0 source snapshot with protocol identifier unchanged. |

The sidecar no longer writes directly to `AuthorizationService._events`.
It converts persisted ledger payloads to `AuthorizationEvent` values and calls
the validated public restoration method.

## 3. Behavior preserved and tested

The legacy sidecar is not merely an import alias. Its consumer-visible behavior includes:

1. NDJSON protocol `cal.external-assurance/1`, one request per line, with stdout reserved for JSON responses.
2. Fail-closed handling of malformed or unsupported requests.
3. Admission binding between Tessera project/revision/run identity, operation, task inputs, input hash, model fingerprint, version manifest, verifier identity and artifact attestation.
4. Exactly four artifact roles: solver, verifier, policy and configuration; each must be a regular non-symlink file under configured trusted roots, with matching SHA-256 and byte size.
5. Host-configured authorization, with denied admission recorded as a durable authorization event.
6. Request-ID idempotency across process restart, with reuse for different request content rejected.
7. Verification of an admitted external result, including external system, adapter and run identity; a single-use admission; independent verifier verdict; and durable run-closure evidence.
8. Process-isolated operation across two separate Python processes sharing the same ledger.

The original 0.10.0 test module is imported into the destination and exercises durable restart, idempotency, trusted-root rejection, request-ID reuse rejection, and a two-process NDJSON round trip. Destination-specific tests exercise the Tessera request contract and authorization-history restoration. The current Tessera CAL structural integration tests also run against the CAL PR head in a read-only cross-repository CI job.

## 4. Migration design and limitations

- Keep CAL 0.19.0 as the canonical core.
- Retain `cal.external_assurance` as a separate legacy compatibility module.
- Preserve protocol version 1 and its current request/response contract.
- Keep artifact path validation and verifier digest checks fail-closed.
- Keep the legacy adapter isolated from domain-specific structural logic.
- Do not make Tessera depend on private CAL internals or internal database schema.
- Treat this adapter as a tested compatibility surface, not a guarantee that every CAL 0.10.0 API or persisted format is supported by CAL 0.19.0.

## 5. Validation status

The last previously confirmed CI run on the implementation head passed:
- the CAL test suite, wheel build/install, and Ruff on Python 3.11 and 3.12;
- the Tessera CAL sidecar integration tests against the CAL PR head.

The original sidecar regression suite and the public authorization-history restoration API were added after that run. CI must pass on the updated branch head before this compatibility audit is considered closed.

Tessera's dependency pin remains unchanged. Any downstream migration must be a separate, explicitly reviewed Tessera change.

## 6. Remaining release gates

- Complete the public API inventory and document supported imports.
- Complete historical documentation, fixture, generated-asset, and source-history provenance review.
- Generate an SBOM and decide the dependency-lock strategy.
- Complete a production threat model and operational security review.
- Keep all provider-independence, tamper-evidence, and correctness claims within the limits of the documented trust model.

**Decision:** the 0.10.0 sidecar compatibility surface is restored and covered by historical and destination regression tests. It is not yet a published or production-certified interface.
