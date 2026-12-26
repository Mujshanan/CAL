"""Acceptance tests for the exposed 4x4 (2,2) QM face."""
from fractions import Fraction as F

from experiments.ffd_bivariate_sdp.exact_verifier import (
    box_module_boundary_polynomial,
    constant_dual_functional, determinant_polynomial, folded_control_net,
    identity_control_net, verify_dual_certificate, verify_primal_certificate,
)
from experiments.ffd_bivariate_sdp.reduced_qm import (
    EXPECTED_ZERO_ROWS, REDUCED_BASIS, REDUCED_FULL_INDICES,
    check_structure, embed_full, matching_matrix, matching_rank,
    rationalize_primal, variable_layout, verify_reduced_dual, zero_row_indices,
)


def _zeros(n):
    return [[F(0) for _ in range(n)] for _ in range(n)]


def test_reduced_map_shape_order_rank_and_zero_rows():
    matrix = matching_matrix()
    assert len(matrix) == 25 and all(len(row) == 30 for row in matrix)
    assert REDUCED_BASIS == ((0, 0), (0, 1), (1, 0), (1, 1))
    assert len(variable_layout()) == 30
    assert variable_layout()[:10] == tuple(
        ("q0", i, j) for i, j in
        ((0, 0), (0, 1), (0, 2), (0, 3), (1, 1),
         (1, 2), (1, 3), (2, 2), (2, 3), (3, 3))
    )
    assert check_structure() == {
        "variables": 30, "rank": 21, "nullity": 9,
        "zero_rows": EXPECTED_ZERO_ROWS, "deleted_rows": 9,
    }
    assert matching_rank() == 21
    assert zero_row_indices() == EXPECTED_ZERO_ROWS
    assert any(matrix[8])  # flat index 8 is (1,3), i.e. x*y^3
    assert not any(matrix[18])  # flat index 18 is the forced (3,3) zero
    assert any(matrix[5 * 4 + 0]) and any(matrix[5 * 0 + 4])
    assert sum(any(matrix[5 * k + ell]) for k in range(4) for ell in range(4)) == 15
    assert set(v for row in matrix for v in row) <= {-2, -1, 0, 1, 2}


def test_reduced_embedding_uses_exact_deleted_zero_rows():
    reduced = (_zeros(4), _zeros(4), _zeros(4))
    full = embed_full(reduced)
    assert tuple(map(len, full)) == (9, 6, 6)
    for matrix, retained in zip(full, REDUCED_FULL_INDICES):
        deleted = set(range(len(matrix))) - set(retained)
        assert all(matrix[i][j] == 0 for i in deleted for j in range(len(matrix)))
        assert all(matrix[i][j] == 0 for j in deleted for i in range(len(matrix)))


def test_identity_primal_certificate_matches_full_verifier():
    polynomial = determinant_polynomial(identity_control_net())
    q0, q1, q2 = _zeros(4), _zeros(4), _zeros(4)
    q0[0][0] = F(1)
    reduced = (q0, q1, q2)
    exact = verify_primal_certificate(polynomial, *embed_full(reduced))
    assert exact["verified"]
    assert exact["residual"] == (F(0),) * 25


def test_folded_net_e00_dual_witness_on_reduced_face():
    polynomial = determinant_polynomial(folded_control_net())
    result = verify_reduced_dual(polynomial, constant_dual_functional())
    assert result["verified"]
    assert result["pairing"] == F(-1)
    assert result["moment_psd"] == (True, True, True)
    assert result["moment_matrices"][0][0][0] == F(1)
    assert all(value == 0 for matrix in result["moment_matrices"][1:]
               for row in matrix for value in row)


def test_boundary_module_element_exact_certificate_and_full_equivalence():
    polynomial = box_module_boundary_polynomial()
    q0, q1, q2 = _zeros(4), _zeros(4), _zeros(4)
    q1[0][0] = F(1)
    q2[0][0] = F(1)
    full = embed_full((q0, q1, q2))
    exact = verify_primal_certificate(polynomial, *full)
    assert exact["verified"]
    assert exact["residual"] == (F(0),) * 25
    assert full[1][0][0] == full[2][0][0] == F(1)


