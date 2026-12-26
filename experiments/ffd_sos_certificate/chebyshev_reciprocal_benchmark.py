"""Chebyshev-versus-Taylor reciprocal-majorant benchmark.

This is the reusable numerical kernel for the affine-determinant thickness
family. It deliberately does not claim an SOS/compliance gap: the original
FEM/SOS backend modules (exp4_bernstein_scaling, exp8_exchange_u and
exp5b_sos_direct) are not present in this repository. Supply certified or
independently computed theta_m values from that model to compare degrees and
reciprocal-majorant slack without fabricating a structural bound.
"""
from __future__ import annotations

import argparse
import json
import math
import time
from typing import Iterable

import numpy as np
from numpy.polynomial import chebyshev as Ch


def chebyshev_reciprocal(thickness: float, degree: int) -> tuple[np.ndarray, float]:
    """Return monomial coefficients p_n(r) and a uniform absolute tail bound.

    For |r| <= thickness < 1, p_n is the degree-n Chebyshev truncation of
    1/(1+r), and p_n + eps is a one-sided majorant. Coefficients are in
    ascending monomial order.
    """
    th = float(thickness)
    if not math.isfinite(th) or not 0.0 <= th < 1.0:
        raise ValueError("thickness must be finite and in [0, 1)")
    if degree < 0:
        raise ValueError("degree must be nonnegative")
    if th == 0.0:
        return np.array([1.0]), 0.0

    root = math.sqrt((1.0 - th) * (1.0 + th))
    rho = (1.0 + root) / th
    scale = 1.0 / root
    cheb = np.zeros(degree + 1)
    cheb[0] = scale
    for k in range(1, degree + 1):
        cheb[k] = 2.0 * scale * (-1.0 / rho) ** k
    # T_k(r/th): divide the coefficient of r^j by th^j.
    monomial = Ch.cheb2poly(cheb) / th ** np.arange(degree + 1)
    eps = 2.0 * scale * rho ** (-(degree + 1)) / (1.0 - 1.0 / rho)
    return monomial, float(eps)


def taylor_reciprocal(thickness: float, order: int) -> tuple[np.ndarray, float]:
    """Return sum_{k=0}^{order-1}(-r)^k and its uniform tail bound."""
    th = float(thickness)
    if not math.isfinite(th) or not 0.0 <= th < 1.0:
        raise ValueError("thickness must be finite and in [0, 1)")
    if order < 1:
        raise ValueError("order must be positive")
    coeff = (-1.0) ** np.arange(order, dtype=float)
    eps = th**order / (1.0 - th)
    return coeff, float(eps)


def first_order(
    method: str, thickness: float, slack_tolerance: float, max_order: int = 512
) -> tuple[int, float, float]:
    """Find first degree/order whose two-sided slack bound is within tolerance."""
    if slack_tolerance <= 0 or not math.isfinite(slack_tolerance):
        raise ValueError("slack_tolerance must be finite and positive")
    for order in range(1, max_order + 1):
        if method == "chebyshev":
            _, eps = chebyshev_reciprocal(thickness, order)
        elif method == "taylor":
            _, eps = taylor_reciprocal(thickness, order)
        else:
            raise ValueError("method must be chebyshev or taylor")
        slack = 2.0 * eps
        if slack <= slack_tolerance:
            return order, eps, slack
    raise RuntimeError(f"{method} did not reach tolerance by order {max_order}")


def benchmark_case(m: int, thickness: float, B: float, mesh: str,
                   tolerance: float) -> dict:
    """Compare polynomial degree, slack and construction time at fixed theta."""
    if m < 1:
        raise ValueError("m must be positive")
    result = {
        "m": m, "B": B, "mesh": mesh, "theta": thickness,
        "slack_tolerance": tolerance,
    }
    for method in ("chebyshev", "taylor"):
        start = time.perf_counter()
        order, eps, slack = first_order(method, thickness, tolerance)
        if method == "chebyshev":
            coeff, _ = chebyshev_reciprocal(thickness, order)
        else:
            coeff, _ = taylor_reciprocal(thickness, order)
        elapsed = time.perf_counter() - start
        result[method] = {
            "degree": order if method == "chebyshev" else order - 1,
            "order": order,
            "tail_bound": eps,
            "majorant_slack_upper_bound": slack,
            "monomial_coefficient_l1": float(np.sum(np.abs(coeff))),
            "construction_seconds": elapsed,
        }
    result["sos_gap_pct"] = None
    result["sos_runtime_seconds"] = None
    result["status"] = "RECIPROCAL_KERNEL_ONLY_SOS_BACKEND_UNAVAILABLE"
    return result


def parse_theta(items: Iterable[str]) -> dict[int, float]:
    values: dict[int, float] = {}
    for item in items:
        try:
            m_text, theta_text = item.split(":", 1)
            m, theta = int(m_text), float(theta_text)
        except (ValueError, TypeError) as exc:
            raise argparse.ArgumentTypeError("theta entries must have form M:THETA") from exc
        if m in values:
            raise argparse.ArgumentTypeError(f"duplicate theta for m={m}")
        if not math.isfinite(theta) or not 0.0 <= theta < 1.0:
            raise argparse.ArgumentTypeError("theta must be finite and in [0, 1)")
        values[m] = theta
    return values


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--B", type=float, default=0.1)
    parser.add_argument("--mesh", default="4x2")
    parser.add_argument("--parameters", nargs="+", type=int, default=[4, 5, 6])
    parser.add_argument("--theta", nargs="+", required=True, metavar="M:THETA",
                        help="model-derived thickness gate for each m, e.g. 4:0.2 5:0.25")
    parser.add_argument("--slack-tolerance", type=float, default=1e-4)
    args = parser.parse_args()
    theta = parse_theta(args.theta)
    missing = sorted(set(args.parameters) - set(theta))
    if missing:
        parser.error(f"missing model-derived theta values for m={missing}")
    if not math.isfinite(args.B) or args.B <= 0:
        parser.error("B must be finite and positive")
    output = [
        benchmark_case(m, theta[m], args.B, args.mesh, args.slack_tolerance)
        for m in args.parameters
    ]
    print(json.dumps({
        "benchmark": "affine_determinant_reciprocal_majorant",
        "interpretation": (
            "Majorant slack and polynomial construction only. SOS/compliance "
            "gap and SOS runtime are null until the FEM/exchange/SDP backend is restored."
        ),
        "results": output,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
