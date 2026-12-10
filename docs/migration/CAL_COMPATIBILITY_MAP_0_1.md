# CAL 0.10.0 to 0.19.0 Compatibility Map 0.1

**Date:** 2026-12-09  
**Purpose:** prepare a safe compatibility migration; no source code is copied by this document.

## 1. Fixed references

| Role | Repository reference |
|---|---|
| Destination foundation | `Mujshanan/CAL`, branch `foundation/extraction-baseline-0.1` |
| Selected core | `Mujshanan/MovingSpace` commit `87e64cb7e8f894528a3edb905e3d922a93c4bec6` (CAL 0.19.0) |
| Legacy sidecar | `Mujshanan/MovingSpace` commit `466d234358b5191636ee3a7625cbd2ec0891e88b` (CAL 0.10.0) |
| Current consumer pin | `Mujshanan/Tessera` `pyproject.toml`, optional extra `cal`, pinned to the legacy commit |

The 0.10.0 sidecar file is `src/cal/external_assurance.py`; its dedicated regression suite is `tests/test_cal_external_assurance.py`. The sidecar protocol identifier is `cal.external-assurance/1`.

## 2. API dependency map

| Legacy sidecar dependency | 0.19.0 location | Initial assessment |
|---|---|---|
| `TaskSpec`, `Verdict`, `content_hash` | `cal.contracts` and package exports | Present; the inspected 0.10.0 and 0.19.0 `contracts.py` files have the same Git blob SHA (`31a6e784e38937a59e11521d2b383506ddbc50f0`). |
| `ArtifactAttestation.create`, `ArtifactDigest` fields and `_payload` | `cal.attestation` | Present in 0.19.0. Confirm exact historical blob identity and exercise path/trust-root cases in the destination test run. |
| `VersionManifest` | `cal.governance` | Present with the six version fields and `manifest_hash` property used by the sidecar. |
| `AuthorizationGrant`, `AuthorizationService`, `AuthorizationEvent` | `cal.governance` | Present with the fields used by the sidecar. |
| Authorization event restoration | `AuthorizationService._events` | The sidecar currently mutates this private list directly. Do not treat this as a stable public extension point. Add a validated public restoration method or a dedicated persistence adapter before declaring compatibility. |
| `EvidenceLedger.append/replay/verify/close` | `cal.ledger` | Core ledger interface is present. Confirm close lifecycle and event replay behavior in an integration test. |
| Ledger event fields `sequence`, `payload`, `event_hash` | `LedgerEvent` in `cal.ledger` | Present in the inspected 0.19.0 dataclass. |
| `ExternalVerifier`, `ExternalAssuranceService`, `serve_stdio` | Missing from 0.19.0 | Must be restored as an explicitly versioned compatibility module or adapter. |

## 3. Behavior that must remain stable

The legacy sidecar is not merely an import alias. Its consumer-visible behavior includes:

1. NDJSON protocol `cal.external-assurance/1`, one request per line, with stdout reserved for JSON responses.
2. Fail-closed handling of malformed or unsupported requests.
3. Admission binding between Tessera project/revision/run identity, operation, task inputs, input hash, model fingerprint, version manifest, verifier identity and artifact attestation.
4. Exactly four artifact roles: solver, verifier, policy and configuration; each must be a regular non-symlink file under configured trusted roots, with matching SHA-256 and byte size.
5. Host-configured authorization, with denied admission recorded as a durable authorization event.
6. Request-ID idempotency across process restart, with reuse for different request content rejected.
7. Verification of an admitted external result, including external system, adapter and run identity; a single-use admission; independent verifier verdict; and durable run-closure evidence.
8. Process-isolated operation across two separate Python processes sharing the same ledger.

These behaviors are asserted by the legacy `test_cal_external_assurance.py` suite. A successful import alone is not compatibility.

## 4. Migration design

Preferred approach:

- Keep CAL 0.19.0 as the canonical core.
- Reintroduce `cal.external_assurance` as a compatibility module, preserving protocol version 1.
- Keep the public request/response schema unchanged initially.
- Replace direct access to `AuthorizationService._events` with a validated public event-restoration API. The restoration operation must verify sequence continuity, previous-event linkage and event hashes before accepting persisted events.
- Keep artifact path validation and verifier digest checks fail-closed.
- Do not make Tessera depend on a private CAL module or internal database schema.
- Keep the legacy adapter isolated from the core package's minimal import path where practical.

Do not silently alter the meaning of existing decisions, event types, hashes, request idempotency, or error codes as part of the first port. Any unavoidable change requires a protocol version decision and consumer migration plan.

## 5. Required validation gates

### CAL destination
- Import all 18 package files and 17 CAL-specific tests from the fixed 0.19.0 source snapshot with provenance.
- Add the compatibility module and port the 0.10.0 sidecar tests.
- Run the complete CAL test suite on Python 3.11 and 3.12.
- Run the sidecar's subprocess/NDJSON tests on both supported Python versions.
- Build a wheel and source distribution; install each into a clean environment and verify imports.
- Confirm that importing `cal` does not start network services, spawn processes, or require optional external services.

### Tessera consumer
- Add an isolated test environment that installs CAL from the destination repository at the candidate commit.
- Run the existing Tessera CAL integration tests without changing the current pin first.
- Change the pin only in a separate Tessera PR after the compatibility candidate passes.
- Verify an end-to-end external solver admission and independent result verification using the existing Tessera request contract.

### Provenance and release
- Record every source path, source blob SHA, destination path and destination blob SHA.
- Preserve original source content for the initial import; keep adaptations in separate commits.
- Complete documentation, fixture, generated-asset and source-history provenance review before public release.
- Do not infer that source-repository CI proves destination CI.

## 6. Risks and unresolved checks

- The legacy sidecar reaches into the private `AuthorizationService._events` list; this is the clearest API design issue found so far.
- The full old/new sidecar integration has not been executed against the selected 0.19.0 snapshot.
- The Tessera repository metadata confirms its optional CAL pin, but a full inventory of every Tessera call site and integration test remains to be completed.
- The 19 historical CAL design documents have not yet been individually reviewed for third-party text, diagrams, copied excerpts, or external asset provenance. Do not migrate them wholesale.
- The historical MovingSpace repository map states that CAL licensing was pending at the time of that document. The destination Apache-2.0 approval applies to owner-authored CAL work only; it does not clear third-party material.

**Decision:** the API surface appears sufficiently aligned to justify a controlled compatibility implementation, but no compatibility claim or Tessera pin change is authorized by this assessment.
