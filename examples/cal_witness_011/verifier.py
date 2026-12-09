"""Independent numerical witness checker; does not import the SMO solver."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

from cal import TaskSpec, Verdict, VerificationResult

_FEATURES = ((0.0, 0.0), (0.0, 1.0), (1.0, 0.0), (1.0, 1.0))
_LABELS = (-1, 1, 1, -1)
_CLAIM_ID = "rbf-svm-four-point-kkt-numerical-witness/0.1"
_KKT_LIMIT = 0.15


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _kernel(left: tuple[float, ...], right: tuple[float, ...], gamma: float) -> float:
    return math.exp(-gamma * sum((x - y) ** 2 for x, y in zip(left, right, strict=True)))


def check_proof_package(manifest_path: str | Path, witness_path: str | Path) -> dict[str, Any]:
    manifest_file = Path(manifest_path).resolve()
    witness_file = Path(witness_path).resolve()
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        witness = json.loads(witness_file.read_text(encoding="utf-8"))
        model = witness["model"]
        c_value = float(model["C"])
        gamma = float(model["gamma"])
        bias = float(model["bias"])
        alphas = [float(value) for value in model["dual_alphas"]]
        reported_scores = [float(value) for value in model["reported_scores"]]
        reported_classes = list(model["reported_classes"])
        tolerance = float(manifest["kkt_max_violation"])
    except (KeyError, OSError, TypeError, ValueError, json.JSONDecodeError, OverflowError):
        return {"valid": False, "reason": "Proof manifest or witness is missing or malformed."}

    digest_matches = _sha256(witness_file) == manifest.get("witness_sha256")
    claim_matches = (
        manifest.get("claim_id") == _CLAIM_ID
        and witness.get("claim_id") == _CLAIM_ID
        and manifest.get("witness_file") == witness_file.name
        and tolerance == _KKT_LIMIT
    )
    problem = witness.get("problem", {})
    problem_matches = (
        problem.get("features") == [list(point) for point in _FEATURES]
        and problem.get("labels") == list(_LABELS)
        and problem.get("kernel") == "rbf"
    )
    numbers = [c_value, gamma, bias, tolerance, *alphas, *reported_scores]
    finite = all(math.isfinite(value) for value in numbers)
    dimensions = len(alphas) == 4 and len(reported_scores) == 4
    positive_parameters = c_value > 0.0 and gamma > 0.0 and tolerance >= 0.0
    if not (
        digest_matches and claim_matches and problem_matches and finite
        and dimensions and positive_parameters
    ):
        return {
            "valid": False,
            "reason": "Digest, claim, problem, finite-value, or witness-dimension check failed.",
            "witness_digest_matches": digest_matches,
            "claim_matches": claim_matches,
            "problem_matches": problem_matches,
            "finite_values": finite,
            "dimensions_match": dimensions,
            "positive_parameters": positive_parameters,
        }

    lower_violation = max(0.0, max(-value for value in alphas))
    upper_violation = max(0.0, max(value - c_value for value in alphas))
    equality_residual = abs(sum(alpha * label for alpha, label in zip(alphas, _LABELS, strict=True)))
    kernel_matrix = [[_kernel(left, right, gamma) for right in _FEATURES] for left in _FEATURES]
    scores = [
        sum(alphas[j] * _LABELS[j] * kernel_matrix[j][i] for j in range(4)) + bias
        for i in range(4)
    ]
    score_residual = max(abs(left - right) for left, right in zip(scores, reported_scores, strict=True))
    classes = [1 if score >= 0.0 else -1 for score in scores]
    margins = [label * score for label, score in zip(_LABELS, scores, strict=True)]
    kkt = []
    for alpha, margin in zip(alphas, margins, strict=True):
        if alpha <= 1e-7:
            violation = max(0.0, 1.0 - margin)
        elif alpha >= c_value - 1e-7:
            violation = max(0.0, margin - 1.0)
        else:
            violation = abs(margin - 1.0)
        kkt.append(violation)
    max_kkt = max(kkt)
    dual_objective = sum(alphas) - 0.5 * sum(
        alphas[i] * alphas[j] * _LABELS[i] * _LABELS[j] * kernel_matrix[i][j]
        for i in range(4) for j in range(4)
    )
    constraints_ok = max(lower_violation, upper_violation, equality_residual) <= 1e-5
    passed = (
        constraints_ok
        and classes == list(_LABELS)
        and reported_classes == list(_LABELS)
        and score_residual <= 1e-6
        and max_kkt <= tolerance
        and witness.get("solver_context", {}).get("reported_converged") is True
    )
    return {
        "valid": passed,
        "reason": "Numerical witness accepted." if passed else "Numerical witness failed one or more checks.",
        "witness_digest_matches": digest_matches,
        "claim_matches": claim_matches,
        "problem_matches": problem_matches,
        "dual_constraints_ok": constraints_ok,
        "dual_lower_box_violation": lower_violation,
        "dual_upper_box_violation": upper_violation,
        "dual_equality_residual": equality_residual,
        "reconstructed_classes": classes,
        "score_reconstruction_max_abs_error": score_residual,
        "max_kkt_violation": max_kkt,
        "kkt_acceptance_limit": tolerance,
        "dual_objective": dual_objective,
    }


class NumericalWitnessVerifier:
    verifier_id = "cal.numerical-witness-verifier/0.1"

    def verify(self, task: TaskSpec, output: dict[str, Any]) -> VerificationResult:
        result = check_proof_package(output.get("manifest_path", ""), output.get("witness_path", ""))
        passed = result.get("valid") is True
        return VerificationResult(
            verdict=Verdict.PASS if passed else Verdict.FAIL,
            verifier_id=self.verifier_id,
            reason=str(result.get("reason", "Numerical witness rejected.")),
            evidence=result,
        )
