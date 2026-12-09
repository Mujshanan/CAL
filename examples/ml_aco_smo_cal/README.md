# CAL Experiment 002: ACO + SMO, with Experiment 008 verification

A deliberately tiny, dependency-free binary-classification experiment demonstrating CAL's
execution and evidence interfaces.

- **ACO (Ant Colony Optimization)** searches a discrete grid of SVM hyperparameters: penalty
  parameter `C` and RBF-kernel `gamma`.
- **SMO (Sequential Minimal Optimization)** trains the selected binary RBF-SVM by pairwise
  updates of Lagrange multipliers.
- CAL records authorization, execution, verification, and run closure in its evidence ledger.

## Independent verification added in Experiment 008

The verifier does not import the solver. It reconstructs the four training scores from the
reported dual variables, labels, RBF kernel, and bias. It then checks:

1. Reconstructed scores match the solver-reported scores.
2. Predicted classes match the four declared XOR labels.
3. SVM dual variables satisfy box constraints and the equality constraint.
4. The independently calculated dual objective and maximum KKT residual are recorded.
5. The KKT residual is no greater than the configured demonstration limit (0.15).
6. The selected hyperparameters and ACO trace fit the authorized task grids and run budget.

Regression tests tamper with reported scores, dual variables, and selected hyperparameters to
confirm that the verifier rejects inconsistent evidence.

This is an independent reconstruction of the supplied model parameters, not an independent
reimplementation of the SMO optimizer and not a formal proof of global convergence. The verifier
and solver share the declared four-row problem specification, so this is not a fully independent
data provenance chain.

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
