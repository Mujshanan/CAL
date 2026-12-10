from __future__ import annotations

from examples.everyday_two_member_truss import (
    Node,
    TrussMember,
    TwoMemberTrussCase,
    evaluate_candidate,
    exact_truss_check,
    validate_case,
)


def make_case(load_y=-10.0, capacity=20.0, displacement_limit=10.0):
    apex = Node(2.0, 3.0)
    left = TrussMember(
        start=Node(0.0, 0.0), end=apex,
        e_kn_per_m2=200_000_000.0, area_m2=0.001,
        axial_capacity_kn=capacity,
    )
    right = TrussMember(
        start=Node(4.0, 0.0), end=apex,
        e_kn_per_m2=200_000_000.0, area_m2=0.001,
        axial_capacity_kn=capacity,
    )
    return TwoMemberTrussCase(
        left_member=left,
        right_member=right,
        apex_load_x_kn=0.0,
        apex_load_y_kn=load_y,
        displacement_limit_mm=displacement_limit,
    )


def test_symmetric_truss_equilibrium_and_member_forces():
    case = make_case()
    result = exact_truss_check(case)
    assert abs(result["members"][0]["axial_force_kn"] -
               result["members"][1]["axial_force_kn"]) < 1e-10
    assert result["members"][0]["axial_force_kn"] < 0.0  # compression
    assert result["equilibrium_residual_kn"]["apex"] < 1e-10
    assert result["equilibrium_residual_kn"]["global"] < 1e-10
    assert abs(sum(r["y_kn"] for r in result["support_reactions"]) - 10.0) < 1e-10


def test_candidate_passes_when_force_and_displacement_are_within_limits():
    assert evaluate_candidate(make_case())["verdict"] == "PASS"


def test_member_capacity_failure_is_not_hidden_by_small_displacement():
    result = evaluate_candidate(make_case(capacity=1.0, displacement_limit=100.0))
    assert result["verdict"] == "FAIL_BOUNDS"
    assert result["results"]["max_axial_utilization"] > 1.0
    assert result["results"]["displacement_utilization"] < 1.0


def test_serviceability_failure_is_checked_alongside_member_force():
    result = evaluate_candidate(make_case(capacity=100.0, displacement_limit=0.001))
    assert result["verdict"] == "FAIL_BOUNDS"
    assert result["results"]["displacement_utilization"] > 1.0


def test_invalid_inputs_abstain():
    case = make_case()
    invalid = TwoMemberTrussCase(
        left_member=case.left_member,
        right_member=case.right_member,
        apex_load_x_kn=float("nan"),
        apex_load_y_kn=-10.0,
        displacement_limit_mm=10.0,
    )
    assert evaluate_candidate(invalid)["verdict"] == "ABSTAIN"


def test_collinear_members_are_rejected_as_unstable():
    member_1 = TrussMember(
        start=Node(0.0, 0.0), end=Node(1.0, 0.0),
        e_kn_per_m2=200_000_000.0, area_m2=0.001,
        axial_capacity_kn=20.0,
    )
    member_2 = TrussMember(
        start=Node(2.0, 0.0), end=Node(1.0, 0.0),
        e_kn_per_m2=200_000_000.0, area_m2=0.001,
        axial_capacity_kn=20.0,
    )
    case = TwoMemberTrussCase(member_1, member_2, 0.0, -1.0, 10.0)
    valid, reason = validate_case(case)
    assert not valid
    assert reason == "unstable_or_nearly_collinear_member_geometry"


def test_zero_length_member_abstains():
    member = TrussMember(
        start=Node(0.0, 0.0), end=Node(0.0, 0.0),
        e_kn_per_m2=200_000_000.0, area_m2=0.001,
        axial_capacity_kn=20.0,
    )
    other = TrussMember(
        start=Node(2.0, 0.0), end=Node(1.0, 2.0),
        e_kn_per_m2=200_000_000.0, area_m2=0.001,
        axial_capacity_kn=20.0,
    )
    case = TwoMemberTrussCase(member, other, 0.0, -1.0, 10.0)
    assert evaluate_candidate(case)["verdict"] == "ABSTAIN"
