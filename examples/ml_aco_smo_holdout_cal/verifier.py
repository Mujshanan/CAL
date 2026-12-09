"""Independent verifier for split integrity and untouched holdout evaluation."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from cal import TaskSpec, Verdict, VerificationResult

from examples.ml_aco_smo_holdout_cal.solver import digest, make_dataset, split_dataset


def _independent_score(model: Mapping[str, Any], point: list[float]) -> float:
    gamma = float(model["gamma"])
    total = float(model["bias"])
    for support in model["support_vectors"]:
        vector = support["x"]
        distance = sum((a - b) ** 2 for a, b in zip(vector, point, strict=True))
        total += float(support["coefficient"]) * __import__("math").exp(-gamma * distance)
    return total


class HoldoutVerifier:
    verifier_id = "example.aco-smo-holdout-verifier/0.1"

    def verify(self, task: TaskSpec, output: Mapping[str, Any]) -> VerificationResult:
        rows = make_dataset(
            int(task.inputs["dataset_seed"]), int(task.inputs["points_per_class"])
        )
        splits = split_dataset(rows)
        expected_ids = {name: [row["id"] for row in part] for name, part in splits.items()}
        reasons = []
        if output.get("dataset_digest") != digest(rows):
            reasons.append("dataset digest mismatch")
        if output.get("split_digests") != {
            name: digest(part) for name, part in splits.items()
        }:
            reasons.append("split digest mismatch")
        if output.get("split_ids") != expected_ids:
            reasons.append("split membership mismatch")
        id_sets = [set(expected_ids[name]) for name in ("train", "validation", "test")]
        if any(id_sets[i] & id_sets[j] for i in range(3) for j in range(i + 1, 3)):
            reasons.append("split overlap detected")

        trace = output.get("search_trace")
        if not isinstance(trace, list) or not trace:
            reasons.append("missing ACO validation search trace")
        else:
            for item in trace:
                if "test_accuracy" in item or "test_score" in item or "test_predictions" in item:
                    reasons.append("test-set information appears in ACO search trace")
                    break
                if "validation_accuracy" not in item:
                    reasons.append("ACO trace lacks validation-only score")
                    break

        model = output.get("final_model")
        if not isinstance(model, Mapping):
            reasons.append("missing final model")
            model = {}
        allowed_training = {
            tuple(row["x"]) for row in splits["train"] + splits["validation"]
        }
        support_vectors = model.get("support_vectors", [])
        if not isinstance(support_vectors, list) or not support_vectors:
            reasons.append("final model has no support vectors")
        elif any(tuple(item.get("x", [])) not in allowed_training for item in support_vectors):
            reasons.append("final model contains a support vector outside train+validation")

        try:
            c_value = float(output["selected_C"])
            gamma = float(output["selected_gamma"])
            if c_value not in tuple(float(v) for v in task.inputs["C_grid"]):
                reasons.append("selected C is outside the declared search grid")
            if gamma not in tuple(float(v) for v in task.inputs["gamma_grid"]):
                reasons.append("selected gamma is outside the declared search grid")
            if float(model["C"]) != c_value or float(model["gamma"]) != gamma:
                reasons.append("final model parameters do not match selected parameters")
            predictions = [
                1 if _independent_score(model, row["x"]) >= 0.0 else -1
                for row in splits["test"]
            ]
            correct = sum(
                prediction == row["y"]
                for prediction, row in zip(predictions, splits["test"], strict=True)
            )
            measured = correct / len(splits["test"])
            reported = float(output["final_test_accuracy"])
            if abs(measured - reported) > 1e-12:
                reasons.append("reported test accuracy does not match independent recomputation")
            if output.get("test_count") != len(splits["test"]) or output.get("test_correct") != correct:
                reasons.append("reported test counts do not match independent recomputation")
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            reasons.append("model metrics or hyperparameters are malformed")
            measured = 0.0
            correct = 0

        expected_refit_ids = [
            row["id"] for row in splits["train"] + splits["validation"]
        ]
        if output.get("final_training_ids_digest") != digest(expected_refit_ids):
            reasons.append("final model training membership digest mismatch")
        if model.get("converged") is not True:
            reasons.append("final SMO training did not report convergence")
        if measured < 0.80:
            reasons.append("holdout accuracy is below the 0.80 acceptance threshold")

        passed = not reasons
        return VerificationResult(
            verdict=Verdict.PASS if passed else Verdict.FAIL,
            verifier_id=self.verifier_id,
            reason=(
                "Split integrity, validation-only ACO trace, final training membership, "
                "independent holdout metrics, and SMO convergence checks passed."
                if passed else "; ".join(dict.fromkeys(reasons))
            ),
            evidence={
                "dataset_digest": digest(rows),
                "split_sizes": {name: len(part) for name, part in splits.items()},
                "selected_C": output.get("selected_C"),
                "selected_gamma": output.get("selected_gamma"),
                "independently_recomputed_test_accuracy": measured,
                "test_correct": correct,
                "test_count": len(splits["test"]),
                "acceptance_threshold": 0.80,
                "checks_passed": passed,
                "rejection_reasons": list(dict.fromkeys(reasons)),
            },
        )
