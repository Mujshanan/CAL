"""Dependency-free ACO hyperparameter search and tiny RBF-SVM trained by SMO."""
from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from typing import Any

DATA = (
    ((0.0, 0.0), -1),
    ((0.0, 1.0), 1),
    ((1.0, 0.0), 1),
    ((1.0, 1.0), -1),
)
C_GRID = (0.5, 1.0, 2.0, 4.0, 8.0, 16.0)
GAMMA_GRID = (0.25, 0.5, 1.0, 2.0, 4.0, 8.0)


def _rbf(left: Sequence[float], right: Sequence[float], gamma: float) -> float:
    distance = sum((a - b) ** 2 for a, b in zip(left, right, strict=True))
    return math.exp(-gamma * distance)


def train_smo(
    features: Sequence[Sequence[float]],
    labels: Sequence[int],
    c_value: float,
    gamma: float,
) -> dict[str, Any]:
    """Train a binary RBF SVM using the simplified Platt SMO pair-update method."""
    if len(features) != len(labels) or len(features) < 2:
        raise ValueError("features and labels must have equal length >= 2")
    if c_value <= 0 or gamma <= 0 or set(labels) != {-1, 1}:
        raise ValueError("C and gamma must be positive and both classes must be present")

    count = len(features)
    alpha = [0.0] * count
    bias = 0.0
    kernel = [
        [_rbf(features[i], features[j], gamma) for j in range(count)]
        for i in range(count)
    ]

    def decision_at(index: int) -> float:
        return sum(
            alpha[j] * labels[j] * kernel[j][index] for j in range(count)
        ) + bias

    passes_without_change = 0
    iterations = 0
    max_passes = 20
    max_iterations = 10000
    tolerance = 1e-3

    while passes_without_change < max_passes and iterations < max_iterations:
        changed = 0
        for i in range(count):
            error_i = decision_at(i) - labels[i]
            violates = (
                labels[i] * error_i < -tolerance and alpha[i] < c_value - 1e-8
            ) or (labels[i] * error_i > tolerance and alpha[i] > 1e-8)
            if not violates:
                continue

            candidates = [j for j in range(count) if j != i]
            j = max(candidates, key=lambda item: abs(error_i - (decision_at(item) - labels[item])))
            error_j = decision_at(j) - labels[j]
            old_i, old_j = alpha[i], alpha[j]

            if labels[i] != labels[j]:
                lower = max(0.0, old_j - old_i)
                upper = min(c_value, c_value + old_j - old_i)
            else:
                lower = max(0.0, old_i + old_j - c_value)
                upper = min(c_value, old_i + old_j)
            if upper - lower < 1e-12:
                continue

            eta = 2.0 * kernel[i][j] - kernel[i][i] - kernel[j][j]
            if eta >= 0:
                continue

            alpha[j] = old_j - labels[j] * (error_i - error_j) / eta
            alpha[j] = min(upper, max(lower, alpha[j]))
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

        passes_without_change = passes_without_change + 1 if changed == 0 else 0
        iterations += 1

    def predict_score(point: Sequence[float]) -> float:
        return sum(
            alpha[j] * labels[j] * _rbf(features[j], point, gamma)
            for j in range(count)
        ) + bias

    support = [
        (list(features[i]), alpha[i] * labels[i])
        for i in range(count)
        if alpha[i] > 1e-8
    ]
    return {
        "support_vectors": support,
        "dual_coefficients": [alpha[i] * labels[i] for i in range(count)],
        "bias": bias,
        "C": c_value,
        "gamma": gamma,
        "iterations": iterations,
        "converged": passes_without_change >= max_passes,
        "predict_scores": [predict_score(point) for point in features],
    }


def _sample_index(rng: random.Random, pheromone: Sequence[float]) -> int:
    total = sum(pheromone)
    threshold = rng.random() * total
    cumulative = 0.0
    for index, amount in enumerate(pheromone):
        cumulative += amount
        if cumulative >= threshold:
            return index
    return len(pheromone) - 1


