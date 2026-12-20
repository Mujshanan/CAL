# CAL-014 — Signed Authorization Boundary

## Purpose

CAL ledger-backed execution and external-assurance admission require an authorization event that is both content-bound and signed by a trusted Ed25519 authority. An event hash alone proves only internal consistency; it does not establish who authorized the event.

This boundary does not authenticate a human identity. Principal identity, grants, authority key provisioning, revocation and custody remain host/deployment responsibilities.

## Event construction

The authorization service constructs a canonical payload containing:

- sequence and previous authorization-event hash;
- task, operation and input hash;
- version-manifest hash;
- principal, action, scope and affirmative/denied decision;
- authority identifier.

The service computes SHA-256 over CAL's canonical JSON representation and signs the ASCII event-hash digest with Ed25519. The signature is stored as strict base64 in `signature_b64`. The signature is not part of the event-hash payload, avoiding recursive hashing.

## Trust configuration

The signer private key and trusted public-key map are separate constructor inputs. When a signing key is configured, the service requires the corresponding authority ID to be present in the public-key map and requires the pinned public key bytes to match the signer's public key. Runtime verification uses only the explicit public-key map.

The public-key map must be provisioned by the host from a trusted deployment configuration. It must not be accepted from a request, agent, event payload, sidecar output, or the same untrusted artifact being verified. Test fixtures use deterministic keys only and are not production credentials.

## Enforcement points

1. **CALEngine:** before artifact/authorization ledger writes or adapter dispatch, verify event structure, content hash, authority signature, and task/operation/input/manifest bindings. Missing, malformed, tampered or untrusted signatures raise a fail-closed authorization error.
2. **ExternalAssuranceService:** require an explicit authority trust map at construction; verify a newly generated authorization event before appending it or admitting execution.
3. **Recovery:** `AuthorizationService.restore_events` replays the complete sequence and verifies continuity, event hashes and each authority signature before accepting persisted history.
4. **Run closure:** `EvidenceLedger.verify_run_closure` requires the caller to supply trusted authority public keys and independently verifies the persisted authorization signature as well as the event/run bindings. Omitting trust pins cannot yield a valid closure.
5. **Overrides:** every override event carries the hash of the signed authorization event that permitted that override. The ledger verifies the signed event, exact task/operation/manifest/principal/action/scope binding, and a signed context digest over the original task input, evidence hash, original verdict and reason, as well as override-chain continuity before append. Generic ledger append cannot create authorization or override events.

## Security limits and open deployment obligations

- A valid signature establishes that the corresponding private key signed the event; it does not establish the truth of the principal identity, grant policy, engineering evidence or solver output.
- Key custody, provisioning, rotation, revocation, hardware protection and external trust-anchor distribution are not implemented by this module.
- Hostile privileged operators who can replace the application, alter trust configuration, or control the signing process remain outside this local software guarantee.
- Ledger hash chaining is tamper-evident, not WORM storage. External anchoring and independently controlled backups remain deployment requirements.
- Pre-CAL-014 unsigned authorization history cannot be silently upgraded or retroactively signed. Recovery rejects it; migration requires an explicit external audit/re-authorization procedure and must not infer historical authority from the event hash alone.
- This is an authorization integrity boundary, not an engineering PASS certificate. CAL's PASS/FAIL/ABSTAIN rules and independent evidence verification remain separate.

## Required tests

- unsigned event rejected before dispatch;
- altered signature rejected before dispatch;
- valid signature from an untrusted authority rejected;
- override event without a matching signed authorization rejected;
- generic ledger append cannot forge authorization or override records;
- tampered persisted event rejected during recovery;
- run closure fails without trust pins and with a wrong trust pin;
- valid signed event succeeds through execution and closure;
- external-assurance restart revalidates persisted signed authorization history.
