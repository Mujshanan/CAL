from fractions import Fraction as F

import pytest

from experiments.ffd_bivariate_sdp.exact_verifier import (
    Q0_BASIS,
    Q1_BASIS,
    Q2_BASIS,
    bernstein_coefficients_degree_3,
    determinant_polynomial,
    exact_psd_ldlt,
    evaluation_functional,
    folded_control_net,
    identity_control_net,
    run_exact_self_tests,
    verify_dual_certificate,
    verify_primal_certificate,
)


def test_exact_self_tests_all_pass():
    result = run_exact_self_tests()
    assert result["all_pass"], result["checks"]


def test_identity_net_primal_and_bernstein_expected_values():
    polynomial = determinant_polynomial(identity_control_net())
    q0 = [[F(0) for _ in Q0_BASIS] for _ in Q0_BASIS]
    q1 = [[F(0) for _ in Q1_BASIS] for _ in Q1_BASIS]
    q2 = [[F(0) for _ in Q2_BASIS] for _ in Q2_BASIS]
    q0[0][0] = F(1)
    assert polynomial == {(0, 0): F(1)}
    assert bernstein_coefficients_degree_3(polynomial) == (F(1),) * 16
    result = verify_primal_certificate(polynomial, q0, q1, q2)
    assert result["verified"]
    assert result["residual"] == (F(0),) * 25


def test_folded_net_exact_bernstein_vector_and_dual():
    polynomial = determinant_polynomial(folded_control_net())
    expected = tuple(
        value
        for value in (F(1), F(1, 3), F(-1, 3), F(-1))
        for _ in range(4)
    )
    assert bernstein_coefficients_degree_3(polynomial) == expected
    functional = evaluation_functional(F(3, 4), F(1, 2), F(2))
    result = verify_dual_certificate(polynomial, functional)
    assert result["verified"]
    assert result["pairing"] == F(-1)
    assert result["moment_psd"] == (True, True, True)


def test_psd_symmetric_pivoting_handles_singular_psd():
    assert exact_psd_ldlt([[F(0), F(0)], [F(0), F(2)]])["is_psd"]
    assert exact_psd_ldlt([[F(1), F(1)], [F(1), F(1)]])["is_psd"]
    assert not exact_psd_ldlt([[F(0), F(1)], [F(1), F(0)]])["is_psd"]


def test_primal_rejects_nonzero_matching_residual():
    polynomial = {(0, 0): F(1)}
    q0 = [[F(0) for _ in Q0_BASIS] for _ in Q0_BASIS]
    q1 = [[F(0) for _ in Q1_BASIS] for _ in Q1_BASIS]
    q2 = [[F(0) for _ in Q2_BASIS] for _ in Q2_BASIS]
    result = verify_primal_certificate(polynomial, q0, q1, q2)
    assert not result["verified"]
    assert result["residual"][0] == F(-1)


def test_dual_rejects_wrong_normalization():
    polynomial = determinant_polynomial(folded_control_net())
    functional = evaluation_functional(F(3, 4), F(1, 2), F(1))
    assert not verify_dual_certificate(polynomial, functional)["verified"]