def test_rational_recovery_pins_nine_free_coordinates_and_checks_all_25_rows():
    polynomial = determinant_polynomial(identity_control_net())
    q0, q1, q2 = _zeros(4), _zeros(4), _zeros(4)
    q0[0][0] = F(1)
    result = rationalize_primal(polynomial, (q0, q1, q2))
    assert result["verified"], result
    assert result["matching_rank"] == 21
    assert result["nullity"] == 9
    assert result["residual"] == (F(0),) * 25


def test_reduced_and_full_dual_acceptance_agree_for_folded_net():
    polynomial = determinant_polynomial(folded_control_net())
    functional = constant_dual_functional()
    full = verify_dual_certificate(polynomial, functional)
    reduced = verify_reduced_dual(polynomial, functional)
    assert full["verified"] and reduced["verified"]
    assert full["pairing"] == reduced["pairing"] == F(-1)


def test_boundary_rationalization_pins_nonzero_nullspace_coordinates():
    polynomial = box_module_boundary_polynomial()
    q0, q1, q2 = _zeros(4), _zeros(4), _zeros(4)
    q1[0][0] = F(1)
    q2[0][0] = F(1)
    result = rationalize_primal(polynomial, (q0, q1, q2))
    assert result["verified"], result
    assert result["nullity"] == 9
    assert result["residual"] == (F(0),) * 25
    assert result["gram_matrices_reduced"][1][0][0] == F(1)
    assert result["gram_matrices_reduced"][2][0][0] == F(1)


def test_nine_row_deletion_is_not_equivalent_to_full_qm_cone():
    # Full-basis exact certificate: y^4 + y(1-y)y^2 = y^3.
    polynomial = {(0, 3): F(1)}
    q0 = _zeros(9)
    q1 = _zeros(6)
    q2 = _zeros(6)
    q0[2][2] = F(1)  # Q0 basis exponent (0,2), proposed deleted row.
    q2[1][1] = F(1)  # Q2 basis exponent (0,1).
    full = verify_primal_certificate(polynomial, q0, q1, q2)
    assert full["verified"], full

    # In the proposed reduced map, coefficient (0,4) is exactly
    # -Q2[(0,1),(0,1)]; RHS zero forces this diagonal to zero.
    matrix = matching_matrix()
    layout = variable_layout()
    row_y4 = 5 * 0 + 4
    y4_columns = [i for i, value in enumerate(matrix[row_y4]) if value]
    assert len(y4_columns) == 1
    tag, i, j = layout[y4_columns[0]]
    assert (tag, i, j) == ("q2", 1, 1)
    assert matrix[row_y4][y4_columns[0]] == F(-1)

    # PSD then kills the entire reduced Q2 row for basis monomial y.
    # Every possible (0,3) contribution uses that row, while Q0 has
    # y-degree at most two and Q1 carries a positive x power.
    row_y3 = 5 * 0 + 3
    y3_columns = [i for i, value in enumerate(matrix[row_y3]) if value]
    assert y3_columns
    assert all(layout[i][0] == "q2" and 1 in layout[i][1:]
               for i in y3_columns)


def test_common_four_block_margin_is_forced_nonpositive_on_this_map():
    matrix = matching_matrix()
    layout = variable_layout()
    forced = {
        (4, 0): ("q1", 2, 2),
        (4, 2): ("q1", 3, 3),
        (0, 4): ("q2", 1, 1),
        (2, 4): ("q2", 3, 3),
    }
    for exponent, descriptor in forced.items():
        row = 5 * exponent[0] + exponent[1]
        columns = [i for i, value in enumerate(matrix[row]) if value]
        assert len(columns) == 1
        assert layout[columns[0]] == descriptor
        assert matrix[row][columns[0]] == F(-1)
    # With zero padding RHS, PSD forces these four diagonals to zero;
    # hence Q1 and Q2 cannot satisfy Q_i >= t I_4 for any t > 0.
