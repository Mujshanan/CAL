"""Independent RBF-SVM certificate checker for the ACO/SMO experiment."""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from cal import TaskSpec, Verdict, VerificationResult

# Deliberately restated here: this verifier does not import solver code or its data.
_X = ((0.0, 0.0), (0.0, 1.0), (1.0, 0.0), (1.0, 1.0))
_Y = (-1, 1, 1, -1)
_NUMERIC_TOL = 1e-8
_KKT_TOL = 5e-2


def _kernel(a: tuple[float, float], b: tuple[float, float], gamma: float) -> float:
    squared_distance = (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2
    return math.exp(-gamma * squared_distance)


class IndependentSMOVerifier:
    """Recompute the SVM decision function and check dual feasibility/KKT residuals."""

    verifier_id = "example.independent-rbf-svm-kkt-verifier/0.1"

    def verify(self, task: TaskSpec, output: Mapping[str, Any]) -> VerificationResult:
        try:
            c_value = float(output["selected_C"])
            gamma = float(output["selected_gamma"])
            bias = float(output["bias"])
            coefficients = [float(value) for value in output["dual_coefficients"]]
            reported_scores = [float(value) for value in output["scores"]]
            reported_classes = output["classes"]
            if (
                task.operation != "optimize_train_svm"
                or len(coefficients) != len(_X)
                or len(reported_scores) != len(_X)
                or len(reported_classes) != len(_X)
                or not all(math.isfinite(v) for v in [c_value, gamma, bias, *coefficients, *reported_scores])
                or c_value <= 0.0
                or gamma <= 0.0
            ):
                raise ValueError("invalid SVM certificate schema or parameter values")
        except (KeyError, TypeError, ValueError, OverflowError):
            return VerificationResult(
                verdict=Verdict.FAIL,
                verifier_id=self.verifier_id,
                reason="The output lacks a finite, correctly sized SVM certificate.",
                evidence={"certificate_valid": False},
            )

        alphas = [abs(value) for value in coefficients]
        signed_labels_valid = all(
            abs(value) <= _NUMERIC_TOL or value * label > 0.0
            for value, label in zip(coefficients, _Y, strict=True)
        )
        dual_equality_residual = abs(sum(coefficients))
        bound_violation = max(
            [0.0, *(max(0.0, -alpha, alpha - c_value) for alpha in alphas)]
        )

        recomputed_scores = [
            sum(
                coefficients[j] * _kernel(_X[j], point, gamma)
                for j in range(len(_X))
            ) + bias
            for point in _X
        ]
        score_residual = max(
            abs(actual - reported)
            for actual, reported in zip(recomputed_scores, reported_scores, strict=True)
        )
        recomputed_classes = [1 if score >= 0.0 else -1 for score in recomputed_scores]
        labels_correct = recomputed_classes == list(_Y)
        reported_classes_match = list(reported_classes) == recomputed_classes

        signed_margins = [label * score for label, score in zip(_Y, recomputed_scores, strict=True)]
        kkt_residuals = []
        for alpha, margin in zip(alphas, signed_margins, strict=True):
            if alpha <= _NUMERIC_TOL:
                residual = max(0.0, 1.0 - margin)
            elif alpha >= c_value - _NUMERIC_TOL:
                residual = max(0.0, margin - 1.0)
            else:
                residual = abs(margin - 1.0)
            kkt_residuals.append(residual)
        max_kkt_residual = max(kkt_residuals, default=math.inf)

        passed = (
            signed_labels_valid
            and dual_equality_residual <= _NUMERIC_TOL
            and bound_violation <= _NUMERIC_TOL
            and score_residual <= _NUMERIC_TOL
            and labels_correct
            and reported_classes_match
            and max_kkt_residual <= _KKT_TOL
        )
        return VerificationResult(
            verdict=Verdict.PASS if passed else Verdict.FAIL,
            verifier_id=self.verifier_id,
            reason=(
                "The verifier independently reconstructed all decision scores and "
                "checked dual feasibility and the soft-margin KKT conditions within "
                "the declared numerical tolerance."
                if passed
                else "The independently reconstructed SVM certificate failed one or more checks."
            ),
            evidence={
                "certificate_valid": True,
                "recomputed_scores": recomputed_scores,
                "reported_score_max_abs_error": score_residual,
                "recomputed_classes": recomputed_classes,
                "labels_correct": labels_correct,
                "dual_equality_residual": dual_equality_residual,
                "dual_bound_violation": bound_violation,
                "signed_dual_labels_valid": signed_labels_valid,
                "max_kkt_residual": max_kkt_residual,
                "kkt_tolerance": _KKT_TOL,
                "dual_coefficients": coefficients,
                "bias": bias,
                "C": c_value,
                "gamma": gamma,
            },
        )
