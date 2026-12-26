from fractions import Fraction as F

import pytest

from experiments.ffd_bivariate_sdp.exact_verifier import (
    determinant_polynomial,
    folded_control_net,
    identity_control_net,
    verify_dual_certificate,
    verify_primal_certificate,
)
from experiments.ffd_bivariate_sdp.sdp_models import (
    build_dual_problem,
    build_primal_problem,
)
from experiments.sdp_common.backend import backend_versions, solve_problem


pytestmark = pytest.mark.sdp


def test_pinned_sdp_backend_versions():
    versions = backend_versions()
    assert versions["backend_name"] == "SCS"
    assert versions["scs"] == "3.4.0"
    assert versions["cvxpy"] == "1.10.0"


def test_identity_net_primal_sdp_returns_rationalizable_solution():
    polynomial = determinant_polynomial(identity_control_net())
    problem, grams = build_primal_problem(polynomial)
    result = solve_problem(problem, time_limit_secs=2.0)
    assert result["status"] in {"optimal", "optimal_inaccurate"}, result
    assert all(matrix.value is not None for matrix in grams)
    assert result["versions"]["scs"] == "3.4.0"


def test_folded_net_dual_sdp_returns_candidate():
    polynomial = determinant_polynomial(folded_control_net())
    problem, functional = build_dual_problem(polynomial)
    result = solve_problem(problem, time_limit_secs=2.0)
    assert result["status"] in {"optimal", "optimal_inaccurate"}, result
    assert functional.value is not None
    assert result["versions"]["cvxpy"] == "1.10.0"


def test_exact_dual_witness_remains_independent_of_solver():
    polynomial = determinant_polynomial(folded_control_net())
    functional = tuple(
        F(2) * F(3, 4) ** k * F(1, 2) ** ell
        for k in range(5)
        for ell in range(5)
    )
    assert verify_dual_certificate(polynomial, functional)["verified"]


def test_exact_primal_witness_remains_independent_of_solver():
    polynomial = determinant_polynomial(identity_control_net())
    q0 = [[F(0) for _ in range(9)] for _ in range(9)]
    q1 = [[F(0) for _ in range(6)] for _ in range(6)]
    q2 = [[F(0) for _ in range(6)] for _ in range(6)]
    q0[0][0] = F(1)
    assert verify_primal_certificate(polynomial, q0, q1, q2)["verified"]
