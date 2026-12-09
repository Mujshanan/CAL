"""Build a numerical SVM witness package; training is not part of the checker."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from examples.ml_aco_smo_cal.solver import C_GRID, GAMMA_GRID, optimize_and_train

FEATURES = [[0.0, 0.0], [0.0, 1.0], [1.0, 0.0], [1.0, 1.0]]
LABELS = [-1, 1, 1, -1]
CLAIM_ID = "rbf-svm-four-point-kkt-numerical-witness/0.1"
KKT_LIMIT = 0.15


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_numerical_witness(inputs: dict[str, Any]) -> dict[str, Any]:
    output_dir = Path(inputs["output_dir"]).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    solver_output = optimize_and_train({
        "seed": int(inputs["seed"]),
        "ants": int(inputs["ants"]),
        "iterations": int(inputs["iterations"]),
        "C_grid": list(C_GRID),
        "gamma_grid": list(GAMMA_GRID),
    })
    witness = {
        "schema_version": "0.1",
        "claim_id": CLAIM_ID,
        "problem": {"features": FEATURES, "labels": LABELS, "kernel": "rbf"},
        "model": {
            "C": solver_output["selected_C"],
            "gamma": solver_output["selected_gamma"],
            "dual_alphas": solver_output["dual_alphas"],
            "bias": solver_output["bias"],
            "reported_scores": solver_output["scores"],
            "reported_classes": solver_output["classes"],
        },
        "solver_context": {
            "reported_converged": solver_output["training_converged"],
            "smo_iterations": solver_output["smo_iterations"],
            "aco_candidate_evaluations": solver_output["candidate_evaluations"],
        },
    }
    witness_path = output_dir / "witness.json"
    witness_path.write_text(json.dumps(witness, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    manifest = {
        "schema_version": "0.1",
        "claim_id": CLAIM_ID,
        "claim_scope": (
            "The supplied four-point RBF-SVM model classifies the declared points and "
            "satisfies dual feasibility and KKT residual no greater than the stated tolerance."
        ),
        "witness_file": witness_path.name,
        "witness_sha256": _sha256(witness_path),
        "checker_id": "cal.numerical-witness-checker/0.1",
        "kkt_max_violation": KKT_LIMIT,
        "not_claimed": [
            "global optimality of the ACO hyperparameter search",
            "correctness of the SMO implementation for arbitrary data",
            "out-of-sample generalization",
            "formal proof-carrying code or cryptographic proof"
        ],
    }
    manifest_path = output_dir / "proof-manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {
        "manifest_path": str(manifest_path),
        "witness_path": str(witness_path),
        "witness_sha256": manifest["witness_sha256"],
        "selected_C": solver_output["selected_C"],
        "selected_gamma": solver_output["selected_gamma"],
        "candidate_evaluations": solver_output["candidate_evaluations"],
    }
