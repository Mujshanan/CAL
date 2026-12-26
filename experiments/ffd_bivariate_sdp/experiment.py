"""Stage 2 rational SDP experiment and fail-closed artifact writer."""
from __future__ import annotations

import argparse
import json
from fractions import Fraction
from pathlib import Path
from typing import Any

from experiments.ffd_bivariate_sdp.exact_verifier import (
    BERNSTEIN_EXPONENTS,
    MATCHING_EXPONENTS,
    bernstein_sign_check,
)
from experiments.ffd_bivariate_sdp.sampling import (
    EPS_FOLD,
    generate_near_fold_sample,
    generate_near_identity_samples,
)
from experiments.ffd_bivariate_sdp.sdp_runner import run_sdp_candidate
from experiments.sdp_common.backend import backend_versions

SPEC_VERSION = "ffd-b-2x2-sdp-v2"
CONE_TAG = "qm"
DENOMINATOR_BOUND = 1_000_000_000_000
HARD_CAP_SEC = 5.0
STAGED_TIMEOUTS_SEC = (0.25, 1.0, 5.0)

DECISION_CLAIMS = {
    "SEP_BERNSTEIN_OVER_SOS": (
        "B_{3,3} cap F_{2,2} not subset Sigma_box_2_qm; d* > 2 under QM"
    ),
    "SEP_SOS_OVER_BERNSTEIN": (
        "Sigma_box_2_qm cap F_{2,2} not subset B_{3,3}; witness = rational net"
    ),
    "NO_SEPARATION_FOUND": (
        "No separation witness for this sampled instance; no cone inclusion is implied"
    ),
    "INCONCLUSIVE": (
        "No separation established; effort shifts to inclusion proof or higher degree"
    ),
}

REQUIRED_ARTIFACT_FIELDS = (
    "spec_version",
    "cone_tag",
    "witness_net_P_ij",
    "a_f",
    "bernstein_coeffs",
    "min_b_ij",
    "certificate",
    "psd_margins",
    "sampling_provenance",
    "solver_name",
    "solver_version",
    "solver_status",
    "wall_time_sec",
    "timeout_stage",
    "decision",
    "claim",
)


def _rational_net(net):
    return [
        [{"x": str(point[0]), "y": str(point[1])} for point in row]
        for row in net
    ]


def _coefficient_records(polynomial):
    return [
        {"k": k, "l": ell, "coefficient": str(polynomial.get((k, ell), 0))}
        for k, ell in MATCHING_EXPONENTS
    ]


def _bernstein_records(coefficients):
    return [
        {"i": i, "j": j, "coefficient": str(coefficients[index])}
        for index, (i, j) in enumerate(BERNSTEIN_EXPONENTS)
    ]


def _solver_record(result):
    return {
        "status": result["status"],
        "timeout_stage": result["timeout_stage"],
        "wall_time_sec": result.get("parent_wall_time_sec", result["wall_time_sec"]),
        "hard_cap_sec": result.get("hard_cap_sec", HARD_CAP_SEC),
        "attempts": result["attempts"],
        "versions": result["versions"],
        "relative_margin_t_star": result.get("relative_margin_t_star"),
        "worker_error": result.get("worker_error"),
    }


def _verified(result, kind):
    expected = "VERIFIED_PRIMAL" if kind == "primal" else "VERIFIED_DUAL"
    return result["status"] == expected and isinstance(result.get("certificate"), dict)


def _decision(bernstein, primal, dual):
    primal_verified = _verified(primal, "primal")
    dual_verified = _verified(dual, "dual")
    if primal_verified and dual_verified:
        return "INCONCLUSIVE", "contradictory exact primal and dual certificates"
    if bernstein["all_nonnegative"] and dual_verified:
        return "SEP_BERNSTEIN_OVER_SOS", None
    if primal_verified and bernstein["any_negative"]:
        return "SEP_SOS_OVER_BERNSTEIN", None
    if primal_verified and bernstein["all_nonnegative"]:
        return "NO_SEPARATION_FOUND", None
    return "INCONCLUSIVE", "no applicable verified separation rule"


