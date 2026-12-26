"""Gated Stage 3 benchmark for the bivariate Bernstein/QM experiment."""
from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from typing import Any

SEPARATION_DECISIONS = {"SEP_BERNSTEIN_OVER_SOS", "SEP_SOS_OVER_BERNSTEIN"}
ALL_DECISIONS = (
    "SEP_BERNSTEIN_OVER_SOS",
    "SEP_SOS_OVER_BERNSTEIN",
    "NO_SEPARATION_FOUND",
    "INCONCLUSIVE",
)


def _q(value: Any) -> Fraction:
    return Fraction(str(value))


def _fraction_summary(values: list[Fraction]) -> dict[str, Any]:
    if not values:
        return {"count": 0, "min": None, "median": None, "max": None}
    ordered = sorted(values)
    middle = len(ordered) // 2
    median = ordered[middle] if len(ordered) % 2 else (
        ordered[middle - 1] + ordered[middle]
    ) / 2
    return {
        "count": len(ordered),
        "min": str(ordered[0]),
        "median": str(median),
        "max": str(ordered[-1]),
        "min_approx": float(ordered[0]),
        "median_approx": float(median),
        "max_approx": float(ordered[-1]),
    }


def _time_summary(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"count": 0, "mean_sec": None, "median_sec": None,
                "min_sec": None, "max_sec": None}
    return {
        "count": len(values),
        "mean_sec": statistics.fmean(values),
        "median_sec": statistics.median(values),
        "min_sec": min(values),
        "max_sec": max(values),
    }


def _certificate_margins(artifact: dict[str, Any]) -> list[Fraction]:
    certificate = artifact.get("certificate") or {}
    if certificate.get("type") != "primal":
        return []
    exact = certificate.get("exact_verification") or {}
    if not exact.get("verified") or not all(exact.get("gram_psd", [])):
        return []
    pivots = exact.get("psd_pivots", [])
    return [_q(value) for matrix in pivots for value in matrix]


def _failed_primal_margins(artifact: dict[str, Any]) -> list[Fraction]:
    attempts = artifact.get("solver", {}).get("primal", {}).get("attempts", [])
    if not attempts:
        return []
    details = attempts[-1].get("rationalization_details", {})
    values = details.get("psd_failure_pivots") or {}
    if values:
        return [_q(value) for value in values.values()]
    margins = details.get("psd_margins") or {}
    return [
        _q(value) for value in margins.values()
        if isinstance(value, str) and _q(value) < 0
    ]


def _validate_mathematical_outcome(artifact: dict[str, Any]) -> None:
    decision = artifact.get("decision")
    minimum = _q(artifact["min_b_ij"])
    certificate = artifact.get("certificate") or {}
    exact = certificate.get("exact_verification") or {}
    if decision == "SEP_SOS_OVER_BERNSTEIN":
        if (
            artifact.get("solver_status", "").split(";")[0] != "primal=VERIFIED_PRIMAL"
            or certificate.get("type") != "primal"
            or not exact.get("verified")
            or not all(exact.get("gram_psd", []))
            or not exact.get("residual_is_zero")
            or minimum >= 0
        ):
            raise ValueError("invalid SEP_SOS_OVER_BERNSTEIN artifact")
    elif decision == "SEP_BERNSTEIN_OVER_SOS":
        if certificate.get("type") != "dual" or not exact.get("verified") or minimum < 0:
            raise ValueError("invalid SEP_BERNSTEIN_OVER_SOS artifact")
    elif decision == "NO_SEPARATION_FOUND":
        if (
            certificate.get("type") != "primal"
            or not exact.get("verified")
            or not all(exact.get("gram_psd", []))
            or not exact.get("residual_is_zero")
            or minimum < 0
        ):
            raise ValueError("invalid NO_SEPARATION_FOUND artifact")
    elif decision != "INCONCLUSIVE":
        raise ValueError(f"unknown decision: {decision}")


