# CAL-FRK-001 — Freeze-to-release binding recheck

**Status:** implementation candidate on an isolated branch; not a production release control.  
**Owner:** CAL.  
**Purpose:** prevent a release from relying on a freeze-time identity after any bound definition, code, dependency, environment, policy, or evidence input has changed.

## Normative invariant

At freeze, CAL derives and signs a binding key from the complete declared binding snapshot. At release, CAL independently reconstructs that snapshot from the release-time sources and derives the key again:

`K_freeze = H(domain || schema || canonicalization || components)`

`K_release = H(domain || schema || canonicalization || components_at_release)`

Release is eligible for PASS only when both keys match, the freeze signature verifies against an independently provisioned trusted key, the freeze scope matches the requested project/revision, and an authoritative external anchor confirms the current freeze sequence.

A copied key, cached snapshot, or producer-supplied equality assertion is not a release-time recomputation.

## Required binding components

1. Canonical mathematical/statistical definitions and parameters.
2. Interface registry, declared input/output contracts, and actual output contract identity.
3. Actual code identity and build identity (not a user-entered version label alone).
4. Complete transitive dependency closure, including native/runtime dependencies where required by the deployment profile.
5. Numerical environment: interpreter/compiler, relevant numerical libraries, platform/architecture, and declared runtime factors.
6. Input and evidence digests, with retrievable provenance.
7. Verifier identity/version and assurance policy identity/version.
8. Schema and canonicalization versions.

A dependency closure marked incomplete is not eligible for PASS. The implementation's current component map requires all eight top-level groups but relies on the caller to supply truthful, complete measurements for each group.

## Verdict mapping

| Condition | Verdict | Reason |
|---|---|---|
| Snapshot, trusted key, authoritative sequence, or anchor status unavailable | ABSTAIN | `release_evidence_incomplete` / `freeze_signing_key_unavailable` |
| Known trusted key but invalid signature | FAIL | `freeze_signature_invalid` |
| Anchor explicitly invalid | FAIL | `freeze_anchor_invalid` |
| Project/revision mismatch | FAIL | `freeze_scope_mismatch` |
| Sequence differs from authoritative current sequence | FAIL | `freeze_sequence_stale_or_forked` |
| Recomputed release key differs | FAIL | `freeze_release_key_mismatch` |
| All required checks valid and keys match | PASS | `freeze_release_binding_match` |

## Security and implementation limits

- The first implementation uses CAL's Python `canonical_json` prototype (`cal-python-json-v1`), not RFC 8785/JCS. Cross-language use must not begin until canonicalization vectors are standardized and Python/Rust implementations agree.
- The module accepts a caller-supplied `anchor_valid` and authoritative sequence. It does not itself contact or authenticate an external anchoring provider. Production wiring must obtain these from an independently operated anchor verifier and monotonic state store.
- A signature proves possession of the private key corresponding to an independently trusted public-key pin; it does not prove organizational independence or host integrity.
- A hash proves identity of the supplied snapshot, not completeness or truth of the measurements. Source collection, dependency closure, runtime measurement, and evidence provenance remain separate obligations.
- This module is a scoped gate primitive, not a production release orchestrator. It must be integrated into the actual freeze/release path and reviewed before production reliance.
