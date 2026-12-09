"""Independent acceptance checks for the tiny XOR model output."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from cal import TaskSpec, Verdict, VerificationResult


class XOROutputVerifier:
    verifier_id = "example.xor-output-verifier/0.1"

    def verify(
        self, task: TaskSpec, output: Mapping[str, Any]
    ) -> VerificationResult:
        expected = [0, 1, 1, 0]
        predictions = output.get("predictions")
        classes = output.get("classes")
        if (
            task.operation != "train_xor"
            or not isinstance(predictions, list)
            or len(predictions) != 4
            or not isinstance(classes, list)
            or len(classes) != 4
        ):
            return VerificationResult(
                verdict=Verdict.FAIL,
                verifier_id=self.verifier_id,
                reason="Output does not match the expected XOR result schema.",
                evidence={"expected_classes": expected},
            )

        observed_classes = [int(float(value) >= 0.5) for value in predictions]
        confidence = [
            float(value) if target == 1 else 1.0 - float(value)
            for value, target in zip(predictions, expected, strict=True)
        ]
        passed = (
            observed_classes == expected
            and classes == expected
            and all(0.95 <= value <= 1.0 for value in confidence)
        )
        return VerificationResult(
            verdict=Verdict.PASS if passed else Verdict.FAIL,
            verifier_id=self.verifier_id,
            reason=(
                "All four XOR cases are classified correctly with at least 0.95 "
                "confidence."
                if passed
                else "The trained model did not meet the XOR classification threshold."
            ),
            evidence={
                "expected_classes": expected,
                "observed_classes": observed_classes,
                "reported_classes": classes,
                "confidence_by_case": confidence,
                "minimum_confidence": min(confidence),
                "correct_cases": sum(
                    observed == target
                    for observed, target in zip(observed_classes, expected, strict=True)
                ),
            },
        )
