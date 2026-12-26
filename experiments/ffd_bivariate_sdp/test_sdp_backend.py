from fractions import Fraction as F

from experiments.ffd_bivariate_sdp.exact_verifier import (
    determinant_polynomial,
    folded_control_net,
    identity_control_net,
    verify_dual_certificate,
)
from experiments.ffd_bivariate_sdp.rationalization import (
    rationalize_primal_candidate,
)
from experiments.ffd_bivariate_sdp.sdp_models import (
    build_dual_problem,
    build_primal_problem,
)
from experiments.sdp_common.backend import backend_versions, solve_problem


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
    rationalized = rationalize_primal_candidate(
        polynomial,
        [matrix.value.tolist() for matrix in grams],
        denominator_bound=1_000_000,
    )
    assert rationalized["verified"], rationalized
    assert rationalized["exact_verification"]["residual"] == (F(0),) * 25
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
    functional = (F(1),) + (F(0),) * 24
    result = verify_dual_certificate(polynomial, functional)
    assert result["verified"]
    assert result["pairing"] == F(-1)
    assert result["moment_psd"] == (True, True, True)
    assert result["moment_matrices"][1] == tuple(
        tuple(F(0) for _ in range(6)) for _ in range(6)
    )


def test_reduced_identity_primal_sdp_returns_t_star_and_exact_certificate():
    from experiments.ffd_bivariate_sdp.sdp_models import build_reduced_primal_problem
    from experiments.ffd_bivariate_sdp.reduced_qm import rationalize_primal

    polynomial = determinant_polynomial(identity_control_net())
    problem, grams, margin = build_reduced_primal_problem(polynomial)
    result = solve_problem(problem, time_limit_secs=3.0)
    assert result["status"] in {"optimal", "optimal_inaccurate"}, result
    assert margin.value is not None
    assert all(matrix.value is not None for matrix in grams)
    rationalized = rationalize_primal(
        polynomial, [matrix.value.tolist() for matrix in grams],
        denominator_bound=10**12,
    )
    assert rationalized["verified"], rationalized
    assert rationalized["residual"] == (F(0),) * 25


def test_reduced_folded_dual_sdp_uses_the_exposed_face():
    from experiments.ffd_bivariate_sdp.sdp_models import build_reduced_dual_problem

    polynomial = determinant_polynomial(folded_control_net())
    problem, functional = build_reduced_dual_problem(polynomial)
    result = solve_problem(problem, time_limit_secs=3.0)
    assert result["status"] in {"optimal", "optimal_inaccurate"}, result
    assert functional.value is not None
