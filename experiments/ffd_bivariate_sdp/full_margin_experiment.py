"""Full-cone relative-margin experiment; no unproved Gram-row deletion."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from experiments.ffd_bivariate_sdp.sampling import (
    generate_near_fold_sample,
    generate_near_identity_samples,
)
from experiments.ffd_bivariate_sdp.sdp_runner import run_sdp_candidate

DENOMINATOR_BOUND = 1_000_000_000_000


def run_full_margin_experiment(output: Path, sample_limit: int | None = None):
    samples = generate_near_identity_samples(samples_per_sigma=3)
    samples.append(generate_near_fold_sample())
    if sample_limit is not None:
        if sample_limit <= 0:
            raise ValueError("sample_limit must be positive")
        samples = samples[:sample_limit]
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    for index, sample in enumerate(samples):
        result = run_sdp_candidate(
            sample["determinant"], kind="margin",
            denominator_bound=DENOMINATOR_BOUND, hard_cap_sec=5.0,
        )
        rows.append({
            "sample_index": index,
            "regime": sample["provenance"]["regime"],
            "sigma": str(sample["provenance"]["sigma"]),
            "seed": sample["provenance"]["seed"],
            "relative_margin_t_star": result.get("relative_margin_t_star"),
            "full_face_interior_verified": result.get("full_face_interior_verified"),
            "exact_primal_certificate": result.get("certificate"),
            "status": result["status"],
            "timeout_stage": result["timeout_stage"],
            "wall_time_sec": result.get("parent_wall_time_sec", result["wall_time_sec"]),
            "attempts": result["attempts"],
        })
    summary = {
        "spec_version": "ffd-b-2x2-full-cone-margin-v1",
        "formulation": "full 9x9/6x6/6x6 Gram blocks; all 25 matching equations",
        "margin_definition": "max t subject to Q0>=tI9, Q1>=tI6, Q2>=tI6, Aq=b",
        "interpretation": (
            "Numerical relative-interior diagnostic only; not an exact certificate "
            "or a facial-reduction proof."
        ),
        "sample_count": len(rows),
        "results": rows,
    }
    (output / "full_cone_margin_summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/ffd-b-2x2-full-margin"))
    parser.add_argument("--sample-limit", type=int)
    args = parser.parse_args()
    print(json.dumps(run_full_margin_experiment(args.output_dir, args.sample_limit),
                     indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
