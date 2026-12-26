"""Exact, solver-free Stage 1 acceptance tests; no numerical tolerances."""
from fractions import Fraction as F

from experiments.ffd_bivariate_sdp.exact_verifier import (
    Q0_BASIS,
    Q1_BASIS,
    Q2_BASIS,
    bernstein_coefficients_degree_3,
    box_module_boundary_polynomial,
    constant_dual_functional,
    determinant_polynomial,
    exact_psd_ldlt,
    folded_control_net,
    identity_control_net,
    run_exact_self_tests,
    verify_dual_certificate,
    verify_primal_certificate,
)


def _zero_gram(basis):
    return [[F(0) for _ in basis] for _ in basis]


def test_all_three_exact_stage1_self_tests_pass():
    result = run_exact_self_tests()
    assert result["all_pass"], result["checks"]
    assert all(result["checks"].values())


def test_1_identity_net_exact_primal_and_bernstein_values():
    polynomial = determinant_polynomial(identity_control_net())
    q0, q1, q2 = _zero_gram(Q0_BASIS), _zero_gram(Q1_BASIS), _zero_gram(Q2_BASIS)
    q0[0][0] = F(1)

    assert polynomial == {(0, 0): F(1)}
    assert bernstein_coefficients_degree_3(polynomial) == (F(1),) * 16
    result = verify_primal_certificate(polynomial, q0, q1, q2)
    assert result["verified"] is True
    assert result["residual"] == (F(0),) * 25
    assert result["gram_psd"] == (True, True, True)


def test_2_transposed_identity_fold_has_constant_minus_one_and_e00_dual():
    polynomial = determinant_polynomial(folded_control_net())
    functional = constant_dual_functional()

    assert polynomial == {(0, 0): F(-1)}
    assert bernstein_coefficients_degree_3(polynomial) == (F(-1),) * 16

    result = verify_dual_certificate(polynomial, functional)
    assert result["verified"] is True
    assert result["pairing"] == F(-1)
    assert result["moment_psd"] == (True, True, True)

    m0, m1, m2 = result["moment_matrices"]
    expected_m0 = tuple(
        tuple(F(1) if i == 0 and j == 0 else F(0) for j in range(9))
        for i in range(9)
    )
    assert m0 == expected_m0
    assert m1 == tuple(tuple(F(0) for _ in range(6)) for _ in range(6))
    assert m2 == tuple(tuple(F(0) for _ in range(6)) for _ in range(6))

    # Both localizing matrices exercise zero-pivot/zero-remainder acceptance.
    assert exact_psd_ldlt(m1)["reason"] == "zero_remainder"
    assert exact_psd_ldlt(m2)["reason"] == "zero_remainder"


def test_3_nontrivial_box_module_element_is_boundary_feasible():
    polynomial = box_module_boundary_polynomial()
    q0, q1, q2 = _zero_gram(Q0_BASIS), _zero_gram(Q1_BASIS), _zero_gram(Q2_BASIS)
    q1[0][0] = F(1)
    q2[0][0] = F(1)

    u = (F(0), F(1, 3), F(1, 3), F(0))
    expected = tuple(u[i] + u[j] for i in range(4) for j in range(4))
    coefficients = bernstein_coefficients_degree_3(polynomial)
    result = verify_primal_certificate(polynomial, q0, q1, q2)

    assert polynomial == {
        (1, 0): F(1),
        (2, 0): F(-1),
        (0, 1): F(1),
        (0, 2): F(-1),
    }
    assert coefficients == expected
    assert min(coefficients) == F(0)
    assert max(coefficients) == F(2, 3)
    assert all(value >= F(0) for value in coefficients)
    assert result["verified"] is True
    assert result["residual"] == (F(0),) * 25


def test_exact_psd_ldlt_accepts_singular_and_rejects_indefinite_matrices():
    assert exact_psd_ldlt([[F(0), F(0)], [F(0), F(2)]])["is_psd"]
    assert exact_psd_ldlt([[F(1), F(1)], [F(1), F(1)]])["is_psd"]
    assert not exact_psd_ldlt([[F(0), F(1)], [F(1), F(0)]])["is_psd"]


def test_exact_psd_ldlt_reports_negative_schur_pivot():
    result = exact_psd_ldlt([[F(1), F(0)], [F(0), F(-1)]])
    assert not result["is_psd"]
    assert result["reason"] == "negative_diagonal"
    assert result["failure_pivot"] == F(-1)
    assert result["failure_index"] == 1


def test_primal_rejects_nonzero_matching_residual():
    polynomial = {(0, 0): F(1)}
    q0, q1, q2 = _zero_gram(Q0_BASIS), _zero_gram(Q1_BASIS), _zero_gram(Q2_BASIS)
    result = verify_primal_certificate(polynomial, q0, q1, q2)
    assert not result["verified"]
    assert result["residual"][0] == F(-1)


def test_dual_rejects_wrong_normalization():
    polynomial = determinant_polynomial(folded_control_net())
    functional = [F(0)] * 25
    functional[0] = F(2)
    assert not verify_dual_certificate(polynomial, functional)["verified"]


def test_exact_exposing_functional_proves_boundary_sample_face():
    from experiments.ffd_bivariate_sdp.exact_verifier import (
        box_module_boundary_polynomial,
        verify_exposing_functional,
    )

    polynomial = box_module_boundary_polynomial()
    evaluation_at_origin = (F(1),) + (F(0),) * 24
    result = verify_exposing_functional(polynomial, evaluation_at_origin)
    assert result["verified"], result
    assert result["pairing"] == F(0)
    assert result["moment_psd"] == (True, True, True)
    assert result["moment_ranks"] == (1, 0, 0)
    assert len(result["kernel_bases"][0]) == 8
    assert len(result["kernel_bases"][1]) == 6
    assert len(result["kernel_bases"][2]) == 6


def test_four_corner_exposure_strictly_improves_boundary_face():
    from experiments.ffd_bivariate_sdp.exact_verifier import (
        box_module_boundary_polynomial,
        evaluation_functional,
        verify_exposing_functional,
    )

    polynomial = box_module_boundary_polynomial()
    corner_functionals = (
        evaluation_functional(F(0), F(0), F(1)),
        evaluation_functional(F(1), F(0), F(1)),
        evaluation_functional(F(0), F(1), F(1)),
        evaluation_functional(F(1), F(1), F(1)),
    )
    functional = tuple(
        sum((corner[index] for corner in corner_functionals), F(0))
        for index in range(25)
    )

    result = verify_exposing_functional(polynomial, functional)
    assert result["verified"], result
    assert result["pairing"] == F(0)
    assert result["moment_psd"] == (True, True, True)
    assert result["moment_ranks"] == (4, 0, 0)
    assert tuple(len(kernel) for kernel in result["kernel_bases"]) == (5, 6, 6)

    # The four-corner witness exposes a strictly smaller Q0 face than
    # evaluation at the origin alone (rank 4 rather than rank 1).
    origin = evaluation_functional(F(0), F(0), F(1))
    origin_result = verify_exposing_functional(polynomial, origin)
    assert origin_result["verified"]
    assert result["moment_ranks"][0] > origin_result["moment_ranks"][0]
