"""Evaluation routine; its source digest is part of the candidate identity."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


def evaluate(data_path: Path, model_path: Path, metrics_path: Path) -> dict[str, Any]:
    model = json.loads(model_path.read_text(encoding="utf-8"))
    with data_path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    errors = [
        float(row[model["target"]]) - (model["slope"] * float(row[model["feature"]]) + model["intercept"])
        for row in rows
    ]
    metrics = {"mae": sum(abs(error) for error in errors) / len(errors), "row_count": len(rows)}
    metrics_path.write_text(json.dumps(metrics, sort_keys=True) + "\n", encoding="utf-8")
    return metrics
