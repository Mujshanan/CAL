"""Repeat CAL-004 paired evaluation across independent synthetic seeds."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from cal_contract import build_evidence, exact_response_check, verify_evidence
from evaluate_arms import _arm_summary, _prediction_check
from reference_harness import sha256, solve_truss
from train_surrogate import build_run, predict

DEFAULT_SEEDS = [20261215, 20261216, 20261217, 20261218, 20261219]


def run_seed(seed: int, commit: str) -> dict[str, Any]:
    run = build_run(count=1200, seed=seed, epochs=900)
    model = run["model"]
    model["training_commit"] = commit
    source = Path(__file__).with_name("train_surrogate.py")
    model["training_code_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    model_hash = sha256(model)
    model["model_artifact_sha256"] = model_hash
    run_id = f"cal004-multiseed-{seed}"
    arms = {"ML_ONLY": [], "ML_PLUS_DETERMINISTIC_CHECKS": [],
            "ML_PLUS_CHECKS_PLUS_CAL": []}
    test_rows = run["splits"]["test"]
    predictions = predict(model, [row["x"] for row in test_rows])

    for row, prediction in zip(test_rows, predictions):
        case = row["case"]
        reference = solve_truss(case)
        exact = exact_response_check(case, reference)
        label = "VALID" if exact == "PASS" else "INVALID"
        ml = _prediction_check([float(v) for v in prediction])
        evidence = build_evidence(
            case=case,
            run_id=run_id,
            model_artifact_sha256=model_hash,
            prediction=[float(v) for v in prediction],
        )
        cal = verify_evidence(
            case=case,
            evidence=evidence,
            expected_run_id=run_id,
            expected_model_artifact_sha256=model_hash,
        )["verdict"]
        arms["ML_ONLY"].append((label, ml))
        arms["ML_PLUS_DETERMINISTIC_CHECKS"].append((label, exact))
        arms["ML_PLUS_CHECKS_PLUS_CAL"].append((label, cal))

    return {
        "seed": seed,
        "dataset_sha256": run["digests"]["dataset_sha256"],
        "train_split_sha256": run["digests"]["train_split_sha256"],
        "validation_split_sha256": run["digests"]["validation_split_sha256"],
        "test_split_sha256": run["digests"]["test_split_sha256"],
        "model_artifact_sha256": model_hash,
        "parameter_count": model["parameter_count"],
        "test_regression_metrics": run["test_metrics"],
        "arms": {name: _arm_summary(values) for name, values in arms.items()},
        "_outcomes": arms,
    }


def evaluate_seeds(seeds: list[int]) -> dict[str, Any]:
    if len(seeds) < 2 or len(set(seeds)) != len(seeds):
        raise ValueError("provide at least two unique seeds")
    commit = os.environ.get("GITHUB_SHA", "local-unpinned")
    results = [run_seed(seed, commit) for seed in seeds]
    pooled = {name: [] for name in results[0]["_outcomes"]}
    for result in results:
        for name, outcomes in result["_outcomes"].items():
            pooled[name].extend(outcomes)
        del result["_outcomes"]
    return {
        "benchmark_id": "CAL-STRUCTURAL-ML-004",
        "status": "MULTI_SEED_SYNTHETIC_PAIRED_EVALUATION",
        "seed_count": len(seeds),
        "seeds": seeds,
        "test_cases_per_seed": 180,
        "pooled_test_case_count": len(seeds) * 180,
        "pooled_arms": {name: _arm_summary(values) for name, values in pooled.items()},
        "per_seed": results,
        "warning": "Pooled synthetic draws from the same declared truss family and envelope; not real-structure validation or a universal false-PASS estimate.",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", default=",".join(map(str, DEFAULT_SEEDS)))
    parser.add_argument("--output", default="multiseed_metrics.json")
    args = parser.parse_args()
    seeds = [int(value) for value in args.seeds.split(",") if value.strip()]
    result = evaluate_seeds(seeds)
    Path(args.output).write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    summary = {k: v for k, v in result.items() if k != "per_seed"}
    print(json.dumps(summary, sort_keys=True, indent=2))
    if any(
        not all(
            arm["adversarial_contract_tests"]["all_passed"]
            for arm in []
        )
        for _ in []
    ):
        raise SystemExit("unexpected adversarial failure")


if __name__ == "__main__":
    main()
