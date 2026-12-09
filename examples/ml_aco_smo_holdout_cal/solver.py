"""Deterministic concentric-circles benchmark, ACO tuning, and educational SMO."""
from __future__ import annotations

import hashlib
import json
import math
import random
from collections.abc import Sequence
from typing import Any

C_GRID = (0.5, 1.0, 2.0, 4.0, 8.0)
GAMMA_GRID = (0.5, 1.0, 2.0, 4.0, 8.0)


def make_dataset(seed: int = 2026, per_class: int = 40) -> list[dict[str, Any]]:
    """Generate a reproducible two-class concentric-circles dataset."""
    rng = random.Random(seed)
    rows: list[dict[str, Any]] = []
    for label, radius in ((-1, 0.65), (1, 1.35)):
        points = []
        for index in range(per_class):
            angle = 2.0 * math.pi * (index + 0.31 * rng.random()) / per_class
            noisy_radius = radius + rng.uniform(-0.10, 0.10)
            points.append({
                "id": f"{'inner' if label < 0 else 'outer'}-{index:03d}",
                "x": [round(noisy_radius * math.cos(angle), 10),
                      round(noisy_radius * math.sin(angle), 10)],
                "y": label,
            })
        rng.shuffle(points)
        rows.extend(points)
    return rows


def split_dataset(rows: Sequence[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Stratified deterministic 60/20/20 split, performed within each class."""
    result = {"train": [], "validation": [], "test": []}
    for label in (-1, 1):
        group = [row for row in rows if row["y"] == label]
        result["train"].extend(group[:24])
        result["validation"].extend(group[24:32])
        result["test"].extend(group[32:40])
    for values in result.values():
        values.sort(key=lambda row: row["id"])
    return result


def digest(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def rbf(left: Sequence[float], right: Sequence[float], gamma: float) -> float:
    distance = sum((a - b) ** 2 for a, b in zip(left, right, strict=True))
    return math.exp(-gamma * distance)


def train_smo(
    features: Sequence[Sequence[float]], labels: Sequence[int], c_value: float, gamma: float
) -> dict[str, Any]:
    """Small educational Platt-style SMO implementation for this benchmark."""
    if len(features) != len(labels) or len(features) < 2:
        raise ValueError("features and labels must have equal length >= 2")
    if c_value <= 0 or gamma <= 0 or set(labels) != {-1, 1}:
        raise ValueError("positive C/gamma and both classes are required")
    n = len(features)
    alpha = [0.0] * n
    bias = 0.0
    kernel = [[rbf(features[i], features[j], gamma) for j in range(n)] for i in range(n)]

    def decision(index: int) -> float:
        return sum(alpha[j] * labels[j] * kernel[j][index] for j in range(n)) + bias

    quiet_passes = 0
    iterations = 0
    while quiet_passes < 15 and iterations < 6000:
        changed = 0
        for i in range(n):
            error_i = decision(i) - labels[i]
            violates = (
                labels[i] * error_i < -1e-3 and alpha[i] < c_value - 1e-8
            ) or (labels[i] * error_i > 1e-3 and alpha[i] > 1e-8)
            if not violates:
                continue
            j = max(
                (candidate for candidate in range(n) if candidate != i),
                key=lambda candidate: abs(error_i - (decision(candidate) - labels[candidate])),
            )
            error_j = decision(j) - labels[j]
            old_i, old_j = alpha[i], alpha[j]
            if labels[i] != labels[j]:
                low = max(0.0, old_j - old_i)
                high = min(c_value, c_value + old_j - old_i)
            else:
                low = max(0.0, old_i + old_j - c_value)
                high = min(c_value, old_i + old_j)
            if high - low < 1e-12:
                continue
            eta = 2.0 * kernel[i][j] - kernel[i][i] - kernel[j][j]
            if eta >= 0:
                continue
            alpha[j] = old_j - labels[j] * (error_i - error_j) / eta
            alpha[j] = min(high, max(low, alpha[j]))
            if abs(alpha[j] - old_j) < 1e-6:
                alpha[j] = old_j
                continue
            alpha[i] = old_i + labels[i] * labels[j] * (old_j - alpha[j])
            b1 = (
                bias - error_i
                - labels[i] * (alpha[i] - old_i) * kernel[i][i]
                - labels[j] * (alpha[j] - old_j) * kernel[i][j]
            )
            b2 = (
                bias - error_j
                - labels[i] * (alpha[i] - old_i) * kernel[i][j]
                - labels[j] * (alpha[j] - old_j) * kernel[j][j]
            )
            if 1e-8 < alpha[i] < c_value - 1e-8:
                bias = b1
            elif 1e-8 < alpha[j] < c_value - 1e-8:
                bias = b2
            else:
                bias = 0.5 * (b1 + b2)
            changed += 1
        quiet_passes = quiet_passes + 1 if changed == 0 else 0
        iterations += 1

    support = [
        {"x": list(features[i]), "coefficient": alpha[i] * labels[i]}
        for i in range(n) if alpha[i] > 1e-8
    ]
    return {
        "support_vectors": support,
        "bias": bias,
        "C": c_value,
        "gamma": gamma,
        "iterations": iterations,
        "converged": quiet_passes >= 15,
    }


def predict_score(model: dict[str, Any], point: Sequence[float]) -> float:
    return sum(
        item["coefficient"] * rbf(item["x"], point, model["gamma"])
        for item in model["support_vectors"]
    ) + model["bias"]


def accuracy(model: dict[str, Any], rows: Sequence[dict[str, Any]]) -> float:
    if not rows:
        raise ValueError("cannot score an empty split")
    correct = sum(
        (1 if predict_score(model, row["x"]) >= 0.0 else -1) == row["y"]
        for row in rows
    )
    return correct / len(rows)


def _weighted_index(rng: random.Random, weights: Sequence[float]) -> int:
    threshold = rng.random() * sum(weights)
    running = 0.0
    for index, weight in enumerate(weights):
        running += weight
        if running >= threshold:
            return index
    return len(weights) - 1


def optimize_and_train(inputs: dict[str, Any]) -> dict[str, Any]:
    """Tune on validation only; refit on train+validation; touch test only at the end."""
    rows = make_dataset(int(inputs["dataset_seed"]), int(inputs["points_per_class"]))
    splits = split_dataset(rows)
    train, validation, test = splits["train"], splits["validation"], splits["test"]
    c_grid = tuple(float(v) for v in inputs["C_grid"])
    gamma_grid = tuple(float(v) for v in inputs["gamma_grid"])
    ants, rounds, seed = int(inputs["ants"]), int(inputs["iterations"]), int(inputs["aco_seed"])
    if ants < 1 or rounds < 1 or not c_grid or not gamma_grid:
        raise ValueError("ACO counts and parameter grids must be non-empty and positive")

    rng = random.Random(seed)
    pheromone_c = [1.0] * len(c_grid)
    pheromone_g = [1.0] * len(gamma_grid)
    cache: dict[tuple[float, float], tuple[float, float]] = {}
    trace: list[dict[str, Any]] = []
    best: tuple[float, float, float] | None = None

    for iteration in range(rounds):
        candidates = []
        for ant in range(ants):
            c_value = c_grid[_weighted_index(rng, pheromone_c)]
            gamma = gamma_grid[_weighted_index(rng, pheromone_g)]
            key = (c_value, gamma)
            if key not in cache:
                model = train_smo(
                    [row["x"] for row in train], [row["y"] for row in train], c_value, gamma
                )
                score = accuracy(model, validation)
                cache[key] = (score, float(model["converged"]))
            val_score, converged = cache[key]
            candidates.append((val_score, c_value, gamma))
            trace.append({
                "iteration": iteration + 1, "ant": ant + 1,
                "C": c_value, "gamma": gamma,
                "validation_accuracy": val_score,
                "candidate_training_converged": bool(converged),
            })
        round_best = max(candidates)
        if best is None or round_best[0] > best[0]:
            best = round_best
        pheromone_c = [max(0.05, value * 0.75) for value in pheromone_c]
        pheromone_g = [max(0.05, value * 0.75) for value in pheromone_g]
        pheromone_c[c_grid.index(round_best[1])] += round_best[0] + 0.01
        pheromone_g[gamma_grid.index(round_best[2])] += round_best[0] + 0.01

    assert best is not None
    selected_score, selected_c, selected_gamma = best
    refit = train + validation
    model = train_smo(
        [row["x"] for row in refit], [row["y"] for row in refit], selected_c, selected_gamma
    )
    # This is the first point at which the test split is evaluated.
    test_accuracy = accuracy(model, test)
    return {
        "dataset_digest": digest(rows),
        "split_digests": {name: digest(part) for name, part in splits.items()},
        "split_ids": {name: [row["id"] for row in part] for name, part in splits.items()},
        "split_sizes": {name: len(part) for name, part in splits.items()},
        "selected_C": selected_c,
        "selected_gamma": selected_gamma,
        "best_validation_accuracy": selected_score,
        "search_trace": trace,
        "candidate_evaluations": len(cache),
        "ants": ants,
        "aco_iterations": rounds,
        "final_model": model,
        "final_test_accuracy": test_accuracy,
        "test_correct": round(test_accuracy * len(test)),
        "test_count": len(test),
        "final_training_ids_digest": digest([row["id"] for row in refit]),
    }
