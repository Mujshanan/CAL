"""Fast regression tests for the anchor-tangent verifier primitives."""
import mpmath as mp

from anchor_tangent_certificates import (
    NEGATIVE_WITNESSES,
    certify_interval_pd,
)


def test_exact_interval_to_bareiss_positive_definiteness():
    mp.iv.dps = 40
    matrix = [
        [mp.iv.mpf(2), mp.iv.mpf(0)],
        [mp.iv.mpf(0), mp.iv.mpf(3)],
    ]
    proof = certify_interval_pd(matrix)
    assert proof["positive_definite"]
    assert proof["minimum_bareiss_pivot"] > 0


def test_rational_negative_witnesses_are_complete():
    assert set(NEGATIVE_WITNESSES) == {
        "camber+thick", "camber+camber2", "camber+thick2"
    }
    assert all(len(row["x"]) == 24 for row in NEGATIVE_WITNESSES.values())