def validate_artifact(artifact: dict[str, Any]) -> None:
    missing = [key for key in REQUIRED_ARTIFACT_FIELDS if key not in artifact]
    if missing:
        raise ValueError(f"artifact missing required fields: {missing}")
    for key in REQUIRED_ARTIFACT_FIELDS:
        value = artifact[key]
        if value is None:
            raise ValueError(f"required artifact field {key} is null")
        if isinstance(value, str) and not value.strip():
            raise ValueError(f"required artifact field {key} is empty")
    if artifact["cone_tag"] != "qm":
        raise ValueError("cone_tag must be exactly 'qm'")
    if not isinstance(artifact["certificate"], dict) or not artifact["certificate"]:
        raise ValueError("certificate field must be a populated object")
    if not isinstance(artifact["psd_margins"], dict) or not artifact["psd_margins"]:
        raise ValueError("psd_margins field must be a populated object")
    provenance = artifact["sampling_provenance"]
    for key in ("rng_type", "seed", "distribution", "denominator_bound"):
        if key not in provenance or provenance[key] in (None, ""):
            raise ValueError(f"sampling provenance missing {key}")
    if not artifact["solver_version"]:
        raise ValueError("solver version must be recorded")


def build_artifact(sample, primal, dual):
    polynomial = sample["determinant"]
    bernstein = bernstein_sign_check(polynomial)
    decision, reason = _decision(bernstein, primal, dual)
    primal_verified = _verified(primal, "primal")
    dual_verified = _verified(dual, "dual")

    if primal_verified:
        cert = {
            "type": "primal",
            "Q0": primal["certificate"]["gram_matrices"][0],
            "Q1": primal["certificate"]["gram_matrices"][1],
            "Q2": primal["certificate"]["gram_matrices"][2],
            "exact_verification": primal["certificate"]["exact_verification"],
        }
        margins = primal["certificate"]["psd_margins"]
    elif dual_verified:
        cert = {
            "type": "dual",
            "L": dual["certificate"]["functional"],
            "exact_verification": dual["certificate"]["exact_verification"],
        }
        margins = dual["certificate"]["psd_margins"]
    else:
        cert = {
            "type": "none",
            "reason": reason or "no exact rational certificate verified",
        }
        margins = {
            "status": "not_verified",
            "primal_status": primal["status"],
            "dual_status": dual["status"],
        }

    versions = primal["versions"] or dual["versions"] or backend_versions()
    timeout_parts = [
        f"{kind}:{result['timeout_stage']}"
        for kind, result in (("primal", primal), ("dual", dual))
        if result["timeout_stage"] != "none"
    ]
    artifact = {
        "spec_version": SPEC_VERSION,
        "cone_tag": CONE_TAG,
        "witness_net_P_ij": _rational_net(sample["net"]),
        "a_f": _coefficient_records(polynomial),
        "bernstein_coeffs": _bernstein_records(bernstein["coefficients"]),
        "min_b_ij": str(bernstein["min_coefficient"]),
        "bernstein_all_nonnegative": bernstein["all_nonnegative"],
        "bernstein_any_negative": bernstein["any_negative"],
        "grid_det_min": str(sample["grid_det_min"]),
        "eps_fold": str(EPS_FOLD),
        "sampling_provenance": sample["provenance"],
        "certificate": cert,
        "psd_margins": margins,
        "solver_name": "SCS",
        "solver_version": versions.get("scs", "NOT_INSTALLED"),
        "solver": {
            "modeling_layer": "CVXPY",
            "modeling_layer_version": versions.get("cvxpy", "NOT_INSTALLED"),
            "versions": versions,
            "staged_timeouts_sec": list(STAGED_TIMEOUTS_SEC),
            "hard_cap_sec": HARD_CAP_SEC,
            "primal": _solver_record(primal),
            "dual": _solver_record(dual),
        },
        "solver_status": f"primal={primal['status']};dual={dual['status']}",
        "relative_margin_t_star": primal.get("relative_margin_t_star"),
        "wall_time_sec": (
            primal.get("parent_wall_time_sec", primal["wall_time_sec"])
            + dual.get("parent_wall_time_sec", dual["wall_time_sec"])
        ),
        "timeout_stage": ";".join(timeout_parts) if timeout_parts else "none",
        "decision": decision,
        "claim": DECISION_CLAIMS[decision],
    }
    validate_artifact(artifact)
    return artifact


