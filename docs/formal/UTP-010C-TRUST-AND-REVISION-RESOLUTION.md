# UTP-010C — Trust Snapshot and Revision Resolution Contract

**Status:** implementation contract and test plan; no production trust resolver or admission adapter is claimed.

## 1. Purpose

UTP-010A parses raw bytes and constructs the canonical payload. UTP-010B verifies the Ed25519 signature using a public key supplied out of band. UTP-010C specifies how that key is selected from an authenticated trust snapshot and how the signed claim is bound to the caller's expected immutable revision.

A successful signature proves only possession of the corresponding private key for the signed bytes. It does not prove that the key is authorized, current, unrevoked, or permitted to attest to the requested claim and scope.

## 2. Trust snapshot input

The resolver accepts a trust snapshot only from a configured trust root or authenticated distribution channel. The envelope itself must never supply or override the trust snapshot, public key, authorization policy, revocation state, or snapshot version.

A trust snapshot is identified by:
- trust-domain identifier;
- monotonically versioned snapshot identifier;
- snapshot content digest;
- issuer and key identifier namespace;
- validity interval and trusted time source;
- signature/chain evidence rooted in configured trust anchors;
- revocation state and its freshness evidence.

The trust snapshot must be verified before use. An invalid signature, broken chain, conflicting identity, or explicit revocation is REJECT. Missing trust anchors, unavailable snapshot, stale revocation evidence, indeterminate validity time, or unverifiable freshness is ABSTAIN.

## 3. Key resolution and authorization

Resolve the key by the tuple (trust_domain, issuer, key_id). Do not resolve by key ID alone. Require all of the following:

1. Exactly one active key record matches the tuple.
2. The key record's public-key bytes and algorithm are valid under the pinned algorithm policy.
3. The envelope's signer identity is bound to the resolved key record.
4. The key is active at the trusted evaluation time and not revoked.
5. The key is authorized for the protocol version, audience/project scope, claim identifier, and any required CAL role.
6. The trust snapshot version and digest are recorded in the resulting provenance.

Duplicate or conflicting records are REJECT, not “first match wins”. An unavailable or stale trust source is ABSTAIN. Successful Ed25519 verification must occur against the public key selected by this resolver, never against an envelope-supplied key.

## 4. Immutable revision binding

Construct the expected revision context from the authoritative project/revision store, not from envelope fields. Compare the signed payload against the complete expected tuple:

- project identity;
- immutable revision identifier;
- model digest;
- input digest;
- schema and protocol versions;
- canonicalization profile;
- dependency closure digest, including the exact dependency identities and digests;
- claim scope and audience.

A partial match is insufficient. Dependency closure comparison must be canonical and order-independent only if the pinned protocol defines that representation; otherwise preserve the declared canonical order and reject a mismatch.

A missing or stale revision record is ABSTAIN. Any known mismatch is REJECT. A revision identifier match with a model/input/dependency mismatch is still REJECT.

## 5. Time-of-check/time-of-use control

The trust snapshot and expected revision context used for verification must be immutable snapshots or carry version/digest identifiers. The admission operation must bind the exact versions checked. If either source changes before the nonce reservation commits, the adapter must either:
- commit against the same immutable snapshot versions, if policy explicitly permits that snapshot to remain authoritative; or
- abort and re-resolve under the new versions.

It must not verify against one trust/revision state and silently record provenance for another.

## 6. Required result and provenance

The verifier result must distinguish:
- REJECT: invalid snapshot, duplicate/conflicting key records, revoked key, unauthorized signer/claim/scope, invalid signature, or any known revision mismatch;
- ABSTAIN: trust snapshot unavailable/stale, trusted time unavailable, revision store unavailable/stale, or an indeterminate source version;
- VERIFIED: signature valid under the uniquely resolved active key and all trust and revision bindings established.

VERIFIED is an intermediate state, not ACCEPT. UTP-010D must still atomically reserve the replay key before an admission receipt or UTP-009 normalized record can be emitted.

The provenance record must bind at least the raw-envelope digest, canonical-payload digest, trust-domain and snapshot identifiers/digest, signer/key identifiers, algorithm, expected revision identity and digest, policy version, and verification time evidence.

## 7. Adversarial vectors required before implementation acceptance

- envelope attempts to inject a public key or trust snapshot;
- same key ID under two issuers or trust domains;
- duplicate key records and conflicting signer identities;
- revoked key with otherwise valid signature;
- stale or expired trust snapshot;
- valid key but unauthorized claim, audience, project, or role;
- snapshot substitution between signature verification and admission;
- expected revision mismatch for each field independently;
- matching revision ID but mismatched model/input digest;
- dependency omitted, added, duplicated, reordered, or substituted;
- stale or unavailable revision source;
- time-of-check/time-of-use race on trust or revision snapshot;
- signature valid under a key that is not in the authenticated trust snapshot.

Python and Rust must consume the same raw-envelope, trust-snapshot, expected-revision and policy fixtures, but implement resolution independently. The public key used by Ed25519 verification must be an output of the trust resolver, not an arbitrary test-harness field in production mode.

## 8. Acceptance boundary

UTP-010C is complete only when the authenticated trust-snapshot format and revision-context interface are pinned, independent Python/Rust resolvers agree on adversarial fixtures, provenance binds the exact snapshot versions checked, and mutation/race tests exercise the implementation.

This contract does not prove trust-root security, clock correctness, revision-store integrity, signature-library correctness, nonce-store atomicity, or the security of the host environment. It does not establish engineering or solver correctness.
