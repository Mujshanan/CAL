from fractions import Fraction as F

import pytest

from bernstein_bounds import (
    bernstein_lower_bound,
    bernstein_upper_bound,
    coefficient_l1_error_bound,
    power_to_bernstein,
    subdivided_bernstein_bound,
    subdivided_bernstein_upper_bound,
)


def test_constant_and_affine_box_mapping_are_exact():
    p = {(0, 0): F(2), (1, 0): F(3), (0, 1): F(-1)}
    box = ((F(1), F(2)), (F(-2), F(1)))
    coeffs = power_to_bernstein(p, box)
    assert min(coeffs.values()) == F(4)
    assert max(coeffs.values()) == F(10)
    assert bernstein_lower_bound(p, box) == F(4)


def test_positive_polynomial_with_negative_root_box_bernstein_coefficient():
    p = {(2,): F(1), (1,): F(-1, 2), (0,): F(1, 16)}
    initial = power_to_bernstein(p, ((F(0), F(1)),))
    assert min(initial.values()) < 0
    result = subdivided_bernstein_bound(
        p, ((F(0), F(1)),), target=F(0), max_depth=4
    )
    assert result.certified
    assert result.lower_bound == 0
    assert len(result.leaves) > 1


def test_multivariate_sum_of_squares_is_certified():
    p = {(0, 0): F(3), (2, 0): F(1), (0, 2): F(1)}
    result = subdivided_bernstein_bound(
        p, ((F(-1), F(1)), (F(-1), F(1))), target=F(1), max_depth=0
    )
    assert result.certified
    assert result.lower_bound == 1


def test_uniform_coefficient_error_is_subtracted():
    p = {(0,): F(2), (1,): F(1)}
    box = ((F(0), F(1)),)
    assert bernstein_lower_bound(p, box, F(1, 10)) == F(19, 10)
    with pytest.raises(ValueError):
        bernstein_lower_bound(p, box, F(-1, 10))


def test_depth_exhaustion_is_not_reported_as_certificate():
    p = {(2,): F(1), (1,): F(-1, 2), (0,): F(1, 16)}
    result = subdivided_bernstein_bound(
        p, ((F(0), F(1)),), target=F(0), max_depth=0
    )
    assert not result.certified
    assert result.lower_bound < 0



def test_coefficient_radii_give_valid_uniform_error_bound():
    radii = {(0,): F(1, 100), (2,): F(1, 200)}
    box = ((F(-2), F(1)),)
    error = coefficient_l1_error_bound(radii, box)
    assert error == F(3, 100)
    p = {(0,): F(3), (1,): F(1), (2,): F(2)}
    assert bernstein_lower_bound(p, box, error) == F(-153, 100)



def test_bernstein_upper_bound_and_coefficient_error():
    p = {(0,): F(2), (1,): F(3), (2,): F(1)}
    box = ((F(-1), F(2)),)
    # p is 2 + 3x + x^2; Bernstein upper bound on [-1,2] is 12.
    assert bernstein_upper_bound(p, box) == F(12)
    assert bernstein_upper_bound(p, box, F(1, 100)) == F(1201, 100)



def test_subdivision_tightens_global_upper_bound():
    # x(1-x) has maximum 1/4; its unsplit degree-2 Bernstein upper
    # coefficient on [0,1] is 1/2.
    p = {(1,): F(1), (2,): F(-1)}
    assert bernstein_upper_bound(p, ((F(0), F(1)),)) == F(1, 2)
    result = subdivided_bernstein_upper_bound(
        p, ((F(0), F(1)),), target=F(1, 4), max_depth=1
    )
    assert result.certified
    assert result.upper_bound == F(1, 4)
    assert len(result.leaves) == 2


def test_slab_subdivision_prunes_infeasible_boxes_exactly():
    from bernstein_bounds import subdivided_bernstein_slab_bound

    # Feasible set is 1/2 <= x <= 1 inside [-1,1]. The left child
    # after one bisection is disjoint and is pruned exactly.
    p = {(1,): F(1)}
    result = subdivided_bernstein_slab_bound(
        p, ((F(-1), F(1)),), (F(1),), F(1, 2), F(1),
        target=F(0), max_depth=1
    )
    assert result.certified
    assert result.lower_bound == F(0)
    assert result.pruned_boxes == 1
    assert len(result.leaves) == 1


