# CAL Experiment 011: numerical witness-carrying evidence

This experiment packages a numerical witness for a small RBF-SVM claim and sends it through CAL.

The builder runs the existing ACO/SMO example and writes:
- `witness.json`: fixed problem, model parameters, dual variables, bias, and reported predictions.
- `proof-manifest.json`: claim scope, checker identity, witness SHA-256, and the declared KKT tolerance.

The verifier does not import the solver. It checks the witness digest, reconstructs predictions,
checks dual feasibility and the equality constraint, calculates the dual objective, and evaluates
the maximum KKT residual. CAL records authorization, package generation, verification, and run
closure.

## Run

From the repository root:

```bash
python -m examples.cal_witness_011.run_demo --output-dir cal-witness-run
pytest tests/test_cal_witness_011.py
```

## What this is — and is not

This is a **finite-precision numerical witness**, not formal proof-carrying code. It shows that a
consumer can receive a claim plus a compact witness and independently check specified numerical
properties. It does not prove that the SMO implementation is correct for arbitrary inputs, that
ACO found a global optimum, or that the model generalizes. The tolerance is explicit and the
checker is ordinary executable code, not a theorem prover or cryptographic proof verifier.

The witness is specific to the declared four-row XOR problem. Extending this to larger models
requires a more general witness schema, numerically robust interval/error bounds, and a separately
audited checker. A CAL PASS records that this particular checker accepted this particular claim;
it is not a universal correctness certificate.
