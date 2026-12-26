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




def test_full_cone_margin_model_keeps_all_gram_rows_and_matching_slots():
    from experiments.ffd_bivariate_sdp.sdp_models import (
        build_full_margin_primal_problem,
    )

    polynomial = determinant_polynomial(identity_control_net())
    problem, grams, margin = build_full_margin_primal_problem(polynomial)
    assert [gram.shape for gram in grams] == [(9, 9), (6, 6), (6, 6)]
    assert margin.shape == ()
    assert len(problem.constraints) == 31


def test_exact_exposing_functional_builds_face_relative_margin_model():
    from experiments.ffd_bivariate_sdp.exact_verifier import (
        box_module_boundary_polynomial,
    )
    from experiments.ffd_bivariate_sdp.sdp_models import (
        build_exposed_face_primal_problem,
    )

    polynomial = box_module_boundary_polynomial()
    evaluation_at_origin = (F(1),) + (F(0),) * 24
    problem, face_grams, margin, exposure = build_exposed_face_primal_problem(
        polynomial, evaluation_at_origin
    )
    assert exposure["verified"]
    assert exposure["moment_ranks"] == (1, 0, 0)
    assert [gram.shape for gram in face_grams] == [(8, 8), (6, 6), (6, 6)]
    assert margin.shape == ()
    assert len(problem.constraints) == 28
