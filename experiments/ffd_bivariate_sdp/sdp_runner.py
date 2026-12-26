"""Parent-side hard-cap enforcement for isolated staged SDP worker processes."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from fractions import Fraction
from typing import Any

from experiments.sdp_common.backend import backend_versions


def run_sdp_candidate(
    polynomial: dict[tuple[int, int], Fraction],
    *,
    kind: str,
    denominator_bound: int = 1_000_000,
    hard_cap_sec: float = 5.0,
) -> dict[str, Any]:
    if kind not in {"primal", "dual", "margin"}:
        raise ValueError("kind must be primal or dual")
    if hard_cap_sec <= 0 or hard_cap_sec > 5.0:
        raise ValueError("hard_cap_sec must be in (0, 5.0]")
    payload = {
        "kind": kind,
        "denominator_bound": denominator_bound,
        "polynomial": [
            {"k": k, "l": ell, "coefficient": str(value)}
            for (k, ell), value in sorted(polynomial.items())
        ],
    }
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "experiments.ffd_bivariate_sdp.sdp_worker",
            ],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            timeout=hard_cap_sec,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "status": "ABSTAIN_TIMEOUT",
            "timeout_stage": f"hard_cap_{hard_cap_sec:.1f}s",
            "wall_time_sec": time.perf_counter() - started,
            "attempts": [],
            "versions": backend_versions(),
            "certificate": None,
        }

    wall_time = time.perf_counter() - started
    if completed.returncode != 0:
        return {
            "status": "ABSTAIN_WORKER_ERROR",
            "timeout_stage": "none",
            "wall_time_sec": wall_time,
            "attempts": [],
            "versions": backend_versions(),
            "worker_error": completed.stderr[-4000:],
            "certificate": None,
        }
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return {
            "status": "ABSTAIN_WORKER_ERROR",
            "timeout_stage": "none",
            "wall_time_sec": wall_time,
            "attempts": [],
            "versions": backend_versions(),
            "worker_error": "worker did not emit valid JSON",
            "certificate": None,
        }
    result["parent_wall_time_sec"] = wall_time
    result["hard_cap_sec"] = hard_cap_sec
    return result
