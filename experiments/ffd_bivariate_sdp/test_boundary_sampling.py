from fractions import Fraction as F

from experiments.ffd_bivariate_sdp.exact_verifier import (
    bernstein_sign_check,
    determinant_polynomial,
)
from experiments.ffd_bivariate_sdp.boundary_sampling import (
    DEFAULT_BERNSTEIN_EPSILON,
    generate_boundary_bernstein_samples,
)


def test_boundary_sampler_returns_exact_nonnegative_near_zero_bernstein_nets():
    samples = generate_boundary_bernstein_samples(sample_count=8)
    assert len(samples) == 8
    signatures = set()
    for sample in samples:
        polynomial = determinant_polynomial(sample["net"])
        assert polynomial == sample["determinant"]
        check = bernstein_sign_check(polynomial)
        assert check["all_nonnegative"]
        assert F(0) < check["min_coefficient"] <= DEFAULT_BERNSTEIN_EPSILON
        assert check["min_coefficient"] == sample["bernstein_min"]
        assert len(check["coefficients"]) == 16
        assert all(isinstance(value, F) for value in check["coefficients"])
        provenance = sample["provenance"]
        assert provenance["regime"] == "boundary_bernstein_nonnegative"
        assert provenance["seed"] > 0
        assert provenance["bernstein_min_exact"] == str(check["min_coefficient"])
        signature = tuple(
            coordinate for row in sample["net"] for point in row for coordinate in point
        )
        assert signature not in signatures
        signatures.add(signature)


def test_boundary_family_is_a_valid_exact_control_net_with_positive_grid_values():
    sample = generate_boundary_bernstein_samples(sample_count=1)[0]
    assert all(value > 0 for value in sample["grid_det_values"])
    assert sample["grid_det_min"] == sample["bernstein_min"]
