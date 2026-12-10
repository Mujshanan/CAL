# MLflow + CAL candidate-bound evidence (Exp010)

This experiment asks a narrow question:

> Can CAL distinguish a historically successful MLflow run from verification evidence that is still valid for the current computational candidate?

MLflow remains the experiment tracker. It records parameters, metrics, run status, tags, and artifacts. CAL adds a separate candidate identity and fail-closed evidence-validity decision.

## Run

Install the optional experiment dependencies from the repository root:

~~~bash
python -m pip install -e ".[dev,mlflow]"
python -m examples.mlflow_cal_010.run_demo --output-dir ./cal-mlflow-run
~~~

The example fits a tiny deterministic ordinary-least-squares model, evaluates it, records the run in a local SQLite-backed MLflow tracking store, and logs the model, metrics, and candidate manifest as artifacts.

## Candidate scope

The candidate inventory hashes:
- training data and parameter configuration;
- training, evaluation, and independent-verifier source files;
- model and evaluation artifacts;
- Python, MLflow, and platform runtime fingerprint;
- CAL candidate and evidence-validity implementation files.

The example explicitly attests a bounded scope named `mlflow-linear-regression-training-and-evaluation-v1`. This is a caller assertion for the experiment, not proof that every runtime dependency, native library, file access, external service, or execution behavior has been captured.

## What the checks demonstrate

- The MLflow run reaches `FINISHED`.
- A separately reconstructed candidate manifest reproduces the candidate ID.
- The independent verifier checks MLflow run status, tags, parameters, metrics, and logged model/metrics artifact digests.
- CAL marks the original evidence `VALID` against the unchanged candidate.
- A changed evaluation-source digest makes the evidence `STALE`, even though MLflow continues to report the historical run as `FINISHED`.
- Mutating the MLflow candidate tag or a metric is detected by the independent verifier.

## Boundaries

This is an integration experiment, not a claim that MLflow is unsafe or that CAL provides cryptographic protection for the MLflow tracking database. MLflow's stored run metadata and artifacts remain under the tracking store's access controls. The candidate inventory is only as complete as its explicitly declared scope. A hash establishes byte identity, not source authenticity, model correctness, data quality, generalization, or engineering validity.

The tiny four-row dataset is a plumbing fixture, not a meaningful ML benchmark. It makes no claim about predictive performance or statistical generalization.
