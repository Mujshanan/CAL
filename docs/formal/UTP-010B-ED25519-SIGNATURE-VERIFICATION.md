# UTP-010B — Ed25519 Signature Verification Prototype

**Status:** deterministic cross-language signature-verification test slice; not a production trust service.

## Verification contract

Given a parsed UTP-010 envelope and a public key supplied by an external trusted-key context, verify the Ed25519 signature over the exact canonical payload bytes returned by the UTP-010A parser.

The verifier must not:
- verify a caller-supplied digest instead of the canonical payload bytes;
- use detached payload fields that differ from the parsed and canonicalized payload;
- infer signer authorization or revocation from successful cryptographic verification;
- treat a key supplied by an untrusted envelope as a trusted key.

## Implementations

- Python: `cal-verify/python/utp010_signature.py`, using `cryptography` Ed25519 verification.
- Rust: `cal-verify/rust/src/bin/utp010_raw_envelope.rs`, using `ed25519-dalek` `verify_strict`.
- Shared fixtures: `cal-verify/vectors/utp010_raw_envelope_golden.json`.
- Differential runner: `cal-verify/python/run_utp010_raw_envelope_vectors.py`.

The test harness supplies the expected public key separately from the raw envelope. It does not prove that a production trust snapshot is authentic, fresh, correctly scoped, or revocation-aware.

## Signature fixtures

Three signed-envelope cases were added:
1. Valid Ed25519 signature over the exact `cal-json-v1` canonical payload.
2. Mutated signature with the same public key.
3. Mutated signed payload with the original signature.

The valid public key is a fixed test vector. The corresponding private seed is not committed. Negative cases must return signature-invalid; the valid case must verify in both implementations.

CAL-VERIFY-001 run #147 passed the full 16-case UTP-010 catalogue, including all three Ed25519 cases, on code head `c403459cfb05fa25d5d1f80e1e8e4e4331e5ae52`.

## Assurance boundary

This slice establishes that the two implementations can verify the same finite signed-payload fixtures. It does not establish key lifecycle, signer authorization, revocation, trust snapshot freshness, expected revision matching, durable nonce reservation, admission atomicity, or production cryptographic deployment security.
