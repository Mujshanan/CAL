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
- Exact payload field allowlist implemented in `cal-verify/python/utp010_raw_envelope.py` and independently in `cal-verify/rust/src/bin/utp010_raw_envelope.rs`.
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

## Cross-language conformance

The shared raw-byte catalogue is `cal-verify/vectors/utp010_raw_envelope_golden.json` (16 cases, including three Ed25519 verification cases). Python tests consume the catalogue; `cal-verify/python/run_utp010_raw_envelope_vectors.py` compares the Python and Rust parser outputs, including canonical payload bytes, signature bytes, key ID and stable rejection reason. CAL-VERIFY-001 invokes this differential runner after the Rust release build.

CAL-VERIFY-001 run #141 passed 13/13 parser/canonicalization vectors on code head `ad11db3e57c40ae1adef56eb88346e3d9bdef1af`. The catalogue was then extended with three Ed25519 verification cases. CAL-VERIFY-001 run #147 passed **16/16 UTP-010 raw-envelope and signature vectors** on code head `c403459cfb05fa25d5d1f80e1e8e4e4331e5ae52`, including valid signature, modified signature and modified signed-payload cases. This is finite fixture conformance, not a proof for all byte strings or a production trust/security assurance. Do not infer this result from the earlier UTP-007 normalized-fact vectors.

## Next adapter slices

1. Resolve any raw-byte differential discrepancies and independently review the canonicalization profile.
2. Bind the signature-verification prototype in `docs/formal/UTP-010B-ED25519-SIGNATURE-VERIFICATION.md` to an authenticated, pinned trust snapshot with signer authorization and revocation.
3. Expected immutable revision and dependency-closure binding.
4. Durable atomic nonce reservation with concurrency and crash-recovery tests.
