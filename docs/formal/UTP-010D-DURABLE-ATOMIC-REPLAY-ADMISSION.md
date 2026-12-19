# UTP-010D — Durable Atomic Replay Reservation and Admission Receipt

**Status:** normative implementation contract; no production database adapter is claimed.

## 1. Scope

UTP-010D starts only after UTP-010A parsing, UTP-010B signature verification, and UTP-010C authenticated trust and immutable revision resolution have produced a verified candidate. It defines the final replay-reservation transaction and the only permitted transition to an admission receipt.

The nonce ledger is security-critical state. A process-local set, cache, best-effort lock, or read-then-write sequence is not an acceptable implementation.

## 2. Replay namespace

The replay key is the canonical tuple:

`(trust_domain, issuer, audience, protocol_version, nonce)`

All fields are non-empty and derived from the verified canonical payload plus authenticated trust context. The tuple encoding must be unambiguous and versioned. A nonce from one issuer, trust domain, audience, or protocol namespace must not collide with another namespace.

The ledger row also binds:
- raw-envelope digest;
- canonical-payload digest;
- signer/key identity;
- immutable expected revision key and digest;
- trust snapshot identifier and digest;
- policy and schema versions;
- admission receipt identifier and receipt digest;
- committed-at evidence and ledger transaction/version identifier.

A duplicate replay key with a different raw-envelope or canonical-payload digest is a REJECT. It must never overwrite the original row.

## 3. Atomic state transition

The storage adapter must provide a linearizable uniqueness guarantee for the replay key and a durable transaction that atomically:
1. checks whether the replay key already exists;
2. inserts the immutable reservation and complete provenance if absent;
3. creates the admission receipt bound to that reservation;
4. commits both records together.

No externally observable admission receipt may be returned before durable commit succeeds.

The unique constraint or equivalent compare-and-insert must be enforced by the authoritative durable store, not only by application-level locking. A read-before-insert optimization is permitted only if the final insert still relies on the store's atomic uniqueness primitive.

## 4. Duplicate and retry semantics

- **Key absent:** attempt the single atomic insert-and-receipt transaction.
- **Key present, different envelope digest:** REJECT with `nonce.replayed`.
- **Key present, same envelope digest and same verified provenance:** treat only as recovery of the already committed result. Return the exact previously committed receipt, marked `recovered_existing`; do not create a new receipt, timestamp, or acceptance event.
- **Key present but provenance differs or cannot be established:** ABSTAIN or REJECT according to whether the conflict is known (REJECT) or the ledger read is unavailable/indeterminate (ABSTAIN).
- **Transaction result uncertain:** do not return ACCEPT. Read back by the exact replay key from the authoritative store. If the committed row and receipt match every expected digest and provenance field, recover the existing receipt. If absence is authoritatively established, retry the same idempotent transaction. If the result remains indeterminate, ABSTAIN.

Receipt recovery is not a second admission and must not refresh validity, extend trust, or bypass revocation policy. Before returning a recovered receipt, the adapter must still enforce the configured receipt-disclosure authorization policy.

## 5. Crash and durability requirements

The implementation must define and test:
- durability level and database commit acknowledgment semantics;
- transaction isolation and unique-constraint behavior;
- write-ahead log/fsync or equivalent persistence assumptions;
- failover and replication acknowledgment policy;
- recovery after process termination before, during, and after commit;
- recovery after lost commit acknowledgment;
- behavior under primary failover and split-brain prevention;
- backup/restore and ledger rollback detection;
- retention and protected archival of replay records.

A restore that can silently roll the nonce ledger backward is unsafe. The service must detect a ledger epoch/version rollback and ABSTAIN or remain unavailable until reconciliation; it must not resume admission against an untrusted older ledger state.

## 6. Concurrency requirements

For N concurrent submissions with the same replay key:
- at most one transaction may create the reservation and receipt;
- all contenders must resolve to either the one committed receipt (only for exact same-envelope recovery, subject to disclosure authorization) or a replay rejection;
- no contender may report ACCEPT while the transaction outcome is uncertain;
- a different envelope using the same replay key must never be treated as an idempotent retry.

Tests must use independent processes or connections, not only threads sharing an in-memory lock. Include contention across service instances and database failover where supported.

## 7. Admission receipt

The receipt is an immutable record binding:
- receipt schema/version and unique receipt identifier;
- replay-key namespace and nonce digest/reference;
- raw-envelope and canonical-payload digests;
- authenticated signer/key and trust-snapshot digest;
- expected immutable revision key and dependency-closure digest;
- verified claim identifier and PASS verdict;
- policy/schema/canonicalization versions;
- commit/ledger transaction identity and committed-at evidence.

The receipt must be authenticated by the admission service or stored in an integrity-protected ledger. It must not claim that the structural model, solver, code interpretation, or engineering decision is independently true; it attests only that the specified evidence-admission gates were satisfied.

## 8. Required adversarial and fault-injection tests

1. N-way simultaneous submission of the same exact envelope.
2. Same replay key with a different canonical payload.
3. Same replay key with different raw bytes but identical canonical payload; policy must explicitly define whether raw-envelope digest equality is required for recovery. Default: require exact raw-envelope digest equality.
4. Process kill before transaction, during transaction, after commit but before response, and after response.
5. Database timeout with unknown commit outcome.
6. Primary failover during reservation.
7. Ledger restore to an older epoch or backup.
8. Receipt row present without reservation, and reservation row present without receipt (both must be impossible or detected as integrity failure).
9. Duplicate key collision across different issuer/audience/trust-domain namespaces.
10. Revocation or trust-snapshot change between verification and commit.
11. Revision snapshot change between verification and commit.
12. Receipt retrieval by unauthorized caller.
13. Storage unavailable, read-only, full, or returning ambiguous commit status.
14. Clock rollback or unavailable trusted time, where time is part of policy.

Python and Rust conformance tests must drive the same storage contract and fault scenarios. Independent implementations must not share application-level admission decisions. The database's actual transaction semantics remain part of the trusted computing base and require separate review.

## 9. State machine and outcomes

- `CANDIDATE_VERIFIED`: parsing, canonicalization, signature, trust, authorization, verdict, and exact revision binding established.
- `RESERVATION_PENDING`: transaction initiated; no receipt may be exposed.
- `ADMITTED_COMMITTED`: reservation and receipt durably committed atomically.
- `RECOVERED_EXISTING`: exact previously committed result recovered after retry/uncertain outcome; no new admission event.
- `REJECTED_REPLAY`: replay key already bound to a different envelope/provenance.
- `ABSTAIN_STORAGE_UNAVAILABLE`: commit/readback/durability outcome cannot be established.

Only `ADMITTED_COMMITTED` may create a new ACCEPT result. `RECOVERED_EXISTING` may return the exact prior receipt under disclosure policy but must be recorded distinctly. Every uncertain outcome is ABSTAIN, never optimistic ACCEPT.

## 10. Assurance boundary

UTP-010D specifies the required semantics; it does not prove a chosen database implements them. Acceptance requires a pinned storage engine/configuration, executable multi-process concurrency tests, crash/failover fault injection, durable-commit evidence, ledger rollback detection, independent review, and an implementation-refinement argument to the abstract Struvera state machine.

This protocol does not establish trust-root security, host integrity, clock correctness, signer-key custody, structural solver correctness, code-rule correctness, or engineering truth.
