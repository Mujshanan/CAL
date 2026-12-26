from fractions import Fraction as F

from experiments.ffd_p2q1_exact.exact import (
    P_BASIS, S1_BASIS, S2_BASIS, SAMPLE_P, SAMPLE_Q,\n    COUNTEREXAMPLE_P, COUNTEREXAMPLE_Q, COUNTEREXAMPLE_F,
    bernstein_31, determinant, moment_matrices, verify_dual,
    sample_primal_certificate, verify_primal,
)


def test_exact_21_sample_is_in_determinant_image_and_bernstein_nonnegative():
    f = determinant(SAMPLE_P, SAMPLE_Q)
    assert f == {
        (2, 1): F(-6), (2, 0): F(6), (1, 0): F(3),
        (0, 1): F(-6), (0, 0): F(6),
    }
    assert bernstein_31(f) == tuple(map(F, (6, 0, 7, 1, 10, 2, 15, 3)))
    assert min(bernstein_31(f)) == 0


def test_21_intrinsic_module_and_dual_dimensions():
    assert len(P_BASIS) == 6
    assert len(S1_BASIS) == 4
    assert len(S2_BASIS) == 3
    L = (F(1),) + (F(0),) * 14
    matrices = moment_matrices(L)
    assert tuple(len(m) for m in matrices) == (6, 4, 3)
    assert tuple(len(m[0]) for m in matrices) == (6, 4, 3)
    # Evaluation at (0,0) is positive on the box module, not a separator
    # for this nonnegative sample.
    assert verify_dual(determinant(SAMPLE_P, SAMPLE_Q), L)["pairing"] == 6
    assert not verify_dual(determinant(SAMPLE_P, SAMPLE_Q), L)["verified"]


def test_boundary_bernstein_sample_has_exact_primal_qm_certificate():
    f = determinant(SAMPLE_P, SAMPLE_Q)
    q0, q1, q2 = sample_primal_certificate()
    result = verify_primal(f, q0, q1, q2)
    assert result["verified"], result
    assert result["gram_psd"] == (True, True, True)
    assert result["residual"] == (F(0),) * 15


def test_seeded_bounded_search_is_reproducible_and_exact():
    from experiments.ffd_p2q1_exact.search import run_search

    result = run_search(seed=20261226, trials=10_000)
    assert result["distinct_bernstein_nonnegative_determinants"] == 1948
    assert result["distinct_boundary_determinants"] == 806
    sample = result["first_boundary_sample"]
    assert sample is not None
    assert min(sample["bernstein"]) == 0
    assert all(c >= 0 for c in sample["bernstein"])
    assert sample["determinant"] == determinant(sample["P"], sample["Q"])


def test_new_boundary_nonmembership_counterexample_exact_data():
    p = {
        (0, 0): F(1), (0, 1): F(2),
        (1, 0): F(-1), (1, 1): F(2),
        (2, 0): F(2), (2, 1): F(2),
    }
    q = {
        (0, 0): F(2), (0, 1): F(2),
        (1, 0): F(-1), (1, 1): F(2),
        (2, 0): F(-2), (2, 1): F(-1),
    }
    f = determinant(p, q)
    assert f == {
        (1, 0): F(16), (2, 0): F(19), (1, 1): F(12),
        (2, 1): F(6), (3, 0): F(4),
    }
    assert bernstein_31(f) == (
        F(0), F(0), F(16, 3), F(28, 3),
        F(17), F(27), F(39), F(57),
    )
    assert all(c >= 0 for c in bernstein_31(f))



def test_simpler_exact_21_counterexample_and_bernstein_coefficients():
    f = determinant(COUNTEREXAMPLE_P, COUNTEREXAMPLE_Q)
    assert f == COUNTEREXAMPLE_F
    assert f == {(1, 1): F(4), (2, 1): F(-4)}
    assert bernstein_31(f) == (
        F(0), F(0), F(0), F(4, 3),
        F(0), F(4, 3), F(0), F(0),
    )
    assert all(c >= 0 for c in bernstein_31(f))


def test_previous_exact_nonmembership_witness_is_retained():
    p = {
        (0, 0): F(1), (0, 1): F(2),
        (1, 0): F(-1), (1, 1): F(2),
        (2, 0): F(2), (2, 1): F(2),
    }
    q = {
        (0, 0): F(2), (0, 1): F(2),
        (1, 0): F(-1), (1, 1): F(2),
        (2, 0): F(-2), (2, 1): F(-1),
    }
    f = determinant(p, q)
    assert f == {
        (1, 0): F(16), (2, 0): F(19), (1, 1): F(12),
        (2, 1): F(6), (3, 0): F(4),
    }
    assert all(c >= 0 for c in bernstein_31(f))
