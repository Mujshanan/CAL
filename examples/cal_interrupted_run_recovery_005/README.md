# CAL Experiment 005 — Interrupted-run recovery

This experiment tests durable discovery and controlled retry after an interrupted run.

## Scenario

1. Write a `cal.run.started` marker for an attempt that never records execution or closure.
2. Close the ledger to simulate process termination.
3. Open the same SQLite ledger from a new engine instance.
4. Discover the incomplete attempt without dispatching any operation.
5. Make an explicit host-side retry decision and obtain fresh authorization.
6. Execute the retry as a new run with a new run ID.
7. Verify that the new attempt closes successfully while the original attempt remains visible and unresolved.

## Run

```bash
pytest tests/test_cal_interrupted_run_recovery_005.py
```

## What this establishes

- The ledger persists an interrupted start marker across engine/ledger reopen.
- `incomplete_runs()` can identify the unresolved attempt after restart.
- Discovery alone does not re-execute the operation.
- An explicitly requested retry receives a distinct run ID and fresh authorization.
- A successful retry does not overwrite or silently close the original attempt.

## Critical recovery boundary

An incomplete run does **not** prove that the operation never happened. The process may have performed an external side effect and crashed before recording completion. Therefore CAL must not blindly retry arbitrary operations. The host application must classify retry safety, use idempotency keys or reconcile external state, and obtain any required fresh authorization. This experiment uses a harmless deterministic fixture and does not provide a general transaction or exactly-once execution guarantee.

## Scope

No automatic retry scheduler, distributed lock, external side-effect reconciliation, or exactly-once guarantee is added. This is a recovery-evidence experiment using the existing CAL ledger and engine interfaces.
