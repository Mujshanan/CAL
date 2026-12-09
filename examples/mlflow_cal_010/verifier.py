"""Independent verifier for MLflow run metadata and evaluation artifacts."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from cal import TaskSpec, Verdict, VerificationResult


def _digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


class MLflowVerifier:
    verifier_id = "example.mlflow-export-independent-verifier/0.1"

    def verify(self, task: TaskSpec, output: dict[str, Any]) -> VerificationResult:
        try:
            export = json.loads(Path(task.inputs["mlflow_export_path"]).read_text(encoding="utf-8"))["run"]
            evaluation_path = Path(task.inputs["evaluation_path"]).resolve()
            evaluation = json.loads(evaluation_path.read_text(encoding="utf-8"))
            model_path = evaluation_path.parent / str(evaluation["model_artifact"])
            info = export["info"]
            data = export["data"]
            metrics = {item["key"]: float(item["value"]) for item in data["metrics"]}
            params = {item["key"]: str(item["value"]) for item in data["params"]}
            tags = {item["key"]: str(item["value"]) for item in data["tags"]}
            labels = [int(value) for value in evaluation["labels"]]
            predictions = [int(value) for value in evaluation["predictions"]]
        except (KeyError, OSError, TypeError, ValueError, json.JSONDecodeError):
            return VerificationResult(
                verdict=Verdict.FAIL,
                verifier_id=self.verifier_id,
                reason="MLflow run export or evaluation artifact is missing or malformed.",
                evidence={},
            )

        if len(labels) != len(predictions) or not labels:
            return VerificationResult(
                verdict=Verdict.FAIL,
                verifier_id=self.verifier_id,
                reason="Evaluation labels and predictions have inconsistent dimensions.",
                evidence={},
            )
        correct = sum(left == right for left, right in zip(labels, predictions, strict=True))
        accuracy = correct / len(labels)
        error_rate = 1.0 - accuracy
        checks = {
            "run_id_matches": str(info.get("run_id")) == str(task.inputs["expected_run_id"]) == output.get("run_id"),
            "experiment_id_matches": str(info.get("experiment_id")) == str(task.inputs["expected_experiment_id"]) == output.get("experiment_id"),
            "run_finished": info.get("status") == "FINISHED" and output.get("status") == "FINISHED",
            "run_name_present": bool(tags.get("mlflow.runName")) and tags.get("mlflow.runName") == output.get("run_name"),
            "model_parameter_matches": params.get("model_type") == "threshold-baseline",
            "dataset_parameter_matches": params.get("dataset_version") == evaluation.get("dataset_version"),
            "accuracy_metric_matches": abs(metrics.get("accuracy", -1.0) - accuracy) <= 1e-12,
            "error_rate_metric_matches": abs(metrics.get("error_rate", -1.0) - error_rate) <= 1e-12,
            "output_metrics_match": output.get("metrics") == metrics,
            "recomputed_accuracy_matches": abs(float(output.get("recomputed_accuracy", -1.0)) - accuracy) <= 1e-12,
            "evaluation_digest_matches": output.get("evaluation_sha256") == _digest(evaluation_path),
            "model_digest_matches": output.get("model_sha256") == _digest(model_path),
            "sample_count_matches": output.get("sample_count") == len(labels),
            "correct_count_matches": output.get("correct_count") == correct,
        }
        passed = all(checks.values())
        return VerificationResult(
            verdict=Verdict.PASS if passed else Verdict.FAIL,
            verifier_id=self.verifier_id,
            reason=(
                "MLflow run metadata and logged metrics agree with independently recomputed "
                "evaluation-artifact results."
                if passed
                else "MLflow run metadata, logged metrics, or evaluation artifact do not agree."
            ),
            evidence={**checks, "recomputed_accuracy": accuracy, "recomputed_error_rate": error_rate},
        )
