# CAL Experiment 009: DVC lock-file handoff

This experiment demonstrates a narrow integration boundary between DVC and CAL.

- DVC describes a reproducible data stage in `dvc.yaml` and records dependency/output hashes
  in `dvc.lock`.
- A small CAL adapter reads that stage metadata, verifies the materialized dependency and
  output against DVC's MD5 records, and computes SHA-256 digests for the evidence handoff.
- CAL authorizes the inspection task, executes the adapter, and records verification and run
  closure.
- A separate verifier re-reads the DVC metadata and data files, recomputes hashes and dataset
  statistics, and rejects tampering.

## Run

From the repository root:

```bash
python -m examples.ml_dvc_cal_009.run_demo --output-dir cal-dvc-run
pytest tests/test_ml_dvc_cal_009.py
```

The DVC project fixture is under `dvc_project/`. With DVC installed, its stage can be run from
that directory using `dvc repro`. The automated CAL test deliberately does not install or
invoke the DVC CLI; it tests the lock-file handoff and integrity checks without a large optional
dependency or network access.

## Boundary

This is a DVC metadata adapter, not a replacement for DVC's cache, remote storage, pipeline
scheduler, or experiment management. It verifies that the local materialized files match the
declared lock metadata at the time of inspection. It does not prove that DVC itself executed the
stage, that the pipeline command was trustworthy, or that the dataset is scientifically valid.
A valid CAL ledger records the assurance process; it does not make DVC's provenance claims
stronger than the underlying metadata and local files support.
