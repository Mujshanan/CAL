"""Small deterministic regression fit used by the MLflow/CAL experiment."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


def fit(data_path: Path, params_path: Path, model_path: Path) -> dict[str, Any]:
    params = json.loads(params_path.read_text(encoding="utf-8"))
    with data_path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    xs = [float(row[params["feature"]]) for row in rows]
    ys = [float(row[params["target"]]) for row in rows]
    if len(xs) < 2 or len(xs) != len(ys):
        raise ValueError("training data must contain at least two paired rows")
    x_bar = sum(xs) / len(xs)
    y_bar = sum(ys) / len(ys)
    denominator = sum((x - x_bar) ** 2 for x in xs)
    if denominator == 0:
        raise ValueError("feature values must not all be identical")
    slope = sum((x - x_bar) * (y - y_bar) for x, y in zip(xs, ys)) / denominator
    intercept = y_bar - slope * x_bar
    model = {"slope": slope, "intercept": intercept, "feature": params["feature"], "target": params["target"]}
    model_path.write_text(json.dumps(model, sort_keys=True) + "\n", encoding="utf-8")
    return model
