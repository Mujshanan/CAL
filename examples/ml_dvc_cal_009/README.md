# CAL Experiment 009: DVC pipeline execution and evidence handoff

This experiment executes a real DVC stage before CAL inspects its outputs.

- DVC repro executes the prepare stage from dvc.yaml.
- The stage declares raw.csv and prepare.py as dependencies; the lock records hashes for both.
- A CAL adapter checks every declared dependency and the materialized output against dvc.lock.
- A separate verifier independently re-reads the pipeline, lock, dependency files, output bytes, and dataset summary.
- CAL records authorization, adapter execution, verification, and run closure.

## Run

Install the optional DVC integration dependency and development tools:

    python -m pip install -e ".[dev,dvc]"
    python -m examples.ml_dvc_cal_009.run_demo --output-dir cal-dvc-run
    pytest tests/test_ml_dvc_cal_009.py

The demo copies the fixture into its output workspace, runs dvc repro there, then performs the CAL handoff. Tests include a cache-invalidation probe: changing only prepare.py must cause DVC to rerun the stage and update its lock dependency hash.

## Boundary and limitations

This is a small DVC integration experiment, not a replacement for DVC's cache, remote storage, scheduler, or experiment management. It demonstrates that DVC executes the declared stage and that the local dependency/output files agree with the generated lock at inspection time. It does not prove that the stage code is scientifically valid, that a remote cache is trustworthy, or that all dynamic/runtime dependencies have been declared. The verifier is separately implemented from the adapter but shares the DVC pipeline and lock-file formats; it is not a formal proof of DVC correctness.

A valid CAL ledger records this bounded assurance process. It does not turn DVC metadata into proof of scientific correctness or general model quality.
