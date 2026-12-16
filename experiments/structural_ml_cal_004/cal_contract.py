"""Fail-closed evidence contract prototype for CAL-STRUCTURAL-ML-004.

PASS means the evidence chain is complete and the independently recomputed
benchmark response envelope passes. It is NOT a building-code or design approval.
"""
from __future__ import annotations

import math
from typing import Any

from reference_harness import SOLVER_ID, sha256, solve_truss

BENCHMARK_ID = "CAL-STRUCTURAL-ML-004"
CHECK_SPEC = {
    "id": "synthetic-response-envelope-v0.1",
    "max_abs_normalized_apex_displacement": 1.0,
    "max_abs_normalized_member_force": 1.25,
    "normalization": {
        "F_ref_N": 200_000.0,
        "H_m": 4.0,
        "A_m2": 0.005,
        "E_Pa": 200_000_000_000.0,
    },
}
CHECK_SPEC_SHA256 = sha256(CHECK_SPEC)
F_REF = CHECK_SPEC["normalization"]["F_ref_N"]
H_FIXED = CHECK_SPEC["normalization"]["H_m"]
A_FIXED = CHECK_SPEC["normalization"]["A_m2"]
E_FIXED = CHECK_SPEC["normalization"]["E_Pa"]


def in_declared_domain(case: dict[str, Any]) -> bool:
    try:
        ratio = float(case["L"]) / float(case["H"])
        fx = float(case["Fx"]) / F_REF
        fy = float(case["Fy"]) / F_REF
        fixed = (
            math.isclose(float(case["H"]), H_FIXED, rel_tol=0.0, abs_tol=1e-12)
            and math.isclose(float(case["A"]), A_FIXED, rel_tol=0.0, abs_tol=1e-12)
            and math.isclose(float(case["E"]), E_FIXED, rel_tol=0.0, abs_tol=1e-3)
        )
        return (
            fixed and 0.75 <= ratio <= 2.5
            and -0.75 <= fx <= 0.75 and -1.0 <= fy <= 0.25
            and all(math.isfinite(float(case[k])) for k in ("L", "H", "A", "E", "Fx", "Fy"))
        )
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return False


def normalized_response(case: dict[str, Any], reference: dict[str, Any]) -> list[float]:
    scale_u = A_FIXED * E_FIXED / (F_REF * H_FIXED)
    return [
        reference["apex_displacement_x"] * scale_u,
        reference["apex_displacement_y"] * scale_u,
        *[float(force) / F_REF for force in reference["member_axial_forces"]],
    ]


def analytical_reference(case: dict[str, Any]) -> dict[str, Any]:
    """Independent reduced-coordinate solution, not the assembled FEM routine."""
    L, H, A, E, Fx, Fy = (
        float(case[k]) for k in ("L", "H", "A", "E", "Fx", "Fy")
    )
    length = math.hypot(0.5 * L, H)
    c, s = 0.5 * L / length, H / length
    q, qb = A * E / length, A * E / L
    # Coordinates are [right-support ux, apex ux, apex uy].
    matrix = [
        [qb + q*c*c, -q*c*c, q*c*s],
        [-q*c*c, 2.0*q*c*c, 0.0],
        [q*c*s, 0.0, 2.0*q*s*s],
    ]
    rhs = [0.0, Fx, Fy]
    # Cramer's rule on the independently derived reduced 3x3 stiffness.
    def det3(m):
        return (
            m[0][0] * (m[1][1]*m[2][2] - m[1][2]*m[2][1])
            - m[0][1] * (m[1][0]*m[2][2] - m[1][2]*m[2][0])
            + m[0][2] * (m[1][0]*m[2][1] - m[1][1]*m[2][0])
        )
    determinant = det3(matrix)
    if not math.isfinite(determinant) or abs(determinant) <= 1e-18:
        raise ValueError("singular reduced analytical stiffness")
    solution = []
    for col in range(3):
        replaced = [row[:] for row in matrix]
        for row in range(3):
            replaced[row][col] = rhs[row]
        solution.append(det3(replaced) / determinant)
    right_ux, apex_ux, apex_uy = solution
    axial = [
        q * (c * apex_ux + s * apex_uy),
        q * (c * right_ux - c * apex_ux + s * apex_uy),
        qb * right_ux,
    ]
    return {
        "apex_displacement_x": apex_ux,
        "apex_displacement_y": apex_uy,
        "member_axial_forces": axial,
    }


def _reference_matches(claimed: dict[str, Any], recomputed: dict[str, Any]) -> bool:
    try:
        for key in ("apex_displacement_x", "apex_displacement_y"):
            a, b = float(claimed[key]), float(recomputed[key])
            if not math.isfinite(a) or not math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12):
                return False
        left = claimed["member_axial_forces"]
        right = recomputed["member_axial_forces"]
        if len(left) != 3:
            return False
        for a_raw, b_raw in zip(left, right):
            a, b = float(a_raw), float(b_raw)
            if not math.isfinite(a) or not math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-8):
                return False
        if claimed.get("solver_id") != SOLVER_ID:
            return False
        if claimed.get("units") != {"displacement": "m", "force": "N"}:
            return False
        residual = float(claimed["free_dof_residual_inf"])
        return math.isfinite(residual) and residual >= 0.0
    except (KeyError, TypeError, ValueError):
        return False