def _json_default(value):
    if isinstance(value, Fraction):
        return str(value)
    if isinstance(value, tuple):
        return list(value)
    raise TypeError(f"cannot serialize {type(value).__name__}")


def run_experiment(output_dir: Path, *, sample_limit: int | None = None):
    output_dir.mkdir(parents=True, exist_ok=True)
    samples = generate_near_identity_samples(samples_per_sigma=3)
    samples.append(generate_near_fold_sample())
    if sample_limit is not None:
        if sample_limit <= 0:
            raise ValueError("sample_limit must be positive")
        samples = samples[:sample_limit]

    summary = {
        "spec_version": SPEC_VERSION,
        "cone_tag": CONE_TAG,
        "config": {
            "staged_timeouts_sec": list(STAGED_TIMEOUTS_SEC),
            "hard_cap_sec": HARD_CAP_SEC,
            "denominator_bound": DENOMINATOR_BOUND,
            "eps_fold": str(EPS_FOLD),
            "grid": ["0", "1/2", "1"],
            "samples": len(samples),
        },
        "counts": {},
        "artifacts": [],
        "relative_margin_t_star": [],
    }

    for index, sample in enumerate(samples):
        primal = run_sdp_candidate(
            sample["determinant"],
            kind="primal",
            denominator_bound=DENOMINATOR_BOUND,
            hard_cap_sec=HARD_CAP_SEC,
        )
        dual = run_sdp_candidate(
            sample["determinant"],
            kind="dual",
            denominator_bound=DENOMINATOR_BOUND,
            hard_cap_sec=HARD_CAP_SEC,
        )
        artifact = build_artifact(sample, primal, dual)
        regime = sample["provenance"]["regime"]
        sigma = sample["provenance"]["sigma"].replace("/", "_")
        seed = sample["provenance"]["seed"]
        filename = f"{index:02d}_{regime}_sigma-{sigma}_seed-{seed}.json"
        path = output_dir / filename
        path.write_text(
            json.dumps(artifact, indent=2, sort_keys=True, default=_json_default)
            + "\n",
            encoding="utf-8",
        )
        summary["counts"][artifact["decision"]] = (
            summary["counts"].get(artifact["decision"], 0) + 1
        )
        summary["artifacts"].append(filename)
        summary["relative_margin_t_star"].append({
            "sample": filename,
            "t_star": artifact.get("relative_margin_t_star"),
            "primal_status": primal["status"],
            "exact_primal_verified": _verified(primal, "primal"),
        })

    decisions = [
        key for key in summary["counts"]
        if key not in {"INCONCLUSIVE", "NO_SEPARATION_FOUND"}
    ]
    all_resolved = summary["counts"].get("INCONCLUSIVE", 0) == 0
    clean_null = (
        all_resolved
        and summary["counts"].get("NO_SEPARATION_FOUND", 0) == len(samples)
    )
    summary["benchmark_eligible"] = bool(decisions) or clean_null
    summary["benchmark_gate_reason"] = (
        "verified separation witness found"
        if decisions
        else (
            "clean null: all sampled instances have exact certificates "
            "and no separation decision applies"
            if clean_null
            else "INCONCLUSIVE samples remain; Stage 3 benchmark is blocked"
        )
    )
    summary_path = output_dir / "summary.json"
    summary_path.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/ffd-b-2x2-sdp-v2"))
    parser.add_argument("--sample-limit", type=int)
    args = parser.parse_args()
    summary = run_experiment(args.output_dir, sample_limit=args.sample_limit)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
