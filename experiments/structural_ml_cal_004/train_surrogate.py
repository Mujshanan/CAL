"""Train a deterministic 95-parameter MLP response surrogate for CAL-004.

The network is a proposal-only regression model for one fixed truss family.
It predicts normalized responses; it does not issue engineering verdicts.
Requires NumPy. Ground truth comes exclusively from reference_harness.solve_truss.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
from pathlib import Path
from typing import Any

import numpy as np

from reference_harness import canonical_json, sha256, solve_truss

BENCHMARK_ID = "CAL-STRUCTURAL-ML-004"
MODEL_ID = "mlp-3x10x5-tanh-v0.1"
SEED = 20261215
F_REF = 200_000.0
H_FIXED = 4.0
A_FIXED = 0.005
E_FIXED = 200e9
INPUT_NAMES = ["L_over_H", "Fx_over_Fref", "Fy_over_Fref"]
OUTPUT_NAMES = [
    "ux_times_AE_over_FH",
    "uy_times_AE_over_FH",
    "N_left_diagonal_over_Fref",
    "N_right_diagonal_over_Fref",
    "N_bottom_chord_over_Fref",
]
PARAMETER_COUNT = (3 * 10 + 10) + (10 * 5 + 5)


def _features_targets(case: dict[str, Any]) -> tuple[list[float], list[float]]:
    result = solve_truss(case)
    scale_u = A_FIXED * E_FIXED / (F_REF * H_FIXED)
    x = [
        float(case["L"]) / H_FIXED,
        float(case["Fx"]) / F_REF,
        float(case["Fy"]) / F_REF,
    ]
    y = [
        result["apex_displacement_x"] * scale_u,
        result["apex_displacement_y"] * scale_u,
        *[force / F_REF for force in result["member_axial_forces"]],
    ]
    if not all(math.isfinite(v) for v in x + y):
        raise ValueError("non-finite generated feature or target")
    return x, y


def generate_dataset(count: int = 1200, seed: int = SEED) -> list[dict[str, Any]]:
    if count < 100:
        raise ValueError("count must be at least 100 for the declared split protocol")
    rng = random.Random(seed)
    rows = []
    for i in range(count):
        ratio = rng.uniform(0.75, 2.5)
        fx = rng.uniform(-0.75, 0.75) * F_REF
        fy = rng.uniform(-1.0, 0.25) * F_REF
        case = {
            "case_id": f"synthetic-{i:05d}",
            "L": ratio * H_FIXED,
            "H": H_FIXED,
            "A": A_FIXED,
            "E": E_FIXED,
            "Fx": fx,
            "Fy": fy,
        }
        x, y = _features_targets(case)
        rows.append({
            "case": case,
            "x": x,
            "y": y,
            "input_sha256": sha256(case),
            "reference_solver_id": "cal-structural-ml-004/direct-stiffness-v0.1",
        })
    return rows


def split_dataset(rows: list[dict[str, Any]], seed: int = SEED) -> dict[str, list[dict[str, Any]]]:
    indices = list(range(len(rows)))
    random.Random(seed + 1).shuffle(indices)
    n_train = int(0.70 * len(rows))
    n_val = int(0.15 * len(rows))
    return {
        "train": [rows[i] for i in indices[:n_train]],
        "validation": [rows[i] for i in indices[n_train:n_train + n_val]],
        "test": [rows[i] for i in indices[n_train + n_val:]],
    }


def _forward(x: np.ndarray, w1: np.ndarray, b1: np.ndarray,
             w2: np.ndarray, b2: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    hidden = np.tanh(x @ w1 + b1)
    return hidden @ w2 + b2, hidden


def train_model(splits: dict[str, list[dict[str, Any]]], seed: int = SEED,
                epochs: int = 900) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    x_train = np.asarray([r["x"] for r in splits["train"]], dtype=np.float64)
    y_train = np.asarray([r["y"] for r in splits["train"]], dtype=np.float64)
    x_val = np.asarray([r["x"] for r in splits["validation"]], dtype=np.float64)
    y_val = np.asarray([r["y"] for r in splits["validation"]], dtype=np.float64)

    x_mean, x_std = x_train.mean(axis=0), x_train.std(axis=0)
    y_mean, y_std = y_train.mean(axis=0), y_train.std(axis=0)
    x_std = np.where(x_std < 1e-12, 1.0, x_std)
    y_std = np.where(y_std < 1e-12, 1.0, y_std)
    xt, yt = (x_train - x_mean) / x_std, (y_train - y_mean) / y_std
    xv, yv = (x_val - x_mean) / x_std, (y_val - y_mean) / y_std

    w1 = rng.normal(0.0, math.sqrt(2.0 / 13.0), size=(3, 10))
    b1 = np.zeros(10)
    w2 = rng.normal(0.0, math.sqrt(2.0 / 15.0), size=(10, 5))
    b2 = np.zeros(5)
    params = [w1, b1, w2, b2]
    first = [np.zeros_like(p) for p in params]
    second = [np.zeros_like(p) for p in params]
    beta1, beta2, lr, eps = 0.9, 0.999, 0.008, 1e-8
    best_loss, best_params, best_epoch, stale = float("inf"), None, 0, 0
    batch_size, step = 64, 0

    for epoch in range(1, epochs + 1):
        order = rng.permutation(len(xt))
        for start in range(0, len(order), batch_size):
            ids = order[start:start + batch_size]
            xb, yb = xt[ids], yt[ids]
            pred, hidden = _forward(xb, w1, b1, w2, b2)
            grad_out = (2.0 / (len(ids) * 5)) * (pred - yb)
            gw2 = hidden.T @ grad_out
            gb2 = grad_out.sum(axis=0)
            grad_hidden = (grad_out @ w2.T) * (1.0 - hidden * hidden)
            gw1 = xb.T @ grad_hidden
            gb1 = grad_hidden.sum(axis=0)
            grads = [gw1, gb1, gw2, gb2]
            step += 1
            for j, (param, grad) in enumerate(zip(params, grads)):
                first[j] = beta1 * first[j] + (1.0 - beta1) * grad
                second[j] = beta2 * second[j] + (1.0 - beta2) * grad * grad
                mhat = first[j] / (1.0 - beta1 ** step)
                vhat = second[j] / (1.0 - beta2 ** step)
                param -= lr * mhat / (np.sqrt(vhat) + eps)

        val_pred, _ = _forward(xv, w1, b1, w2, b2)
        val_loss = float(np.mean((val_pred - yv) ** 2))
        if val_loss < best_loss - 1e-9:
            best_loss = val_loss
            best_params = [p.copy() for p in params]
            best_epoch, stale = epoch, 0
        else:
            stale += 1
        if stale >= 100:
            break

    if best_params is None:
        raise RuntimeError("training failed to produce a finite validation checkpoint")
    w1, b1, w2, b2 = best_params
    return {
        "model_id": MODEL_ID,
        "architecture": [3, 10, 5],
        "activation": "tanh_hidden_linear_output",
        "parameter_count": int(sum(p.size for p in (w1, b1, w2, b2))),
        "weights": {
            "w1": w1.tolist(), "b1": b1.tolist(),
            "w2": w2.tolist(), "b2": b2.tolist(),
        },
        "scaling": {
            "x_mean": x_mean.tolist(), "x_std": x_std.tolist(),
            "y_mean": y_mean.tolist(), "y_std": y_std.tolist(),
        },
        "training": {
            "seed": seed, "epochs_requested": epochs,
            "best_epoch": best_epoch, "validation_mse_standardized": best_loss,
            "optimizer": "Adam", "learning_rate": lr,
            "early_stopping_patience": 100,
        },
    }


def predict(model: dict[str, Any], x_values: list[list[float]]) -> list[list[float]]:
    w = model["weights"]
    s = model["scaling"]
    x = np.asarray(x_values, dtype=np.float64)
    xm, xs = np.asarray(s["x_mean"]), np.asarray(s["x_std"])
    ym, ys = np.asarray(s["y_mean"]), np.asarray(s["y_std"])
    w1, b1 = np.asarray(w["w1"]), np.asarray(w["b1"])
    w2, b2 = np.asarray(w["w2"]), np.asarray(w["b2"])
    z, _ = _forward((x - xm) / xs, w1, b1, w2, b2)
    return (z * ys + ym).tolist()


def evaluate(model: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    pred = np.asarray(predict(model, [r["x"] for r in rows]))
    truth = np.asarray([r["y"] for r in rows])
    error = pred - truth
    return {
        "case_count": len(rows),
        "mean_absolute_error_by_output": np.mean(np.abs(error), axis=0).tolist(),
        "max_absolute_error_by_output": np.max(np.abs(error), axis=0).tolist(),
        "rmse_by_output": np.sqrt(np.mean(error ** 2, axis=0)).tolist(),
        "max_absolute_error_over_all_outputs": float(np.max(np.abs(error))),
    }


def _split_digest(rows: list[dict[str, Any]]) -> str:
    return sha256([r["input_sha256"] for r in rows])


def build_run(count: int = 1200, seed: int = SEED, epochs: int = 900) -> dict[str, Any]:
    rows = generate_dataset(count=count, seed=seed)
    splits = split_dataset(rows, seed=seed)
    model = train_model(splits, seed=seed, epochs=epochs)
    if model["parameter_count"] != PARAMETER_COUNT:
        raise AssertionError(f"parameter count mismatch: {model['parameter_count']}")
    return {
        "dataset": rows,
        "splits": splits,
        "model": model,
        "test_metrics": evaluate(model, splits["test"]),
        "digests": {
            "dataset_sha256": sha256(rows),
            "train_split_sha256": _split_digest(splits["train"]),
            "validation_split_sha256": _split_digest(splits["validation"]),
            "test_split_sha256": _split_digest(splits["test"]),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="artifacts")
    parser.add_argument("--count", type=int, default=1200)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--epochs", type=int, default=900)
    args = parser.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    run = build_run(args.count, args.seed, args.epochs)
    (out / "dataset.json").write_bytes(canonical_json(run["dataset"]) + b"\n")
    (out / "splits.json").write_bytes(canonical_json({
        k: [r["case"]["case_id"] for r in v] for k, v in run["splits"].items()
    }) + b"\n")
    model = run["model"]
    model["training_commit"] = os.environ.get("GITHUB_SHA", "local-unpinned")
    model["training_code_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    model["model_artifact_sha256"] = sha256(model)
    (out / "model.json").write_bytes(canonical_json(model) + b"\n")
    report = {
        "benchmark_id": BENCHMARK_ID,
        "status": "SURROGATE_TRAINED_HELDOUT_EVALUATED",
        "model_id": MODEL_ID,
        "parameter_count": model["parameter_count"],
        "digests": run["digests"],
        "test_metrics": run["test_metrics"],
        "test_cases": len(run["splits"]["test"]),
        "warning": "Synthetic in-domain response regression only; no feasibility classification or CAL false-PASS measurement.",
    }
    (out / "training_report.json").write_bytes(canonical_json(report) + b"\n")
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
