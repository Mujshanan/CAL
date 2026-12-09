# CAL Experiment 003 — ACO + SMO with an untouched holdout set

This example tests whether a CAL-governed workflow can distinguish a completed model-training run from a result that passes independent acceptance checks.

## Workflow

1. Generate a deterministic, synthetic two-class concentric-circles dataset.
2. Make stratified, disjoint training, validation, and test splits (48/16/16 rows).
3. ACO selects the RBF-SVM parameters using training fits scored on validation data only.
4. Refit the selected model on training + validation data.
5. Evaluate the final model on the test split, which is not used by ACO or model fitting.
6. An independent verifier regenerates the dataset and splits, checks their digests and membership, checks the ACO trace for test metrics, checks final support-vector membership, and independently recomputes test predictions and accuracy.
7. CAL records authorization, execution, verification, and run closure evidence.

## Run

```bash
python -m examples.ml_aco_smo_holdout_cal.run_demo --output-dir cal-ml-aco-smo-holdout-run
pytest tests/test_ml_aco_smo_holdout_cal.py
```

The example uses the Python standard library plus CAL; it does not require NumPy or scikit-learn.

## Acceptance criteria

- The canonical dataset and all three split digests match independently regenerated values.
- Split memberships are disjoint and match the canonical deterministic split.
- ACO trace contains validation scores and no test-set metrics.
- Final support vectors come only from the train+validation pool.
- The verifier independently recomputes the test score and requires at least 0.80 accuracy.
- Final SMO reports convergence, and CAL ledger integrity and run closure checks pass.

## Limitations

This is a small synthetic software-verification benchmark, not a meaningful estimate of real-world generalization. The dataset is generated from a simple radial rule; the verifier and solver share a published deterministic data specification, and the trace inspection cannot prove absence of every possible hidden information flow. The SMO implementation is educational and intentionally small. ACO searches a finite grid and does not establish global optimality. CAL PASS means the configured verifier accepted this run and CAL's configured evidence checks passed; it does not prove general model correctness, robustness, security, or production suitability.
