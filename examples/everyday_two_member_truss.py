"""Deterministic two-member 2D truss verification example.

Two pin-ended bars meet at a loaded apex; both remote anchors are fixed in
translation. This is a small linear-elastic benchmark, not a general truss
solver or a design-code verification package.
"""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Node:
    x_m: float
    y_m: float


@dataclass(frozen=True)
class TrussMember:
    start: Node
    end: Node
    e_kn_per_m2: float
    area_m2: float
    axial_capacity_kn: float


@dataclass(frozen=True)
class TwoMemberTrussCase:
    left_member: TrussMember
    right_member: TrussMember
    apex_load_x_kn: float
    apex_load_y_kn: float
    displacement_limit_mm: float


def _finite(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _member_geometry(member: TrussMember) -> tuple[float, float, float]:
    dx = member.end.x_m - member.start.x_m
    dy = member.end.y_m - member.start.y_m
    length = math.hypot(dx, dy)
    if length <= 0.0:
        raise ValueError("zero_length_member")
    return length, dx / length, dy / length


def validate_case(case: TwoMemberTrussCase) -> tuple[bool, str | None]:
    members = (case.left_member, case.right_member)
    scalars = [case.apex_load_x_kn, case.apex_load_y_kn, case.displacement_limit_mm]
    for member in members:
        scalars.extend((
            member.start.x_m, member.start.y_m,
            member.end.x_m, member.end.y_m,
            member.e_kn_per_m2, member.area_m2,
            member.axial_capacity_kn,
        ))
    if not all(_finite(value) for value in scalars):
        return False, "missing_or_non_finite_input"
    if case.displacement_limit_mm <= 0.0:
        return False, "non_positive_displacement_limit"
    for member in members:
        if member.e_kn_per_m2 <= 0.0 or member.area_m2 <= 0.0:
            return False, "non_positive_material_or_section_property"
        if member.axial_capacity_kn <= 0.0:
            return False, "non_positive_axial_capacity"
        try:
            _member_geometry(member)
        except ValueError:
            return False, "zero_length_member"

    # The two member directions must constrain two independent apex motions.
    _, n1x, n1y = _member_geometry(case.left_member)
    _, n2x, n2y = _member_geometry(case.right_member)
    if abs(n1x * n2y - n1y * n2x) <= 1e-10:
        return False, "unstable_or_nearly_collinear_member_geometry"
    return True, None


def exact_truss_check(case: TwoMemberTrussCase) -> dict[str, object]:
    """Solve apex translations and recover member forces/reactions by stiffness."""
    members = (case.left_member, case.right_member)
    kxx = kxy = kyy = 0.0
    geometry: list[tuple[float, float, float, float]] = []

    for member in members:
        length, nx, ny = _member_geometry(member)
        axial_rigidity_over_length = member.e_kn_per_m2 * member.area_m2 / length
        kxx += axial_rigidity_over_length * nx * nx
        kxy += axial_rigidity_over_length * nx * ny
        kyy += axial_rigidity_over_length * ny * ny
        geometry.append((length, nx, ny, axial_rigidity_over_length))

    determinant = kxx * kyy - kxy * kxy
    if determinant <= 0.0 or not math.isfinite(determinant):
        raise ValueError("singular_or_ill_conditioned_global_stiffness")

    fx, fy = case.apex_load_x_kn, case.apex_load_y_kn
    ux = (kyy * fx - kxy * fy) / determinant
    uy = (kxx * fy - kxy * fx) / determinant

    member_results: list[dict[str, float]] = []
    reactions: list[dict[str, float]] = []
    apex_internal_x = apex_internal_y = 0.0
    for member, (length, nx, ny, axial_rigidity_over_length) in zip(members, geometry):
        extension = nx * ux + ny * uy
        axial_force = axial_rigidity_over_length * extension  # positive = tension
        apex_force_x = -axial_force * nx
        apex_force_y = -axial_force * ny
        apex_internal_x += apex_force_x
        apex_internal_y += apex_force_y

        # Support reaction balances the member force at its fixed anchor.
        reactions.append({
            "x_kn": -axial_force * nx,
            "y_kn": -axial_force * ny,
        })
        member_results.append({
            "length_m": length,
            "axial_force_kn": axial_force,
            "axial_utilization": abs(axial_force) / member.axial_capacity_kn,
        })

    apex_residual = math.hypot(
        apex_internal_x + fx,
        apex_internal_y + fy,
    )
    reaction_x = sum(item["x_kn"] for item in reactions)
    reaction_y = sum(item["y_kn"] for item in reactions)
    global_residual = math.hypot(reaction_x + fx, reaction_y + fy)

    displacement_mm = math.hypot(ux, uy) * 1000.0
    displacement_utilization = displacement_mm / case.displacement_limit_mm
    max_axial_utilization = max(
        item["axial_utilization"] for item in member_results
    )
    return {
        "apex_displacement_mm": {"x": ux * 1000.0, "y": uy * 1000.0},
        "displacement_utilization": displacement_utilization,
        "members": member_results,
        "support_reactions": reactions,
        "equilibrium_residual_kn": {
            "apex": apex_residual,
            "global": global_residual,
        },
        "max_axial_utilization": max_axial_utilization,
        "max_utilization": max(max_axial_utilization, displacement_utilization),
    }


def evaluate_candidate(case: TwoMemberTrussCase) -> dict[str, object]:
    """Validate inputs, solve deterministically, and check force + displacement."""
    valid, reason = validate_case(case)
    if not valid:
        return {"verdict": "ABSTAIN", "reason": reason}

    try:
        result = exact_truss_check(case)
    except (ArithmeticError, ValueError, OverflowError):
        return {"verdict": "ABSTAIN", "reason": "solver_failure_or_singular_system"}

    residuals = result["equilibrium_residual_kn"]
    if max(residuals.values()) > 1e-8:
        return {
            "verdict": "ABSTAIN",
            "reason": "equilibrium_residual_exceeds_tolerance",
            "results": result,
        }

    return {
        "verdict": "PASS" if result["max_utilization"] <= 1.0 else "FAIL_BOUNDS",
        "source": "deterministic_linear_elastic_two_member_truss",
        "results": result,
    }
