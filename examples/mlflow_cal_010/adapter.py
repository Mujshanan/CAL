"""Consume an MLflow runs/get export and bind its metrics to CAL inputs."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def summarize_mlflow_run(inputs: dict[str, Any]) -> dict[str, Any]:
    export_path = Path(inputs["mlflow_export_path"]).resolve()
    evaluation_path = Path(inputs["evaluation_path"]).resolve()
    model_path = evaluation_path.parent / str(
        json.loads(evaluation_path.read_text(encoding="utf-8"))["model_artifact"]
    )
    export = json.loads(export_path.read_text(encoding="utf-8"))["run"]
    info = export["info"]
    data = export["data"]
    metrics = {item["key"]: float(item["value"]) for item in data["metrics"]}
    params = {item["key"]: str(item["value"]) for item in data["params"]}
    tags = {item["key"]: str(item["value"]) for item in data["tags"]}
    evaluation = json.loads(evaluation_path.read_text(encoding="utf-8"))
    labels = [int(value) for value in evaluation["labels"]]
    predictions = [int(value) for value in evaluation["predictions"]]
    if len(labels) != len(predictions) or not labels:
        raise ValueError("evaluation labels and predictions must have equal non-zero length")
    correct = sum(actual == predicted for actual, predicted in zip(labels, predictions, strict=True))
    accuracy = correct / len(labels)
    return {
        "run_id": str(info["run_id"]),
        "experiment_id": str(info["experiment_id"]),
        "status": str(info["status"]),
        "artifact_uri": str(info["artifact_uri"]),
        "run_name": tags.get("mlflow.runName", ""),
        "params": params,
        "metrics": metrics,
        "sample_count": len(labels),
        "correct_count": correct,
        "recomputed_accuracy": accuracy,
        "evaluation_sha256": _sha256(evaluation_path),
        "model_sha256": _sha256(model_path),
    }
