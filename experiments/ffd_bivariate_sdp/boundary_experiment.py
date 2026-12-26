"""Run the exact Bernstein-boundary primal/dual experiment."""
from __future__ import annotations

import argparse
import json
from fractions import Fraction
from pathlib import Path

from experiments.ffd_bivariate_sdp.boundary_sampling import (
    DEFAULT_BERNSTEIN_EPSILON,
    generate_boundary_bernstein_samples,
)
from experiments.ffd_bivariate_sdp.experiment import (
    DENOMINATOR_BOUND,
    _json_default,
    _rational_net,
    build_artifact,
)
from experiments.ffd_bivariate_sdp.sdp_runner import run_sdp_candidate

Q = Fraction
HARD_CAP_SEC = 5.0


def run_boundary_experiment(
    output_dir: Path,
    *,
    sample_count: int = 8,
    seed_base: int = 20_261_226,
    epsilon: Q = DEFAULT_BERNSTEIN_EPSILON,
):
    output_dir.mkdir(parents=True, exist_ok=True)
    samples = generate_boundary_bernstein_samples(
        seed_base=seed_base, sample_count=sample_count, epsilon=epsilon
    )
    summary = {
        "spec_version": "ffd-b-2x2-boundary-bernstein-v1",
        "cone_tag": "qm",
        "sampling": {
            "family": "separable biquadratic determinant-image maps",
            "sample_count": sample_count,
            "seed_base": seed_base,
            "bernstein_epsilon": str(epsilon),
            "acceptance": "all 16 exact degree-(3,3) Bernstein coefficients >= 0 and 0 < min <= epsilon",
            "grid_filter_role": "diagnostic only; not used for sample acceptance",
        },
        "counts": {},
        "samples": [],
        "mathematical_conclusion": "ABSTAIN_PENDING_EXACT_CERTIFICATES",
    }

    for index, sample in enumerate(samples):
        primal = run_sdp_candidate(
            sample["determinant"], kind="primal",
            denominator_bound=DENOMINATOR_BOUND, hard_cap_sec=HARD_CAP_SEC,
        )
        dual = run_sdp_candidate(
            sample["determinant"], kind="dual",
            denominator_bound=DENOMINATOR_BOUND, hard_cap_sec=HARD_CAP_SEC,
        )
        artifact = build_artifact(sample, primal, dual)
        # Remove the legacy grid-near-fold label: this experiment is selected
        # by exact Bernstein coefficients, not by the old grid determinant.
        artifact.pop("eps_fold", None)
        artifact["spec_version"] = "ffd-b-2x2-boundary-bernstein-v1"
        artifact["boundary_bernstein"] = {
            "epsilon": str(epsilon),
            "minimum": str(sample["bernstein_min"]),
            "maximum": str(sample["bernstein_max"]),
            "all_nonnegative_exact": True,
            "coefficients": [str(v) for v in sample["bernstein_coefficients"]],
        }
        artifact["witness_net_P_ij"] = _rational_net(sample["net"])
        artifact["sampling_provenance"]["grid_det_filter"] = (
            "diagnostic only; exact Bernstein coefficients determine acceptance"
        )
        filename = f"{index:02d}_boundary_bernstein_seed-{sample['provenance']['seed']}.json"
        (output_dir / filename).write_text(
            json.dumps(artifact, indent=2, sort_keys=True, default=_json_default) + "\n",
            encoding="utf-8",
        )
        decision = artifact["decision"]
        summary["counts"][decision] = summary["counts"].get(decision, 0) + 1
        summary["samples"].append({
            "artifact": filename,
            "seed": sample["provenance"]["seed"],
            "bernstein_min": str(sample["bernstein_min"]),
            "bernstein_max": str(sample["bernstein_max"]),
            "primal_status": primal["status"],
            "dual_status": dual["status"],
            "decision": decision,
        })

    separators = summary["counts"].get("SEP_BERNSTEIN_OVER_SOS", 0)
    if separators:
        summary["mathematical_conclusion"] = (
            "VERIFIED_REVERSE_INCLUSION_COUNTEREXAMPLE: at least one exact "
            "Bernstein-nonnegative determinant-image sample has an exact "
            "rational dual separator from the fixed quadratic module"
        )
    elif summary["counts"].get("INCONCLUSIVE", 0):
        summary["mathematical_conclusion"] = "ABSTAIN_INCONCLUSIVE_OR_TIMEOUT"
    else:
        summary["mathematical_conclusion"] = (
            "NO_COUNTEREXAMPLE_IN_THIS_FINITE_FAMILY: sample-level primal "
            "certificates only; no universal inclusion claim"
        )
    summary_path = output_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/ffd-b-2x2-boundary-bernstein"))
    parser.add_argument("--samples", type=int, default=8)
    parser.add_argument("--seed-base", type=int, default=20_261_226)
    parser.add_argument("--epsilon", default="1/10000")
    args = parser.parse_args()
    summary = run_boundary_experiment(
        args.output_dir, sample_count=args.samples, seed_base=args.seed_base,
        epsilon=Q(args.epsilon),
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
