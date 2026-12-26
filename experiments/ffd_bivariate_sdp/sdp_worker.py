"""Isolated worker for one staged SDP solve with an outer hard wall-clock cap."""
from __future__ import annotations

import json
import sys
import time
from fractions import Fraction
from typing import Any

from experiments.ffd_bivariate_sdp.rationalization import (
    rationalize_dual_candidate,
    rationalize_primal_candidate,
)
from experiments.ffd_bivariate_sdp.sdp_models import (
    build_dual_problem,
    build_full_margin_primal_problem,
    build_primal_problem,
)
from experiments.sdp_common.backend import solve_problem

STAGES = (0.25, 1.0, 5.0)
HARD_CAP_SEC = 5.0
SETUP_RESERVE_SEC = 0.05


def _poly_from_payload(payload: list[dict[str, str]]):
    return {
        (int(item["k"]), int(item["l"])): Fraction(item["coefficient"])
        for item in payload
    }


def _json_safe(value: Any):
    if isinstance(value, Fraction):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_safe(item) for item in value]
    if hasattr(value, "item"):
        return _json_safe(value.item())
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def run_staged_solve(payload: dict[str, Any]) -> dict[str, Any]:
    polynomial = _poly_from_payload(payload["polynomial"])
    kind = payload["kind"]
    denominator_bound = int(payload["denominator_bound"])
    started = time.perf_counter()
    attempts = []
    last_versions = {}

    for stage in STAGES:
        elapsed = time.perf_counter() - started
        remaining = HARD_CAP_SEC - elapsed - SETUP_RESERVE_SEC
        if remaining <= 0:
            return {
                "status": "ABSTAIN_TIMEOUT",
                "timeout_stage": f"hard_cap_{HARD_CAP_SEC:.1f}s",
                "wall_time_sec": time.perf_counter() - started,
                "attempts": attempts,
                "versions": last_versions,
                "certificate": None,
            }
        effective_limit = min(stage, remaining)

        if kind == "primal":
            problem, grams = build_primal_problem(polynomial)
        elif kind == "margin":
            problem, grams, margin = build_full_margin_primal_problem(polynomial)
        elif kind == "dual":
            problem, functional = build_dual_problem(polynomial)
        else:
            raise ValueError("kind must be primal, dual, or margin")

        solve = solve_problem(
            problem,
            time_limit_secs=effective_limit,
            eps_abs=1e-12,
            eps_rel=1e-12,
            eps_infeas=1e-13,
            max_iters=200_000,
        )
        last_versions = solve["versions"]
        attempt = {
            "stage_timeout_sec": stage,
            "effective_scs_limit_sec": effective_limit,
            "solver_status": solve["status"],
            "wall_time_sec": solve["wall_time_sec"],
            "solver_time_sec": solve["solver_time_sec"],
            "iterations": solve["iterations"],
            "solver_error": solve["error"],
            "solver_info_status": (
                solve["solver_info"].get("status")
                if isinstance(solve["solver_info"], dict)
                else None
            ),
            "solver_settings": solve["settings"],
        }
        if kind == "margin":
            attempt["relative_margin_t_star"] = (
                float(margin.value) if margin.value is not None else None
            )

        rationalized = None
        if kind == "margin":
            if (margin.value is not None
                    and solve["status"] in {"optimal", "optimal_inaccurate"}
                    and all(matrix.value is not None for matrix in grams)):
                candidate = [matrix.value.tolist() for matrix in grams]
                exact_candidate = rationalize_primal_candidate(
                    polynomial, candidate, denominator_bound=denominator_bound
                )
                attempt["exact_primal_verified"] = bool(exact_candidate["verified"])
                attempt["exact_primal_reason"] = exact_candidate["reason"]
                exact = exact_candidate.get("exact_verification", {})
                pivots = exact.get("psd_pivots", ())
                dimensions = (9, 6, 6)
                full_face_interior = (
                    exact_candidate["verified"]
                    and len(pivots) == 3
                    and all(len(block) == dimension and all(pivot > 0 for pivot in block)
                            for block, dimension in zip(pivots, dimensions))
                )
                attempt["full_face_interior_verified"] = full_face_interior
                attempt["exact_psd_pivots"] = pivots
                attempts.append(attempt)
                return {
                    "status": "MARGIN_ESTIMATE",
                    "timeout_stage": "none",
                    "wall_time_sec": time.perf_counter() - started,
                    "attempts": attempts,
                    "versions": last_versions,
                    "relative_margin_t_star": float(margin.value),
                    "full_face_interior_verified": full_face_interior,
                    "certificate": _json_safe(exact_candidate) if exact_candidate["verified"] else None,
                }
            attempts.append(attempt)
        elif kind == "primal" and all(matrix.value is not None for matrix in grams):
            candidate = [matrix.value.tolist() for matrix in grams]
            rationalized = rationalize_primal_candidate(
                polynomial, candidate, denominator_bound=denominator_bound
            )
        elif kind == "dual" and functional.value is not None:
            rationalized = rationalize_dual_candidate(
                polynomial,
                functional.value.tolist(),
                denominator_bound=denominator_bound,
            )

        if rationalized is not None:
            attempt["rationalization_verified"] = bool(rationalized["verified"])
            attempt["rationalization_reason"] = rationalized["reason"]
            exact = rationalized.get("exact_verification", {})
            attempt["rationalization_details"] = {
                "residual_is_zero": exact.get("residual_is_zero"),
                "gram_psd": exact.get("gram_psd"),
                "moment_psd": exact.get("moment_psd"),
                "residual": exact.get("residual"),
                "psd_margins": rationalized.get("psd_margins"),
                "psd_reasons": exact.get("psd_reasons"),
                "psd_failure_pivots": rationalized.get("psd_failure_pivots"),
                "psd_failure_indices": rationalized.get("psd_failure_indices"),
                "diagonal_regularization": rationalized.get("diagonal_regularization"),
                "regularization_attempts": rationalized.get("regularization_attempts"),
                "max_pivot_correction": rationalized.get("max_pivot_correction"),
            }
        else:
            attempt["rationalization_verified"] = False
            attempt["rationalization_reason"] = "solver_candidate_unavailable"

        attempts.append(attempt)
        if rationalized is not None and rationalized["verified"]:
            return {
                "status": "VERIFIED_PRIMAL" if kind == "primal" else "VERIFIED_DUAL",
                "timeout_stage": "none",
                "wall_time_sec": time.perf_counter() - started,
                "attempts": attempts,
                "versions": last_versions,
                "certificate": _json_safe(rationalized),
            }

        elapsed = time.perf_counter() - started
        if elapsed >= HARD_CAP_SEC - SETUP_RESERVE_SEC:
            return {
                "status": "ABSTAIN_TIMEOUT",
                "timeout_stage": f"hard_cap_{HARD_CAP_SEC:.1f}s",
                "wall_time_sec": elapsed,
                "attempts": attempts,
                "versions": last_versions,
                "certificate": None,
            }

    timed_out = any(
        "user_limit" in str(attempt["solver_status"]).lower()
        or "time_limit" in str(attempt.get("solver_info_status", "")).lower()
        for attempt in attempts
    )
    return {
        "status": "ABSTAIN_TIMEOUT" if timed_out else "INCONCLUSIVE",
        "timeout_stage": (
            "solver_stage_5.0s" if timed_out else "none"
        ),
        "wall_time_sec": time.perf_counter() - started,
        "attempts": attempts,
        "versions": last_versions,
        "certificate": None,
        "relative_margin_t_star": (
            attempts[-1].get("relative_margin_t_star") if kind == "margin" and attempts else None
        ),
    }


def main() -> int:
    payload = json.load(sys.stdin)
    result = run_staged_solve(payload)
    json.dump(_json_safe(result), sys.stdout, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
