"""Explicit CVXPY/SCS adapter shared by CAL's research SDP experiments."""
from __future__ import annotations

import platform
import time
from importlib.metadata import PackageNotFoundError, version
from typing import Any

BACKEND_NAME = "SCS"
BACKEND_VERSION_PIN = "3.4.0"
MODELING_LAYER = "CVXPY"
MODELING_LAYER_VERSION_PIN = "1.10.0"


def backend_versions() -> dict[str, str]:
    """Return actual runtime versions; never substitute requested versions."""
    packages = ("cvxpy", "scs", "numpy", "scipy")
    result = {
        "backend_name": BACKEND_NAME,
        "modeling_layer": MODELING_LAYER,
        "python": platform.python_version(),
    }
    for package in packages:
        try:
            result[package] = version(package)
        except PackageNotFoundError:
            result[package] = "NOT_INSTALLED"
    return result


def solve_problem(
    problem: Any,
    *,
    time_limit_secs: float,
    eps_abs: float = 1e-8,
    eps_rel: float = 1e-8,
    eps_infeas: float = 1e-9,
    max_iters: int = 200_000,
) -> dict[str, Any]:
    """Solve with SCS only; no automatic fallback and no hidden warm-start cache."""
    if time_limit_secs <= 0:
        raise ValueError("time_limit_secs must be positive; zero means unlimited in SCS")
    if max_iters <= 0:
        raise ValueError("max_iters must be positive")

    import cvxpy as cp

    installed = backend_versions()
    if installed["scs"] != BACKEND_VERSION_PIN:
        raise RuntimeError(
            f"expected SCS {BACKEND_VERSION_PIN}, found {installed['scs']}"
        )
    if installed["cvxpy"] != MODELING_LAYER_VERSION_PIN:
        raise RuntimeError(
            f"expected CVXPY {MODELING_LAYER_VERSION_PIN}, found {installed['cvxpy']}"
        )

    started = time.perf_counter()
    try:
        value = problem.solve(
            solver=cp.SCS,
            verbose=False,
            warm_start=False,
            time_limit_secs=float(time_limit_secs),
            eps_abs=float(eps_abs),
            eps_rel=float(eps_rel),
            eps_infeas=float(eps_infeas),
            max_iters=int(max_iters),
            normalize=True,
            acceleration_lookback=10,
        )
        error = None
    except Exception as exc:  # solver and modeling errors become logged abstentions
        value = None
        error = f"{type(exc).__name__}: {exc}"
    wall_time = time.perf_counter() - started

    stats = getattr(problem, "solver_stats", None)
    extra = getattr(stats, "extra_stats", None) if stats is not None else None
    info = extra.get("info", {}) if isinstance(extra, dict) else {}
    return {
        "status": str(getattr(problem, "status", "solver_error")),
        "objective_value": None if value is None else float(value),
        "wall_time_sec": wall_time,
        "solver_time_sec": (
            float(getattr(stats, "solve_time", 0.0) or 0.0)
            if stats is not None
            else 0.0
        ),
        "iterations": (
            int(getattr(stats, "num_iters", 0) or 0)
            if stats is not None
            else 0
        ),
        "solver_info": info,
        "error": error,
        "versions": installed,
        "settings": {
            "time_limit_secs": float(time_limit_secs),
            "eps_abs": float(eps_abs),
            "eps_rel": float(eps_rel),
            "eps_infeas": float(eps_infeas),
            "max_iters": int(max_iters),
            "normalize": True,
            "warm_start": False,
        },
    }