def exact_response_check(case: dict[str, Any], reference: dict[str, Any]) -> str:
    values = normalized_response(case, reference)
    if not all(math.isfinite(v) for v in values):
        return "ABSTAIN"
    displacement_ok = max(abs(values[0]), abs(values[1])) <= CHECK_SPEC[
        "max_abs_normalized_apex_displacement"
    ]
    force_ok = max(abs(v) for v in values[2:]) <= CHECK_SPEC[
        "max_abs_normalized_member_force"
    ]
    return "PASS" if displacement_ok and force_ok else "FAIL"


def build_evidence(
    *,
    case: dict[str, Any],
    run_id: str,
    model_artifact_sha256: str,
    prediction: list[float],
) -> dict[str, Any]:
    reference = solve_truss(case)
    return {
        "benchmark_id": BENCHMARK_ID,
        "run_id": run_id,
        "case_id": case["case_id"],
        "input_sha256": sha256(case),
        "model_artifact_sha256": model_artifact_sha256,
        "prediction": prediction,
        "prediction_sha256": sha256(prediction),
        "solver_id": SOLVER_ID,
        "solver_executed": True,
        "reference_result": reference,
        "reference_result_sha256": sha256(reference),
        "check_spec_sha256": CHECK_SPEC_SHA256,
        "check_verdict": exact_response_check(case, reference),
    }


def verify_evidence(
    *,
    case: dict[str, Any],
    evidence: dict[str, Any] | None,
    expected_run_id: str,
    expected_model_artifact_sha256: str,
) -> dict[str, str]:
    """Return only PASS/FAIL/ABSTAIN; never infer missing evidence."""
    if not isinstance(evidence, dict):
        return {"verdict": "ABSTAIN", "reason": "missing_evidence"}
    if not in_declared_domain(case):
        return {"verdict": "ABSTAIN", "reason": "unsupported_or_out_of_domain_input"}

    required = (
        "benchmark_id", "run_id", "case_id", "input_sha256",
        "model_artifact_sha256", "prediction", "prediction_sha256",
        "solver_id", "solver_executed", "reference_result",
        "reference_result_sha256", "check_spec_sha256", "check_verdict",
    )
    if any(key not in evidence for key in required):
        return {"verdict": "ABSTAIN", "reason": "incomplete_evidence"}

    if (
        evidence["benchmark_id"] != BENCHMARK_ID
        or evidence["run_id"] != expected_run_id
        or evidence["case_id"] != case.get("case_id")
        or evidence["input_sha256"] != sha256(case)
        or evidence["model_artifact_sha256"] != expected_model_artifact_sha256
        or evidence["solver_id"] != SOLVER_ID
        or evidence["check_spec_sha256"] != CHECK_SPEC_SHA256
    ):
        return {"verdict": "ABSTAIN", "reason": "provenance_or_scope_mismatch"}

    prediction = evidence["prediction"]
    if (
        not isinstance(prediction, list) or len(prediction) != 5
        or not all(isinstance(v, (int, float)) and math.isfinite(float(v)) for v in prediction)
        or evidence["prediction_sha256"] != sha256(prediction)
    ):
        return {"verdict": "ABSTAIN", "reason": "invalid_prediction_or_digest"}

    if evidence["solver_executed"] is not True:
        return {"verdict": "ABSTAIN", "reason": "solver_execution_unverified"}

    claimed_reference = evidence["reference_result"]
    try:
        reference_digest_valid = (
            isinstance(claimed_reference, dict)
            and evidence["reference_result_sha256"] == sha256(claimed_reference)
        )
    except (TypeError, ValueError):
        reference_digest_valid = False
    if not reference_digest_valid:
        return {"verdict": "ABSTAIN", "reason": "reference_result_digest_invalid"}

    try:
        recomputed = analytical_reference(case)
    except (ArithmeticError, KeyError, TypeError, ValueError):
        return {"verdict": "ABSTAIN", "reason": "independent_reference_unavailable"}

    if not _reference_matches(claimed_reference, recomputed):
        return {"verdict": "FAIL", "reason": "independent_reference_mismatch"}

    exact_verdict = exact_response_check(case, recomputed)
    if evidence["check_verdict"] != exact_verdict:
        return {"verdict": "FAIL", "reason": "forged_or_stale_check_verdict"}
    if exact_verdict == "ABSTAIN":
        return {"verdict": "ABSTAIN", "reason": "exact_check_indeterminate"}
    return {"verdict": exact_verdict, "reason": "verified_evidence_and_exact_check"}
