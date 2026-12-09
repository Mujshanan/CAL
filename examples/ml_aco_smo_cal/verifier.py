"""Independent acceptance checks for the ACO + SMO SVM experiment."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from cal import TaskSpec, Verdict, VerificationResult


class ACOSMOVerifier:
    verifier_id = "example.aco-smo-xor-verifier/0.1"

    def verify(self, task: TaskSpec, output: Mapping[str, Any]) -> VerificationResult:
        expected = [-1, 1, 1, -1]
        scores = output.get("scores")
        classes = output.get("classes")
        valid_schema = (
            task.operation == "optimize_train_svm"
            and isinstance(scores, list)
            and len(scores) == 4
            and isinstance(classes, list)
            and len(classes) == 4
        )
        if not valid_schema:
            return VerificationResult(
                verdict=Verdict.FAIL,
                verifier_id=self.verifier_id,
                reason="Output does not match the four-case binary SVM schema.",
                evidence={"expected_classes": expected},
            )

        observed = [1 if float(value) >= 0.0 else -1 for value in scores]
        correct = sum(a == b for a, b in zip(observed, expected, strict=True))
        c_value = float(output.get("selected_C", 0.0))
        gamma = float(output.get("selected_gamma", 0.0))
        passed = (
            observed == expected
            and classes == expected
            and 0.5 <= c_value <= 16.0
            and 0.25 <= gamma <= 8.0
            and output.get("training_converged") is True
            and int(output.get("candidate_evaluations", 0)) >= 1
        )
        return VerificationResult(
            verdict=Verdict.PASS if passed else Verdict.FAIL,
            verifier_id=self.verifier_id,
            reason=(
                "The selected RBF-SVM classifies all four XOR cases; the SMO "
                "training loop reports convergence and the ACO search is evidenced."
                if passed
                else "The ACO/SMO output failed one or more independent acceptance checks."
            ),
            evidence={
                "expected_classes": expected,
                "observed_classes": observed,
                "correct_cases": correct,
                "selected_C": c_value,
                "selected_gamma": gamma,
                "training_converged": output.get("training_converged"),
                "candidate_evaluations": output.get("candidate_evaluations"),
            },
        )