def _sample_record(filename: str, artifact: dict[str, Any]) -> dict[str, Any]:
    _validate_mathematical_outcome(artifact)
    solver = artifact.get("solver", {})
    primal = solver.get("primal", {})
    dual = solver.get("dual", {})
    primal_verified = primal.get("status") == "VERIFIED_PRIMAL"
    dual_verified = dual.get("status") == "VERIFIED_DUAL"
    attempts = primal.get("attempts", []) + dual.get("attempts", [])
    solver_time = sum(float(item.get("solver_time_sec", 0.0)) for item in attempts)
    exact_margins = _certificate_margins(artifact)
    failed_margins = _failed_primal_margins(artifact)
    return {
        "artifact": filename,
        "regime": artifact["sampling_provenance"]["regime"],
        "sigma": artifact["sampling_provenance"]["sigma"],
        "decision": artifact["decision"],
        "bernstein_min": str(_q(artifact["min_b_ij"])),
        "grid_determinant_min": str(_q(artifact["grid_det_min"])),
        "wall_time_sec": float(artifact["wall_time_sec"]),
        "solver_time_sec": solver_time,
        "primal_verified": primal_verified,
        "dual_verified": dual_verified,
        "any_exact_certificate": primal_verified or dual_verified,
        "min_verified_primal_gram_pivot": str(min(exact_margins)) if exact_margins else None,
        "failed_primal_ldl_pivots": [str(value) for value in failed_margins],
    }


def _summarize_group(records: list[dict[str, Any]]) -> dict[str, Any]:
    decisions = Counter(item["decision"] for item in records)
    total = len(records)
    primal = sum(item["primal_verified"] for item in records)
    dual = sum(item["dual_verified"] for item in records)
    any_exact = sum(item["any_exact_certificate"] for item in records)
    return {
        "samples": total,
        "time_per_sdp_instance": {
            "wall_time_sec": _time_summary([item["wall_time_sec"] for item in records]),
            "solver_time_sec": _time_summary([item["solver_time_sec"] for item in records]),
        },
        "rationalization_success": {
            "primal": {"verified": primal, "attempted": total, "rate": primal / total if total else None},
            "dual": {"verified": dual, "attempted": total, "rate": dual / total if total else None},
            "any_exact_certificate": {
                "verified": any_exact, "attempted": total,
                "rate": any_exact / total if total else None,
            },
        },
        "separation_frequency": {
            decision: {
                "count": decisions.get(decision, 0),
                "rate": decisions.get(decision, 0) / total if total else None,
            }
            for decision in ALL_DECISIONS
        },
        "margin_distributions": {
            "bernstein_min_coefficient": _fraction_summary(
                [_q(item["bernstein_min"]) for item in records]
            ),
            "verified_primal_gram_ldl_pivots": _fraction_summary([
                _q(item["min_verified_primal_gram_pivot"])
                for item in records if item["min_verified_primal_gram_pivot"] is not None
            ]),
            "failed_primal_negative_ldl_pivots": _fraction_summary([
                _q(value) for item in records for value in item["failed_primal_ldl_pivots"]
            ]),
        },
    }


