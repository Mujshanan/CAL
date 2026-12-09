# CAL Experiment 002: ACO + SMO

A deliberately tiny, dependency-free binary-classification experiment demonstrating CAL's
execution and evidence interfaces.

- **ACO (Ant Colony Optimization)** searches a discrete grid of SVM hyperparameters: penalty
  parameter `C` and RBF-kernel `gamma`.
- **SMO (Sequential Minimal Optimization)** trains the selected binary RBF-SVM by pairwise
  updates of Lagrange multipliers.
- A separate verifier checks the four XOR labels and the training/search evidence.
- CAL records authorization, execution, verification, and run closure in its evidence ledger.

## Run

From the repository root:

```bash
python -m examples.ml_aco_smo_cal.run_demo --output-dir cal-ml-aco-smo-run
pytest tests/test_ml_aco_smo_cal_example.py
```

The demo uses only the Python standard library plus CAL itself. The repository CI runs the
regression test together with the CAL package and compatibility checks.

## Scope and limitations

This is a four-row synthetic XOR demonstration, not a generalization benchmark. The tiny data
are used for both hyperparameter scoring and final acceptance, so the result does **not**
establish out-of-sample performance. The included SMO routine is a compact educational
implementation, not a replacement for a mature optimized SVM library. ACO searches only the
declared finite parameter grid; its result is not a global-optimality certificate.

A CAL PASS means only that the configured verifier accepted the declared output and the CAL
run closed with valid ledger checks. It does not prove algorithmic correctness for arbitrary
datasets, model safety, or production suitability.
