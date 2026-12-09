# CAL Experiment 004 — Adversarial evidence checks

This experiment probes three failure modes using CAL's existing authorization, artifact-attestation, execution, and evidence-ledger interfaces. It is a regression experiment, not a claim that CAL is a security sandbox or immutable storage system.

## Scenarios

1. **Input mutation after authorization.** A task is authorized against its original input hash. The host-side task input is then changed before dispatch. The engine must reject the mismatch before writing run evidence or dispatching the operation.
2. **Artifact mutation after verification.** A normal fixture run is authorized, artifact-attested, executed, and verified. The test then changes the attested solver file and re-runs the attestation check. The old attestation must fail because the file bytes no longer match.
3. **Interrupted / incomplete evidence.** The ledger receives a run-start event but no execution, verification, RunRecord, or terminal event. The engine must report the run as incomplete and run-closure verification must fail.

## Run

```bash
pytest tests/test_cal_adversarial_evidence_004.py
```

The tests use only the CAL package, pytest, and Python's standard library.

## Interpretation

- Input tampering is rejected by comparing the authorization event's input hash with the task's current input hash.
- Post-verification artifact changes are detectable when the host re-verifies the original ArtifactAttestation against the current file bytes. The already-written ledger does not continuously monitor files.
- Missing terminal records are surfaced by `incomplete_runs()` and `verify_run_closure()`.

## Boundaries

This experiment does not demonstrate prevention of privileged post-run database rewriting, continuous filesystem monitoring, a sandbox, complete mediation of actions outside the CAL host integration, or resistance to an attacker who can replace both artifacts and the trusted reference data. The SQLite hash chain is tamper-evident for retained records under its stated assumptions, not WORM storage. Artifact integrity checks detect changes only when the host invokes verification and still has a trusted original attestation.
