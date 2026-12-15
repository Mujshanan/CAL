# CAL-GRAPH-ASSURANCE-001 — Tessera graph envelope

**Status:** implementation prototype; draft PR; not a stable public protocol.

## Ownership

Tessera remains responsible for graph compilation, node scheduling, execution policy enforcement, solver dispatch, and engineering semantics. CAL does not execute graph nodes. CAL receives a graph-run binding and delegates result correctness to a host-registered verifier through the existing `cal.external-assurance/1` protocol.

The adapter deliberately reuses CAL's existing authorization, artifact attestation, external verifier registry, request idempotency, and SQLite evidence ledger. It does not add a second ledger or create a parallel verdict system.

## Binding contents

`GraphRunBinding` captures:

- project, revision, run, and adapter-version identities;
- canonical graph snapshot and its SHA-256 content fingerprint;
- external input snapshot and canonical input hash;
- runtime snapshot;
- each node's ID, implementation reference/version, execution class, determinism policy, required capabilities, and CAL policy.

Nested snapshots are detached at construction. Non-JSON values and non-finite numbers are rejected by CAL canonical serialization. Node IDs must be unique.

## Lifecycle

1. Tessera compiles and freezes the graph snapshot.
2. Tessera enforces the manifest execution allowlists and capability policy before node execution.
3. Tessera creates `GraphRunBinding` and sends `admission_request` to the existing CAL external-assurance service.
4. CAL performs its normal authorization, artifact attestation, verifier registration, and durable admission.
5. Tessera executes the admitted graph and collects one result record for every admitted node.
6. Tessera sends `verification_request` with the exact admission ID and CAL binding hash.
7. CAL's registered verifier independently checks the graph outputs. CAL persists the result and checks its evidence closure.

## Fail-closed invariants

- A result must contain exactly the admitted node IDs; missing and extra nodes are rejected.
- A graph marked `SUCCEEDED` must have every node marked `SUCCEEDED`.
- A graph marked `FAILED` must identify at least one `FAILED` or `SKIPPED` node.
- Outputs and node results must be finite canonical JSON data.
- Graph fingerprint, node policy hash, runtime/input snapshot, run identity, admission ID, and CAL binding hash travel with the result.
- The producer's status is not an engineering PASS. Only the registered CAL verifier can return PASS, FAIL, or ABSTAIN.
- A valid CAL evidence closure establishes consistency and integrity of the recorded protocol; it does not prove physical model correctness, solver correctness, code compliance, or professional approval.

## Explicit limitations

This slice supplies typed request construction and validation. It does not yet provide a production Tessera transport client, a generic graph-semantic verifier, an artifact build pipeline for every node implementation, or a full end-to-end Tessera graph execution test. The graph verifier must be independently implemented and registered by the host application. The existing narrow structural verifier must not be represented as a universal graph verifier.

## Validation target

The new contract tests cover content binding, detached snapshots, exact node-set closure, failed-node handling, protocol mapping, and rejection of non-finite outputs. The PR must remain draft until CI passes on the actual PR head and Tessera integration tests exercise the complete admit/execute/verify cycle.
