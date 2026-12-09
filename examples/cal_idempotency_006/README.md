# CAL Experiment 006 — Idempotency after an ambiguous crash

This experiment tests the recovery gap left open by Experiment 005: an external
operation may commit successfully, then the host process may terminate before CAL
records `cal.execution.completed`.

## Scenario

1. CAL records a run start.
2. A host adapter sends an operation to a simulated external system.
3. The external system commits the operation under a stable idempotency key.
4. The process crashes before returning the result to CAL.
5. A new process reopens the CAL ledger and discovers the incomplete attempt.
6. The host retries with the same idempotency key.
7. The external system returns its original receipt without applying the effect twice.
8. CAL records the retry as a separate run with a distinct run ID.

## Run

```bash
pytest tests/test_cal_idempotency_006.py
```

## What this establishes

- CAL can retain an incomplete attempt after an ambiguous crash.
- The external adapter can deduplicate a repeated request using a stable key.
- Reusing a key with a different payload is rejected.
- A retry is a new CAL run, while the external effect remains a single logical operation.
- The original incomplete CAL attempt remains visible; the retry does not rewrite its history.
- Identical immutable artifact, runtime, and authorization evidence is persisted only once per task, allowing repeated attempts to reference the same evidence without duplicate closure records.

## Boundary and limitations

This is a host-adapter demonstration, **not a new CAL idempotency feature**.
CAL does not itself guarantee exactly-once execution, deduplicate external effects,
or know whether an external operation committed before a crash.

The example's SQLite external store models a service with native idempotency-key
support and an atomic key/effect commit. Real integrations must use the target
service's documented idempotency mechanism or reconcile authoritative external
state. A locally generated key alone is insufficient if the remote service ignores it.

The follow-on retry-closure fix makes persistence of identical artifact, runtime,
and authorization evidence idempotent. Distinct evidence payloads remain separate
events. This does not provide exactly-once external execution; it only prevents
duplicate identical evidence records from invalidating a later run's closure.

The example also does not cover distributed races across independent services,
key expiry, partial multi-service workflows, or external systems without durable
deduplication. The simulated crash is a process-level exception derived from
`BaseException`, intentionally bypassing CAL's ordinary adapter-exception handling.