def build_benchmark(
    stage2_summary: dict[str, Any],
    artifacts: list[tuple[str, dict[str, Any]]],
) -> dict[str, Any]:
    if not stage2_summary.get("benchmark_eligible", False):
        return {
            "spec_version": stage2_summary.get("spec_version"),
            "cone_tag": stage2_summary.get("cone_tag"),
            "benchmark_status": "BLOCKED",
            "gate_reason": stage2_summary.get("benchmark_gate_reason"),
            "claim_scope": "No benchmark evidence or cone conclusion is produced.",
        }

    records = [_sample_record(name, artifact) for name, artifact in artifacts]
    if not records:
        raise ValueError("no Stage 2 sample artifacts found")
    verified_separations = [item for item in records if item["decision"] in SEPARATION_DECISIONS]
    clean_nulls = [item for item in records if item["decision"] == "NO_SEPARATION_FOUND"]
    if not verified_separations and len(clean_nulls) != len(records):
        raise ValueError("benchmark gate is open without a verified witness or clean null")

    by_regime: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        by_regime[record["regime"]].append(record)

    return {
        "spec_version": stage2_summary.get("spec_version"),
        "cone_tag": stage2_summary.get("cone_tag"),
        "benchmark_status": "COMPLETED",
        "gate_reason": stage2_summary.get("benchmark_gate_reason"),
        "sample_count": len(records),
        "decision_counts": dict(Counter(item["decision"] for item in records)),
        "overall": _summarize_group(records),
        "by_regime": {regime: _summarize_group(group) for regime, group in sorted(by_regime.items())},
        "per_sample": records,
        "claim_scope": (
            "Sampled-instance results only. A verified separation witness proves "
            "the stated non-inclusion direction; NO_SEPARATION_FOUND is not a "
            "cone-inclusion proof. INCONCLUSIVE samples are never counted as "
            "successes or mathematical evidence."
        ),
        "timing_note": (
            "Solver and wall-clock timings measure computation only; timing is "
            "not mathematical evidence. Wall time includes worker and "
            "rationalization overhead; solver time sums recorded solver calls."
        ),
    }


def _markdown_report(result: dict[str, Any]) -> str:
    if result["benchmark_status"] != "COMPLETED":
        return (
            "# Stage 3 benchmark\n\n"
            f"Status: BLOCKED\n\nGate: {result.get('gate_reason')}\n"
        )
    lines = [
        "# Stage 3 benchmark",
        "",
        f"Samples: {result['sample_count']}",
        "",
        "| Regime | n | Mean wall time (s) | Median wall time (s) | Primal cert rate | Dual cert rate |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for regime, data in result["by_regime"].items():
        wall = data["time_per_sdp_instance"]["wall_time_sec"]
        rates = data["rationalization_success"]
        lines.append(
            f"| {regime} | {data['samples']} | {wall['mean_sec']:.6g} | "
            f"{wall['median_sec']:.6g} | {rates['primal']['rate']:.1%} | "
            f"{rates['dual']['rate']:.1%} |"
        )
    lines.extend(["", "## Decision counts", ""])
    for decision, count in result["decision_counts"].items():
        lines.append(f"- {decision}: {count}")
    lines.extend([
        "",
        "## Margin distributions",
        "",
        "| Margin | n | Min | Median | Max |",
        "|---|---:|---:|---:|---:|",
    ])
    for name, margin in result["overall"]["margin_distributions"].items():
        if margin["count"]:
            lines.append(
                f"| {name} | {margin['count']} | {margin['min_approx']:.6g} | "
                f"{margin['median_approx']:.6g} | {margin['max_approx']:.6g} |"
            )
    lines.extend([
        "",
        "Exact rational min/median/max are retained in benchmark_summary.json.",
        "",
        result["timing_note"],
        "",
        result["claim_scope"],
        "",
    ])
    return "\n".join(lines)


def run_benchmark(input_dir: Path) -> dict[str, Any]:
    summary_path = input_dir / "summary.json"
    if not summary_path.exists():
        raise FileNotFoundError(f"missing Stage 2 summary: {summary_path}")
    stage2_summary = json.loads(summary_path.read_text(encoding="utf-8"))
    artifacts = [
        (filename, json.loads((input_dir / filename).read_text(encoding="utf-8")))
        for filename in stage2_summary.get("artifacts", [])
    ]
    result = build_benchmark(stage2_summary, artifacts)
    (input_dir / "benchmark_summary.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (input_dir / "benchmark_summary.md").write_text(
        _markdown_report(result), encoding="utf-8"
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", type=Path, default=Path("artifacts/ffd-b-2x2-sdp-v2"))
    args = parser.parse_args()
    result = run_benchmark(args.input_dir)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
