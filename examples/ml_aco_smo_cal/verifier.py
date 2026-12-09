"""Independent mathematical reconstruction checks for the tiny RBF-SVM."""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from cal import TaskSpec, Verdict, VerificationResult

# Deliberately duplicated here: verifier does not import the solver or its dataset.
_FEATURES = ((0.0, 0.0), (0.0, 1.0), (1.0, 0.0), (1.0, 1.0))
_LABELS = (-1, 1, 1, -1)
_KKT_LIMIT = 0.15
_NUMERIC_TOL = 1e-7


def _kernel(left: Sequence[float], right: Sequence[float], gamma: float) -> float:
    squared_distance = sum((x - y) ** 2 for x, y in zip(left, right, strict=True))
    return math.exp(-gamma * squared_distance)


def _fail(reason: str, evidence: Mapping[str, Any] | None = None) -> VerificationResult:
    return VerificationResult(
        verdict=Verdict.FAIL,
        verifier_id="example.aco-smo-independent-verifier/0.2",
        reason=reason,
        evidence=dict(evidence or {}),
    )


class ACOSMOVerifier:
    """Rebuild scores, dual feasibility, objective and KKT residual from alpha/bias."""

    verifier_id = "example.aco-smo-independent-verifier/0.2"

    def verify(self, task: TaskSpec, output: Mapping[str, Any]) -> VerificationResult:
        if task.operation != "optimize_train_svm":
            return _fail("Unexpected task operation.")

        try:
            c_value = float(output["selected_C"])
            gamma = float(output["selected_gamma"])
            bias = float(output["bias"])
            alphas = [float(value) for value in output["dual_alphas"]]
            reported_scores = [float(value) for value in output["scores"]]
            reported_classes = list(output["classes"])
            trace = output["search_trace"]
            expected_trace_size = int(task.inputs["ants"]) * int(task.inputs["iterations"])
            c_grid = [float(value) for value in task.inputs["C_grid"]]
            gamma_grid = [float(value) for value in task.inputs["gamma_grid"]]
        except (KeyError, TypeError, ValueError, OverflowError):
            return _fail("Required SVM model or ACO evidence is missing or malformed.")

        finite_values = [c_value, gamma, bias, *alphas, *reported_scores]
        if not all(math.isfinite(value) for value in finite_values):
            return _fail("Model contains a non-finite numeric value.")
        if len(alphas) != len(_FEATURES) or len(reported_scores) != len(_FEATURES):
            return _fail("Model dimensions do not match the fixed four-row XOR contract.")
        if c_value not in c_grid or gamma not in gamma_grid:
            return _fail("Selected hyperparameters are outside the authorized task grids.")
        if len(trace) != expected_trace_size or not isinstance(trace, list):
            return _fail("ACO trace length does not match the authorized ant/iteration budget.")

        lower_box = max(0.0, max(-alpha for alpha in alphas))
        upper_box = max(0.0, max(alpha - c_value for alpha in alphas))
        equality_residual = abs(sum(alpha * label for alpha, label in zip(
            alphas, _LABELS, strict=True
        )))
        if max(lower_box, upper_box, equality_residual) > 1e-5:
            return _fail("SVM dual variables violate box or equality constraints.", {
                "lower_box_violation": lower_box,
                "upper_box_violation": upper_box,
                "equality_residual": equality_residual,
            })

        kernel_matrix = [
            [_kernel(_FEATURES[i], _FEATURES[j], gamma) for j in range(4)]
            for i in range(4)
        ]
        reconstructed_scores = [
            sum(
                alphas[j] * _LABELS[j] * kernel_matrix[j][i]
                for j in range(4)
            ) + bias
            for i in range(4)
        ]
        score_residual = max(
            abs(actual - reported)
            for actual, reported in zip(reconstructed_scores, reported_scores, strict=True)
        )
        observed_classes = [1 if value >= 0.0 else -1 for value in reconstructed_scores]
        classification_ok = observed_classes == list(_LABELS) and reported_classes == list(_LABELS)

        margins = [
            label * score
            for label, score in zip(_LABELS, reconstructed_scores, strict=True)
        ]
        kkt_violations = []
        for alpha, margin in zip(alphas, margins, strict=True):
            if alpha <= _NUMERIC_TOL:
                violation = max(0.0, 1.0 - margin)
            elif alpha >= c_value - _NUMERIC_TOL:
                violation = max(0.0, margin - 1.0)
            else:
                violation = abs(margin - 1.0)
            kkt_violations.append(violation)
        max_kkt_violation = max(kkt_violations)

        dual_objective = sum(alphas) - 0.5 * sum(
            alphas[i] * alphas[j] * _LABELS[i] * _LABELS[j] * kernel_matrix[i][j]
            for i in range(4) for j in range(4)
        )
        trace_valid = True
        seen = set()
        for item in trace:
            if not isinstance(item, Mapping):
                trace_valid = False
                break
            try:
                key = (int(item["iteration"]), int(item["ant"]))
                trace_c = float(item["C"])
                trace_gamma = float(item["gamma"])
                objective = float(item["objective"])
            except (KeyError, TypeError, ValueError, OverflowError):
                trace_valid = False
                break
            if (
                key in seen
                or not (1 <= key[0] <= int(task.inputs["iterations"]))
                or not (1 <= key[1] <= int(task.inputs["ants"]))
                or trace_c not in c_grid
                or trace_gamma not in gamma_grid
                or not math.isfinite(objective)
            ):
                trace_valid = False
                break
            seen.add(key)

        passed = (
            classification_ok
            and score_residual <= 1e-6
            and max_kkt_violation <= _KKT_LIMIT
            and trace_valid
            and output.get("training_converged") is True
        )
        evidence = {
            "expected_classes": list(_LABELS),
            "reconstructed_classes": observed_classes,
            "score_reconstruction_max_abs_error": score_residual,
            "dual_equality_residual": equality_residual,
            "dual_box_violation": max(lower_box, upper_box),
            "dual_objective": dual_objective,
            "max_kkt_violation": max_kkt_violation,
            "kkt_acceptance_limit": _KKT_LIMIT,
            "aco_trace_entries": len(trace),
            "aco_trace_valid": trace_valid,
            "training_converged_reported": output.get("training_converged"),
        }
        return VerificationResult(
            verdict=Verdict.PASS if passed else Verdict.FAIL,
            verifier_id=self.verifier_id,
            reason=(
                "Independent reconstruction matched all four predictions and met " 
                "the configured SVM dual-feasibility and KKT residual checks."
                if passed
                else "Independent SVM reconstruction, KKT, or ACO evidence checks failed."
            ),
            evidence=evidence,
        )
