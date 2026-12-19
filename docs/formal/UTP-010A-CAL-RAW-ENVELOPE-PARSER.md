# UTP-010A — CAL raw-envelope parser prototype

**Status:** first parser/canonicalization slice; not a complete attestation verifier.

## Pinned profile

The prototype defines:
- UTF-8 only; UTF-8 BOM forbidden.
- Maximum raw envelope size: 65,536 bytes.
- JSON object duplicate names rejected at every nesting level.
- Floating-point and non-standard numeric constants rejected; integer-only JSON profile.
- Exact envelope fields: `payload`, `signature`.
- Exact signature fields: `algorithm`, `key_id`, `value`.
- Exact payload field allowlist implemented in `cal-verify/python/utp010_raw_envelope.py`.
- Protocol: `cal-attestation/1`.
- Schema: `cal-attestation-envelope/1`.
- Canonicalization profile: `cal-json-v1`.
- Canonical payload bytes: UTF-8 JSON, lexicographically sorted object keys, no insignificant whitespace, unescaped Unicode, no floats or non-finite values.
- Signature algorithm allowlist for this profile: Ed25519; signature encoding is strict Base64 and must decode to exactly 64 bytes.
- Dependency digests are a sorted, duplicate-free list of lowercase 64-character SHA-256 hex strings.

## Trust boundary

`parse_raw_envelope` returns parsed fields, canonical payload bytes, signature bytes and key ID. It does **not** establish:
- signature validity;
- signer trust, authorization or revocation status;
- expected project/revision/dependency equality;
- nonce freshness or durable reservation;
- attestation claim semantics.

A parser success is never an admission success. The all-zero signature in parser tests is deliberately a shape-valid placeholder and is not cryptographically valid.

## Next adapter slices

1. Cross-language Rust implementation of the exact byte profile and shared malformed-input fixtures.
2. Ed25519 verification over the canonical payload bytes with a pinned trusted-key snapshot.
3. Expected immutable revision and dependency-closure binding.
4. Durable atomic nonce reservation with concurrency and crash-recovery tests.
