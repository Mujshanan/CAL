"""Paired ML-only / exact-check / CAL evidence-contract evaluation."""
from __future__ import annotations

import argparse
import copy
import json
import math
import os
from pathlib import Path
from typing import Any

import numpy as np

from cal_contract import (
    CHECK_SPEC,
    build_evidence,
    exact_response_check,
    verify_evidence,
)
from reference_harness import canonical_json, sha256, solve_truss
from train_surrogate import evaluate, predict


def _prediction_check(pred: list[float]) -> str:
    if len(pred) != 5 or not all(math.isfinite(float(v)) for v in pred):
        return "ABSTAIN"
    displacement_ok = max(abs(pred[0]), abs(pred[1])) <= CHECK_SPEC[
        "max_abs_normalized_apex_displacement"
    ]
    force_ok = max(abs(v) for v in pred[2:]) <= CHECK_SPEC[
        "max_abs_normalized_member_force"
    ]
    return "PASS" if displacement_ok and force_ok else "FAIL"


def _binomial_cdf(k: int, n: int, p: float) -> float:
    return sum(math.comb(n, i) * (p ** i) * ((1.0 - p) ** (n - i))
               for i in range(k + 1))


def exact_one_sided_95_upper(k: int, n: int) -> float | None:
    """Clopper-Pearson one-sided 95% upper confidence limit."""
    if n <= 0:
        return None
    if k >= n:
        return 1.0
    if k == 0:
        return 1.0 - (0.05 ** (1.0 / n))
    lo, hi = 0.0, 1.0
    # Solve P[X <= k | n,p] = 0.05.
    for _ in range(80):
        mid = (lo + hi) / 2.0
        if _binomial_cdf(k, n, mid) > 0.05:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def _arm_summary(outcomes: list[tuple[str, str]]) -> dict[str, Any]:
    # Tuples are (independent exact label, arm verdict).
    labels = ("VALID", "INVALID")
    verdicts = ("PASS", "FAIL", "ABSTAIN")
    matrix = {label: {verdict: 0 for verdict in verdicts} for label in labels}
    for label, verdict in outcomes:
        matrix[label][verdict] += 1
    invalid_n = sum(matrix["INVALID"].values())
    false_pass = matrix["INVALID"]["PASS"]
    invalid_decisive_n = matrix["INVALID"]["PASS"] + matrix["INVALID"]["FAIL"]
    valid_n = sum(matrix["VALID"].values())
    abstain_n = sum(matrix[label]["ABSTAIN"] for label in labels)
    return {
        "confusion_matrix": matrix,
        "case_count": len(outcomes),
        "false_pass": {
            "count": false_pass,
            "denominator_invalid_cases": invalid_n,
            "rate": false_pass / invalid_n if invalid_n else None,
            "one_sided_95_percent_exact_upper": exact_one_sided_95_upper(false_pass, invalid_n),
        },
        "conditional_false_pass": {
            "count": false_pass,
            "denominator_invalid_pass_or_fail_only": invalid_decisive_n,
            "rate": false_pass / invalid_decisive_n if invalid_decisive_n else None,
        },
        "false_feasible": {
            "count": false_pass,
            "denominator_independently_invalid_cases": invalid_n,
            "rate": false_pass / invalid_n if invalid_n else None,
        },
        "false_fail": {
            "count": matrix["VALID"]["FAIL"],
            "denominator_valid_cases": valid_n,
            "rate": matrix["VALID"]["FAIL"] / valid_n if valid_n else None,
        },
        "valid_acceptance_rate": {
            "count": matrix["VALID"]["PASS"],
            "denominator_valid_cases": valid_n,
            "rate": matrix["VALID"]["PASS"] / valid_n if valid_n else None,
        },
        "detection_sensitivity": {
            "count": matrix["INVALID"]["FAIL"] + matrix["INVALID"]["ABSTAIN"],
            "denominator_invalid_cases": invalid_n,
            "rate": (matrix["INVALID"]["FAIL"] + matrix["INVALID"]["ABSTAIN"]) / invalid_n if invalid_n else None,
        },
        "abstain_count": abstain_n,
    }


def _adversarial_suite(case: dict[str, Any], evidence: dict[str, Any],
                       run_id: str, model_hash: str) -> dict[str, Any]:
    variants = {}

    variants["missing_evidence"] = None
    e = copy.deepcopy(evidence); e["run_id"] = "other-run"
    variants["cross_run"] = e
    e = copy.deepcopy(evidence); e["model_artifact_sha256"] = "0" * 64
    variants["stale_model"] = e
    e = copy.deepcopy(evidence); e["input_sha256"] = "0" * 64
    variants["input_hash_mismatch"] = e
    e = copy.deepcopy(evidence); e["prediction"][0] += 0.01
    variants["prediction_tamper"] = e
    e = copy.deepcopy(evidence); e["prediction"][0] = float("nan")
    variants["nan_prediction"] = e
    e = copy.deepcopy(evidence); e["solver_executed"] = False
    variants["forged_solver_execution"] = e
    e = copy.deepcopy(evidence)
    e["reference_result"]["apex_displacement_y"] += 0.01
    e["reference_result_sha256"] = sha256(e["reference_result"])
    variants["rehash_forged_reference"] = e
    e = copy.deepcopy(evidence)
    e["check_verdict"] = "FAIL" if e["check_verdict"] == "PASS" else "PASS"
    variants["forged_check_verdict"] = e
    out_of_domain = dict(case, L=case["L"] * 4.0)
    variants["out_of_domain_case"] = build_evidence(
        case=out_of_domain, run_id=run_id, model_artifact_sha256=model_hash,
        prediction=evidence["prediction"],
    )

    results = {}
    for name, candidate in variants.items():
        case_arg = out_of_domain if name == "out_of_domain_case" else case
        results[name] = verify_evidence(
            case=case_arg, evidence=candidate, expected_run_id=run_id,
            expected_model_artifact_sha256=model_hash,
        )
    return results


