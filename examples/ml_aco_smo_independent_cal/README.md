# CAL Experiment 008 — Independent RBF-SVM Certificate Verification

## Objective

Strengthen the ACO/SMO demonstration by separating model production from acceptance. The existing ACO + simplified SMO solver remains the producer. A new verifier does not import the solver's dataset, kernel, prediction, or training functions. It restates the four-point XOR benchmark and independently reconstructs the RBF-SVM decision scores from the emitted dual coefficients, bias, and selected kernel parameter.

## What is checked

1. Certificate schema, finite values, positive C and gamma.
2. Dual coefficient signs are compatible with the fixed labels.
3. Equality constraint: sum(alpha_i y_i) is approximately zero.
4. Box constraints: 0 <= alpha_i <= C.
5. Decision scores are independently reconstructed from the RBF kernel and compared with the solver's reported scores.
6. Reconstructed classifications match all four fixed XOR labels.
7. Soft-margin KKT margin conditions are checked with a declared maximum residual tolerance of 0.05.

The verifier's data and kernel implementation are separate from the solver module. The test suite also tampers with dual coefficients and reported scores and expects rejection.

## Important limitations

- This is a small numerical certificate checker, not a formal proof or cryptographic proof.
- The verifier checks the supplied dual solution against primal/dual feasibility and approximate KKT conditions; it does not independently rerun ACO or SMO.
- The benchmark has four synthetic points. It provides no evidence of out-of-sample generalization.
- A tolerance of 0.05 is an engineering acceptance threshold, not exact optimality.
- Producer and verifier run in the same Python process and trust the CAL runtime, Python interpreter, and imported CAL package. This is not an adversarial isolation boundary.
- The solver's search objective is not independently certified as globally optimal.
- CAL PASS means this specific verifier accepted this specific certificate and the CAL run closed correctly. It does not establish general model correctness, fairness, robustness, safety, or production suitability.

## Run

```bash
python -m examples.ml_aco_smo_independent_cal.run_demo
pytest -q tests/test_ml_aco_smo_independent_cal.py
```

The run writes a SQLite CAL evidence ledger and a JSON summary to the selected output directory.
