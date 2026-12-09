"""A dependency-free 2-2-1 multilayer perceptron trained on XOR."""
from __future__ import annotations

import math
import random
from collections.abc import Mapping
from typing import Any


TRAINING_DATA = (
    ((0.0, 0.0), 0.0),
    ((0.0, 1.0), 1.0),
    ((1.0, 0.0), 1.0),
    ((1.0, 1.0), 0.0),
)


def _sigmoid(value: float) -> float:
    value = max(-40.0, min(40.0, value))
    return 1.0 / (1.0 + math.exp(-value))


def train_xor(inputs: Mapping[str, Any]) -> dict[str, Any]:
    """Train a 2-input, 2-hidden-unit, 1-output MLP using deterministic SGD."""
    seed = int(inputs["seed"])
    epochs = int(inputs["epochs"])
    learning_rate = float(inputs["learning_rate"])
    if epochs < 1 or learning_rate <= 0:
        raise ValueError("epochs and learning_rate must be positive")

    rng = random.Random(seed)
    w1 = [[rng.uniform(-1.0, 1.0) for _ in range(2)] for _ in range(2)]
    b1 = [rng.uniform(-1.0, 1.0) for _ in range(2)]
    w2 = [[rng.uniform(-1.0, 1.0) for _ in range(2)]]
    b2 = [rng.uniform(-1.0, 1.0)]

    for _ in range(epochs):
        for features, target in TRAINING_DATA:
            hidden = [
                _sigmoid(sum(w1[j][i] * features[i] for i in range(2)) + b1[j])
                for j in range(2)
            ]
            prediction = _sigmoid(sum(w2[0][j] * hidden[j] for j in range(2)) + b2[0])
            output_delta = (prediction - target) * prediction * (1.0 - prediction)
            hidden_deltas = [
                output_delta * w2[0][j] * hidden[j] * (1.0 - hidden[j])
                for j in range(2)
            ]

            for j in range(2):
                w2[0][j] -= learning_rate * output_delta * hidden[j]
            b2[0] -= learning_rate * output_delta
            for j in range(2):
                for i in range(2):
                    w1[j][i] -= learning_rate * hidden_deltas[j] * features[i]
                b1[j] -= learning_rate * hidden_deltas[j]

    predictions = []
    for features, _ in TRAINING_DATA:
        hidden = [
            _sigmoid(sum(w1[j][i] * features[i] for i in range(2)) + b1[j])
            for j in range(2)
        ]
        predictions.append(
            _sigmoid(sum(w2[0][j] * hidden[j] for j in range(2)) + b2[0])
        )

    classes = [int(value >= 0.5) for value in predictions]
    return {
        "predictions": predictions,
        "classes": classes,
        "epochs": epochs,
        "seed": seed,
        "learning_rate": learning_rate,
        "parameter_count": 9,
    }
