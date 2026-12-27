"""Regression test for exact Family B anchor-tangent certificates."""
from fractions import Fraction

from anchor_tangent_certificates import verify_all


def test_exact_anchor_tangent_certificate_bundle():
    result = verify_all()

    assert set(result["geometry_determinant_lower_bounds"]) == {
        "camber+thick", "camber+camber2", "camber+thick2"
    }
    assert all(
        float(value) > 0
        for value in result["geometry_determinant_lower_bounds"].values()
    )

    witnesses = result["full_box_global_anchor_negative_witnesses"]
    assert set(witnesses) == {
        "camber+thick", "camber+camber2", "camber+thick2"
    }
    for witness in witnesses.values():
        assert Fraction(witness["xT_T_x_interval"][1]) < 0
        assert Fraction(witness["xT_K0_x_interval"][0]) > 0

    assert len(result["small_box_two_sided_bounds"]) == 9
    for row in result["small_box_two_sided_bounds"]:
        assert Fraction(row["alpha"]) > 0
        assert Fraction(row["beta"]) > 0
        assert int(row["minimum_lower_bareiss_pivot"]) > 0
        assert int(row["minimum_upper_bareiss_pivot"]) > 0

    assert set(result["full_box_adaptive_local_tangent_atlas"]) == {
        "camber+thick", "camber+camber2", "camber+thick2"
    }
    for row in result["full_box_adaptive_local_tangent_atlas"].values():
        assert row["child_failed_cells"] == 0
        assert row["final_certified_cells"] > 0
        assert int(row["minimum_positive_bareiss_pivot"]) > 0