def optimize_and_train(inputs: Mapping[str, Any]) -> dict[str, Any]:
    """Use a small discrete ACO search to select C/gamma, then train final SVM."""
    seed = int(inputs["seed"])
    ant_count = int(inputs["ants"])
    iterations = int(inputs["iterations"])
    c_grid = tuple(float(value) for value in inputs["C_grid"])
    gamma_grid = tuple(float(value) for value in inputs["gamma_grid"])
    if ant_count < 1 or iterations < 1 or not c_grid or not gamma_grid:
        raise ValueError("ACO counts and parameter grids must be non-empty and positive")

    rng = random.Random(seed)
    pheromone_c = [1.0] * len(c_grid)
    pheromone_gamma = [1.0] * len(gamma_grid)
    cache: dict[tuple[float, float], dict[str, Any]] = {}
    search_trace = []
    best: tuple[float, float, float] | None = None

    for iteration in range(iterations):
        candidates = []
        for ant in range(ant_count):
            c_value = c_grid[_sample_index(rng, pheromone_c)]
            gamma = gamma_grid[_sample_index(rng, pheromone_gamma)]
            key = (c_value, gamma)
            if key not in cache:
                model = train_smo(
                    [row[0] for row in DATA],
                    [row[1] for row in DATA],
                    c_value,
                    gamma,
                )
                signed_margins = [
                    label * score
                    for label, score in zip(DATA_LABELS, model["predict_scores"], strict=True)
                ]
                accuracy = sum(value > 0 for value in signed_margins) / len(DATA)
                mean_margin = sum(max(0.0, min(1.0, value)) for value in signed_margins) / len(DATA)
                cache[key] = {
                    "model": model,
                    "accuracy": accuracy,
                    "mean_margin": mean_margin,
                    "score": accuracy + 0.01 * mean_margin,
                }
            result = cache[key]
            candidates.append((result["score"], c_value, gamma))
            search_trace.append({
                "iteration": iteration + 1,
                "ant": ant + 1,
                "C": c_value,
                "gamma": gamma,
                "accuracy": result["accuracy"],
                "mean_clipped_margin": result["mean_margin"],
                "objective": result["score"],
            })

        iteration_best = max(candidates)
        if best is None or iteration_best[0] > best[0]:
            best = iteration_best

        # Evaporate old trails, then reinforce the best candidate of this iteration.
        pheromone_c = [max(0.05, value * 0.75) for value in pheromone_c]
        pheromone_gamma = [max(0.05, value * 0.75) for value in pheromone_gamma]
        pheromone_c[c_grid.index(iteration_best[1])] += iteration_best[0]
        pheromone_gamma[gamma_grid.index(iteration_best[2])] += iteration_best[0]

    assert best is not None
    best_score, best_c, best_gamma = best
    final_model = train_smo(
        [row[0] for row in DATA],
        [row[1] for row in DATA],
        best_c,
        best_gamma,
    )
    final_scores = []
    for point, _ in DATA:
        score = sum(
            coefficient * _rbf(vector, point, best_gamma)
            for vector, coefficient in final_model["support_vectors"]
        ) + final_model["bias"]
        final_scores.append(score)

    return {
        "selected_C": best_c,
        "selected_gamma": best_gamma,
        "search_objective": best_score,
        "candidate_evaluations": len(cache),
        "ants": ant_count,
        "aco_iterations": iterations,
        "search_trace": search_trace,
        "scores": final_scores,
        "classes": [1 if value >= 0.0 else -1 for value in final_scores],
        "training_converged": final_model["converged"],
        "smo_iterations": final_model["iterations"],
        "support_vector_count": len(final_model["support_vectors"]),
        "dual_coefficients": final_model["dual_coefficients"],
        "bias": final_model["bias"],
    }


DATA_LABELS = tuple(row[1] for row in DATA)
