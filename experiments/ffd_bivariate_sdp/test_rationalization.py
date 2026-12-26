from fractions import Fraction as F

from experiments.ffd_bivariate_sdp.exact_verifier import (
    Q0_BASIS,
    determinant_polynomial,
    evaluation_functional,
    folded_control_net,
    identity_control_net,
)
from experiments.ffd_bivariate_sdp.rationalization import (
    _candidate_vector,
    _independent_columns,
    _rebuild_grams,
    _variable_layout,
    matching_matrix,
    rationalize_dual_candidate,
    rationalize_primal_candidate,
)


def test_candidate_flattening_and_rebuild_use_identical_layout():
    matrices = []
    for size, offset in ((9, 0), (6, 100), (6, 200)):
        matrices.append([
            [float(offset + 10 * min(i, j) + max(i, j)) for j in range(size)]
            for i in range(size)
        ])
    vector = _candidate_vector(matrices, denominator_bound=1_000_000)
    rebuilt = _rebuild_grams(vector)
    for tag, row, col in _variable_layout():
        index = {"q0": 0, "q1": 1, "q2": 2}[tag]
        assert rebuilt[index][row][col] == F(matrices[index][row][col])


def test_matching_map_has_exact_rank_25():
    matrix = matching_matrix()
    assert len(matrix) == 25
    assert len(matrix[0]) == 87
    assert len(_independent_columns(matrix)) == 25


def test_primal_rationalization_repairs_matching_residual_exactly():
    polynomial = determinant_polynomial(identity_control_net())
    q0 = [[0.0 for _ in range(9)] for _ in range(9)]
    q1 = [[0.0 for _ in range(6)] for _ in range(6)]
    q2 = [[0.0 for _ in range(6)] for _ in range(6)]
    q0[0][0] = 0.999
    result = rationalize_primal_candidate(
        polynomial, (q0, q1, q2), denominator_bound=1000
    )
    assert result["verified"]
    assert result["max_pivot_correction"] == F(1, 1000)
    assert result["exact_verification"]["residual"] == (F(0),) * 25
    assert result["gram_matrices"][0][0][0] == F(1)


def test_primal_rationalization_uses_exact_diagonal_lift_when_needed():
    layout = _variable_layout()
    pivot_columns = set(_independent_columns(matching_matrix()))
    descriptor_index = next(
        index
        for index, (tag, row, col) in enumerate(layout)
        if tag == "q0"
        and row == col
        and index not in pivot_columns
        and Q0_BASIS[row] != (0, 0)
    )
    _, row, _ = layout[descriptor_index]
    i, j = Q0_BASIS[row]
    polynomial = {(0, 0): F(1), (2 * i, 2 * j): F(1)}
    q0 = [[0.0 for _ in range(9)] for _ in range(9)]
    q1 = [[0.0 for _ in range(6)] for _ in range(6)]
    q2 = [[0.0 for _ in range(6)] for _ in range(6)]
    q0[0][0] = 1.0
    q0[row][row] = 1.0 - 1e-12

    result = rationalize_primal_candidate(
        polynomial, (q0, q1, q2), denominator_bound=10**12
    )
    assert result["verified"], result
    assert result["diagonal_regularization"] > F(0)
    assert result["exact_verification"]["residual"] == (F(0),) * 25


def test_primal_rationalization_rejects_exactly_indefinite_repair():
    polynomial = determinant_polynomial(identity_control_net())
    q0 = [[0.0 for _ in range(9)] for _ in range(9)]
    q1 = [[0.0 for _ in range(6)] for _ in range(6)]
    q2 = [[0.0 for _ in range(6)] for _ in range(6)]
    q0[0][0] = 0.999
    q0[1][1] = -0.25
    result = rationalize_primal_candidate(
        polynomial, (q0, q1, q2), denominator_bound=1000
    )
    assert not result["verified"]
    assert result["reason"] == "exact_psd_or_identity_failed"


def test_dual_rationalization_normalizes_then_verifies_exactly():
    polynomial = determinant_polynomial(folded_control_net())
    functional = tuple(
        float(value)
        for value in evaluation_functional(F(3, 4), F(1, 2), F(2))
    )
    result = rationalize_dual_candidate(
        polynomial, functional, denominator_bound=4096
    )
    assert result["verified"]
    assert result["exact_verification"]["pairing"] == F(-1)
    assert result["functional"] == evaluation_functional(
        F(3, 4), F(1, 2), F(1)
    )


def test_dual_rationalization_abstains_on_nonnegative_pairing():
    polynomial = determinant_polynomial(folded_control_net())
    functional = [0.0] * 25
    functional[0] = -1.0
    result = rationalize_dual_candidate(polynomial, functional)
    assert not result["verified"]
    assert result["reason"] == "dual_pairing_not_negative_after_rationalization"
