# CAL-CRT-001 — Cross-language revision-transfer assurance

## Scope

This milestone adds a discrete Lean contract and an independent Rust implementation
of the deterministic CRT checks. It is intentionally narrower than the full
certificate-release protocol.

## Lean contract

`CalVerifyFormal.CRT` models:
- source and target revision identity;
- immediate-child lineage;
- unchanged requirements identity;
- PASS-only source certificate;
- exact source/target/certificate bindings;
- reviewer/issuer separation;
- authorization-authority/reviewer identity separation;
- positive debit bounded by remaining slack;
- a ledger-state transition that rejects reuse of either a certificate hash or decision hash.

Theorems establish:
- transfer cannot increase slack;
- a positive valid debit strictly decreases slack;
- before = debit + after;
- eligibility implies the one-hop, unchanged-requirements, separation-of-duties,
  authority/reviewer separation, bounded-debit invariants, and single-use ledger-state transitions.

Lean does not prove SHA-256, Ed25519, authorization-service behavior, or evidence
ledger durability. These are not smuggled into the theorem as proved facts.

## Rust contract

`cal-verify/rust/src/crt.rs` independently recomputes:
- revision state hashes;
- source certificate hashes;
- CRT decision hashes;
- authorization-event hashes;
- trusted authorization-authority and reviewer Ed25519 signatures;
- project, lineage, requirements, reviewer, action, and slack conditions.

The function returns `EligibleForLedgerCommit`, not `PASS`. This is deliberate:
the current SQLite evidence-ledger implementation lives in the broader MovingSpace
CAL kernel. The Rust CRT module does not pretend it has committed a durable event or consumed a
single-use certificate. The caller must atomically reject any prior accepted use of the
source certificate or decision, append the durable ledger event, verify the complete
ledger chain, read back the exact transfer event, and only then may the release boundary
accept the transferred certificate.

## Canonical hash compatibility

The Python implementation hashes canonical JSON with sorted keys, compact
separators, UTF-8 text, and finite JSON values. The Rust module uses serde_json's
sorted object map and compact UTF-8 serialization. CRT payloads are restricted to
strings, booleans, nulls, and unsigned integers to avoid cross-language floating
point formatting ambiguity.

A frozen valid-transfer vector exists at `cal-verify/vectors/crt-valid.json`, and a
negative forged-authority-signature mutation vector exists at
`cal-verify/vectors/crt-forged-authority.json`. The positive vector was authored using
Python canonical JSON and deterministic test-only Ed25519 keys for the authorization
authority and reviewer.
The Python test recomputes revision, certificate, decision, and authorization hashes,
verifies both the authorization-authority signature and reviewer signature, and checks
the slack outcome. The Rust test consumes the same
fixture and checks the same hashes, signatures, bindings, and `EligibleForLedgerCommit`
result. Both languages also consume the negative authority-signature vector and confirm
that a recomputed public event hash does not rescue an invalid Ed25519 signature.
Comprehensive negative/tamper/replay vectors and a runner that compares every reason
code across both runtimes remain required.

## Remaining integration gates

1. Compiler-verified Lean CI and passing Rust CI.
2. Expand Python/Rust CRT golden vectors to cover stale state, decision/certificate
   tampering, wrong reviewer keys, self-approval, changed requirements, and
   slack-exhaustion cases; the valid transfer and forged-authority-signature vectors
   are now shared across both runtimes.
   The MovingSpace Python guard already enforces single-use source-certificate and
   CRT-decision identities using a verified pre-check plus atomic SQLite
   `BEGIN IMMEDIATE` append-once; the Rust/sidecar release boundary must implement the
   equivalent ledger-closed check.
3. A Rust-side durable ledger receipt verifier or a supervised CAL sidecar protocol
   that cryptographically binds the Rust eligibility result to the ledger-closed
   transfer event.
4. A single release API that accepts only ledger-closed CAL outcomes and rejects
   caller-supplied PASS labels.
5. End-to-end stale-state / TOCTOU tests from Tessera orchestration through release.

Until these gates pass, the CRT implementation is an experimental enforcement
slice and P0 remains open. It does not certify solver correctness, structural
adequacy, code compliance, or engineering safety.
