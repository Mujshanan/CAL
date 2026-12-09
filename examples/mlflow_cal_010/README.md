# CAL Experiment 010: MLflow run-export handoff

This experiment demonstrates a narrow interoperability boundary between MLflow Tracking and CAL.

- The input fixture uses the response shape of MLflow's `GET /api/2.0/mlflow/runs/get` endpoint.
- The adapter reads run identity, lifecycle status, parameters, tags, logged metrics, and artifact
  references from the exported run record.
- CAL authorizes the inspection task and records execution, verification, and closure.
- A separate verifier recomputes accuracy and error rate from the evaluation artifact and checks
  them against the metrics recorded in the MLflow run export.
- Regression tests reject altered MLflow metrics and inconsistent evaluation evidence.

## Run

From the repository root:

```bash
python -m examples.mlflow_cal_010.run_demo --output-dir cal-mlflow-run
pytest tests/test_mlflow_cal_010.py
```

No MLflow server or MLflow Python package is required for the offline fixture test. For a live
tracking workflow, obtain the JSON response from the MLflow Runs/Get API and provide the
corresponding downloaded evaluation artifact to the adapter.

## Boundary

This is an MLflow Tracking metadata adapter, not an MLflow replacement. It does not launch
training, log a run, manage experiments, register models, or retrieve artifacts from a remote
store. It checks that an exported run record's identity and metrics agree with a locally supplied
evaluation artifact. A CAL PASS does not establish model quality, fairness, robustness, or
generalization.