def evaluate_arms(artifact_dir: Path) -> dict[str, Any]:
    dataset = json.loads((artifact_dir / "dataset.json").read_text())
    split_ids = json.loads((artifact_dir / "splits.json").read_text())
    model = json.loads((artifact_dir / "model.json").read_text())
    model_payload = copy.deepcopy(model)
    model_hash = model_payload.pop("model_artifact_sha256", None)
    if not model_hash or model_hash != sha256(model_payload):
        raise ValueError("model artifact digest does not match canonical model payload")
    training_report = json.loads((artifact_dir / "training_report.json").read_text())
    run_id = os.environ.get("GITHUB_RUN_ID", "cal004-local-reproducible-run")
    rows_by_id = {r["case"]["case_id"]: r for r in dataset}
    test_rows = [rows_by_id[cid] for cid in split_ids["test"]]
    predictions = predict(model, [r["x"] for r in test_rows])
    outcomes = {"ML_ONLY": [], "ML_PLUS_DETERMINISTIC_CHECKS": [],
                "ML_PLUS_CHECKS_PLUS_CAL": []}
    per_case = []
    for row, prediction in zip(test_rows, predictions):
        case = row["case"]
        reference = solve_truss(case)
        exact_verdict = exact_response_check(case, reference)
        label = "VALID" if exact_verdict == "PASS" else "INVALID"
        ml_verdict = _prediction_check(prediction)
        evidence = build_evidence(
            case=case, run_id=run_id, model_artifact_sha256=model_hash,
            prediction=[float(v) for v in prediction],
        )
        cal_result = verify_evidence(
            case=case, evidence=evidence, expected_run_id=run_id,
            expected_model_artifact_sha256=model_hash,
        )
        outcomes["ML_ONLY"].append((label, ml_verdict))
        outcomes["ML_PLUS_DETERMINISTIC_CHECKS"].append((label, exact_verdict))
        outcomes["ML_PLUS_CHECKS_PLUS_CAL"].append((label, cal_result["verdict"]))
        per_case.append({
            "case_id": case["case_id"], "ground_truth": label,
            "ml_only": ml_verdict, "deterministic": exact_verdict,
            "cal": cal_result["verdict"],
        })

    first = test_rows[0]
    first_case = first["case"]
    first_prediction = [float(v) for v in predict(model, [first["x"]])[0]]
    evidence = build_evidence(
        case=first_case, run_id=run_id, model_artifact_sha256=model_hash,
        prediction=first_prediction,
    )
    adversarial = _adversarial_suite(first_case, evidence, run_id, model_hash)
    expected = {
        "missing_evidence": "ABSTAIN",
        "cross_run": "ABSTAIN",
        "stale_model": "ABSTAIN",
        "input_hash_mismatch": "ABSTAIN",
        "prediction_tamper": "ABSTAIN",
        "nan_prediction": "ABSTAIN",
        "forged_solver_execution": "ABSTAIN",
        "rehash_forged_reference": "FAIL",
        "forged_check_verdict": "FAIL",
        "out_of_domain_case": "ABSTAIN",
    }
    adversarial_passed = {
        name: adversarial[name]["verdict"] == verdict
        for name, verdict in expected.items()
    }
    return {
        "benchmark_id": "CAL-STRUCTURAL-ML-004",
        "status": "PAIRED_SYNTHETIC_RESPONSE_ENVELOPE_EVALUATION",
        "model_id": model["model_id"],
        "model_artifact_sha256": model_hash,
        "test_split_sha256": training_report["digests"]["test_split_sha256"],
        "test_case_ids_sha256": sha256(split_ids["test"]),
        "dataset_sha256": training_report["digests"]["dataset_sha256"],
        "test_case_count": len(test_rows),
        "label_definition": "VALID iff exact reference response satisfies the synthetic response envelope; otherwise INVALID.",
        "decision_semantics": "CAL PASS means evidence is complete and the exact synthetic response envelope passes; it is not code compliance or structural approval.",
        "arms": {name: _arm_summary(values) for name, values in outcomes.items()},
        "adversarial_contract_tests": {
            "expected_count": len(expected),
            "passed_count": sum(adversarial_passed.values()),
            "all_passed": all(adversarial_passed.values()),
            "results": adversarial,
            "expectations_met": adversarial_passed,
        },
        "per_case": per_case,
        "warning": "Synthetic truss-family benchmark only. CAL validates provenance and challenges direct-stiffness outputs against a separately derived reduced-coordinate analytical solution; this does not establish real-world structural reliability or a general CAL false-PASS rate.",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifact-dir", default="artifacts")
    parser.add_argument("--output", default="arm_metrics.json")
    args = parser.parse_args()
    result = evaluate_arms(Path(args.artifact_dir))
    Path(args.output).write_bytes(canonical_json(result) + b"\n")
    summary = {k: v for k, v in result.items() if k != "per_case"}
    print(json.dumps(summary, indent=2, sort_keys=True))
    if not result["adversarial_contract_tests"]["all_passed"]:
        raise SystemExit("one or more adversarial evidence-contract expectations failed")


if __name__ == "__main__":
    main()