def test_slab_bound_is_conservative_for_clipped_feasible_domain():
    from bernstein_bounds import subdivided_bernstein_slab_bound

    # p=x^2 is nonnegative on the feasible slice. A coarse full-box
    # Bernstein bound may be negative, but can never exceed the true min.
    p = {(2,): F(1)}
    result = subdivided_bernstein_slab_bound(
        p, ((F(-1), F(1)),), (F(1),), F(1, 2), F(1),
        target=F(0), max_depth=4
    )
    assert result.lower_bound <= F(1, 4)
    assert result.lower_bound >= F(0)



def test_slab_subdivision_checkpoint_resumes_exact_frontier(tmp_path, monkeypatch):
    import bernstein_bounds as module

    poly = {(2,): F(1), (1,): F(-1, 2), (0,): F(1, 16)}
    args = (poly, ((F(0), F(1)),), (F(1),), F(0), F(1))
    checkpoint = tmp_path / "bernstein-frontier.json"
    original = module.bernstein_lower_bound
    calls = {"count": 0}

    def interrupt_after_first_processed_box(*a, **kw):
        calls["count"] += 1
        if calls["count"] == 2:
            raise RuntimeError("simulated interruption")
        return original(*a, **kw)

    monkeypatch.setattr(module, "bernstein_lower_bound",
                        interrupt_after_first_processed_box)
    with pytest.raises(RuntimeError, match="simulated interruption"):
        module.subdivided_bernstein_slab_bound(
            *args, target=F(1, 16), max_depth=4,
            checkpoint_path=checkpoint,
        )
    assert checkpoint.exists()

    monkeypatch.setattr(module, "bernstein_lower_bound", original)
    resumed = module.subdivided_bernstein_slab_bound(
        *args, target=F(1, 16), max_depth=4,
        checkpoint_path=checkpoint,
    )
    uninterrupted = module.subdivided_bernstein_slab_bound(
        *args, target=F(1, 16), max_depth=4,
    )
    assert resumed == uninterrupted


def test_slab_subdivision_checkpoint_rejects_changed_problem(tmp_path):
    from bernstein_bounds import subdivided_bernstein_slab_bound

    checkpoint = tmp_path / "bernstein-frontier.json"
    subdivided_bernstein_slab_bound(
        {(1,): F(1)}, ((F(-1), F(1)),), (F(1),),
        F(0), F(1), target=F(0), max_depth=1,
        checkpoint_path=checkpoint,
    )
    with pytest.raises(ValueError, match="does not match"):
        subdivided_bernstein_slab_bound(
            {(1,): F(2)}, ((F(-1), F(1)),), (F(1),),
            F(0), F(1), target=F(0), max_depth=1,
            checkpoint_path=checkpoint,
        )


def test_upper_subdivision_rejects_noninteger_depth_and_caps_work():
    p = {(2,): F(1), (1,): F(-1, 2), (0,): F(1, 16)}
    with pytest.raises(ValueError, match="max_depth"):
        subdivided_bernstein_upper_bound(
            p, ((F(0), F(1)),), target=F(0), max_depth=F(5, 2)
        )
    with pytest.raises(TimeoutError, match="max_nodes"):
        subdivided_bernstein_upper_bound(
            p, ((F(0), F(1)),), target=F(0), max_depth=8, max_nodes=1
        )


def test_lower_subdivision_rejects_noninteger_depth_and_caps_work():
    p = {(2,): F(1), (1,): F(-1, 2), (0,): F(1, 16)}
    with pytest.raises(ValueError, match="max_depth"):
        subdivided_bernstein_bound(
            p, ((F(0), F(1)),), target=F(0), max_depth=F(3, 2)
        )
    with pytest.raises(TimeoutError, match="max_nodes"):
        subdivided_bernstein_bound(
            p, ((F(0), F(1)),), target=F(0), max_depth=8, max_nodes=1
        )


def test_slab_subdivision_rejects_corrupt_checkpoint_depth(tmp_path):
    import json
    from bernstein_bounds import subdivided_bernstein_slab_bound

    checkpoint = tmp_path / "bad-frontier.json"
    args = ({(2,): F(1), (1,): F(-1, 2), (0,): F(1, 16)},
            ((F(0), F(1)),), (F(1),), F(0), F(1))
    with pytest.raises(TimeoutError, match="max_nodes"):
        subdivided_bernstein_slab_bound(
            *args, target=F(1, 16), max_depth=2,
            checkpoint_path=checkpoint, max_nodes=1,
        )
    saved = json.loads(checkpoint.read_text())
    assert saved["frontier"]
    saved["frontier"][0]["depth"] = 3
    checkpoint.write_text(json.dumps(saved))
    with pytest.raises(ValueError, match="invalid frontier depth"):
        subdivided_bernstein_slab_bound(
            *args, target=F(1, 16), max_depth=2,
            checkpoint_path=checkpoint,
        )
