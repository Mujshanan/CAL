import numpy as np
import pytest

from chebyshev_reciprocal_benchmark import (
    benchmark_case,
    chebyshev_reciprocal,
    first_order,
    taylor_reciprocal,
)


@pytest.mark.parametrize("theta", [0.0, 1e-8, 0.1, 0.35, 0.7])
def test_chebyshev_majorant_bounds_reciprocal(theta):
    coeff, eps = chebyshev_reciprocal(theta, 18)
    points = np.array([0.0]) if theta == 0 else np.linspace(-theta, theta, 501)
    p = np.polynomial.polynomial.polyval(points, coeff)
    error = 1.0 / (1.0 + points) - p
    assert np.max(np.abs(error)) <= eps * (1.0 + 2e-9) + 2e-13
    assert np.min(p + eps - 1.0 / (1.0 + points)) >= -2e-12


@pytest.mark.parametrize("theta", [0.0, 1e-8, 0.1, 0.35, 0.7])
def test_taylor_majorant_bounds_reciprocal(theta):
    coeff, eps = taylor_reciprocal(theta, 18)
    points = np.array([0.0]) if theta == 0 else np.linspace(-theta, theta, 501)
    p = np.polynomial.polynomial.polyval(points, coeff)
    error = 1.0 / (1.0 + points) - p
    assert np.max(np.abs(error)) <= eps * (1.0 + 2e-9) + 2e-13
    assert np.min(p + eps - 1.0 / (1.0 + points)) >= -2e-12


def test_zero_thickness_is_exact():
    coeff, eps = chebyshev_reciprocal(0.0, 5)
    assert np.array_equal(coeff, np.array([1.0]))
    assert eps == 0.0


@pytest.mark.parametrize("theta", [-0.1, 1.0, float("nan"), float("inf")])
def test_rejects_invalid_thickness(theta):
    with pytest.raises(ValueError):
        chebyshev_reciprocal(theta, 3)
    with pytest.raises(ValueError):
        taylor_reciprocal(theta, 3)


def test_chebyshev_and_taylor_find_finite_orders():
    for method in ("chebyshev", "taylor"):
        order, eps, slack = first_order(method, 0.25, 1e-5)
        assert order >= 1
        assert eps >= 0
        assert slack <= 1e-5


def test_benchmark_does_not_claim_sos_gap():
    result = benchmark_case(4, 0.2, 0.1, "4x2", 1e-4)
    assert result["sos_gap_pct"] is None
    assert result["sos_runtime_seconds"] is None
    assert result["status"] == "RECIPROCAL_KERNEL_ONLY_SOS_BACKEND_UNAVAILABLE"
