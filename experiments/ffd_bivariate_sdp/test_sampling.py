from fractions import Fraction as F

from experiments.ffd_bivariate_sdp.sampling import (
    EPS_FOLD,
    generate_near_fold_sample,
    generate_near_identity_samples,
)


def test_near_identity_samples_are_independent_rational_nets_with_provenance():
    samples = generate_near_identity_samples(samples_per_sigma=3)
    assert len(samples) == 9
    for sample in samples:
        assert sample["grid_det_min"] > 0
        provenance = sample["provenance"]
        assert provenance["rng_type"] == "random.Random (Mersenne Twister)"
        assert provenance["distribution"].startswith("independent discrete-uniform")
        assert provenance["seed"] > 0
        assert provenance["denominator_bound"] > 0
        assert provenance["perturbation_denominator_bound"] == 20


def test_near_fold_escalation_has_pinned_exact_acceptance():
    sample = generate_near_fold_sample()
    assert sample["provenance"]["sigma"] == "1/5"
    assert sample["provenance"]["seed"] == 20_281_603
    assert sample["grid_det_min"] == F(6, 625)
    assert 0 < sample["grid_det_min"] <= EPS_FOLD
    assert sample["provenance"]["grid_det_filter"].endswith("search filter only")
