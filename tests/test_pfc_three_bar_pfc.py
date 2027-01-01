"""Provenance-first certification regression tests for a three-bar truss.

This is a small linear-elastic, quasi-static event benchmark. It tests
certificate scope and event bookkeeping, not dynamic fracture physics,
plastic return mapping, code compliance, or validated FEM error bounds.
"""
from __future__ import annotations

import math

import pytest

NODES = {"A": (0.0, 0.0), "B": (1.0, 0.0), "C": (0.5, 0.5)}
DOF = {"A": 0, "B": 2, "C": 4}
BARS = (("A", "C"), ("B", "C"), ("A", "B"))
DIAGONALS = (("A", "C"), ("B", "C"))
EA = 100.0
P0 = 0.5
FY = 1.0
EPS = 1.0e-10
K_SPRING = 100.0


def _solve_linear(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Solve a small dense system using Gaussian elimination with pivoting."""
    n = len(rhs)
    work = [row[:] + [rhs[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda row: abs(work[row][col]))
        if abs(work[pivot][col]) < 1.0e-12:
            raise ValueError("singular reduced stiffness matrix")
        work[col], work[pivot] = work[pivot], work[col]
        scale = work[col][col]
        work[col] = [value / scale for value in work[col]]
        for row in range(n):
            if row == col:
                continue
            factor = work[row][col]
            work[row] = [
                work[row][j] - factor * work[col][j]
                for j in range(n + 1)
            ]
    return [work[i][n] for i in range(n)]


def _geometry(bar: tuple[str, str]) -> tuple[float, tuple[float, float]]:
    a, b = bar
    dx = NODES[b][0] - NODES[a][0]
    dy = NODES[b][1] - NODES[a][1]
    length = math.hypot(dx, dy)
    return length, (dx / length, dy / length)


def assemble(
    active_bars: tuple[tuple[str, str], ...],
    spring_bx: float = 0.0,
) -> list[list[float]]:
    stiffness = [[0.0 for _ in range(6)] for _ in range(6)]
    for bar in active_bars:
        a, b = bar
        length, direction = _geometry(bar)
        vector = [direction[0], direction[1], -direction[0], -direction[1]]
        indices = [DOF[a], DOF[a] + 1, DOF[b], DOF[b] + 1]
        element_scale = EA / length
        for i, row_index in enumerate(indices):
            for j, col_index in enumerate(indices):
                stiffness[row_index][col_index] += (
                    element_scale * vector[i] * vector[j]
                )
    stiffness[2][2] += spring_bx
    return stiffness


def solve_truss(
    active_bars: tuple[tuple[str, str], ...],
    load: float,
    support_mode: str,
    spring_bx: float = 0.0,
) -> tuple[list[float], list[list[float]], list[float], list[int]]:
    stiffness = assemble(active_bars, spring_bx)
    force = [0.0] * 6
    force[5] = -load

    if support_mode == "pinned":
        fixed = {0, 1, 2, 3}
    elif support_mode == "spring":
        # A is pinned; B_y is restrained; B_x is supported by a finite spring.
        fixed = {0, 1, 3}
    else:
        raise ValueError(f"unsupported support mode: {support_mode}")

    free = [index for index in range(6) if index not in fixed]
    reduced = [[stiffness[i][j] for j in free] for i in free]
    reduced_force = [force[i] for i in free]
    displacement = [0.0] * 6
    solved = _solve_linear(reduced, reduced_force)
    for index, value in zip(free, solved, strict=True):
        displacement[index] = value
    return displacement, stiffness, force, free


def bar_forces(
    active_bars: tuple[tuple[str, str], ...],
    displacement: list[float],
) -> dict[tuple[str, str], float]:
    result = {}
    for bar in active_bars:
        a, b = bar
        length, direction = _geometry(bar)
        ia, ib = DOF[a], DOF[b]
        relative_x = displacement[ib] - displacement[ia]
        relative_y = displacement[ib + 1] - displacement[ia + 1]
        extension = direction[0] * relative_x + direction[1] * relative_y
        result[bar] = (EA / length) * extension
    return result


def free_residual(
    stiffness: list[list[float]],
    displacement: list[float],
    force: list[float],
    free: list[int],
) -> float:
    residual = []
    for i in free:
        internal = sum(stiffness[i][j] * displacement[j] for j in range(6))
        residual.append(internal - force[i])
    return math.sqrt(sum(value * value for value in residual))


def test_pfc_001_parameter_change_does_not_invent_fracture() -> None:
    """With A and B pinned, AB has zero extension and cannot fracture."""
    u0, k0, f0, free0 = solve_truss(BARS, P0, "pinned")
    forces0 = bar_forces(BARS, u0)
    residual0 = free_residual(k0, u0, f0, free0)

    fracture_strength_old = 0.4
    fracture_strength_new = 0.2

    assert residual0 < EPS
    assert abs(forces0[("A", "B")]) < EPS
    assert abs(forces0[("A", "B")]) < fracture_strength_old
    assert abs(forces0[("A", "B")]) < fracture_strength_new

    # The material threshold changes; the elastic equilibrium state does not.
    u1, k1, f1, free1 = solve_truss(BARS, P0, "pinned")
    assert u1 == pytest.approx(u0, abs=EPS)
    assert free_residual(k1, u1, f1, free1) < EPS

    event_occurred = abs(forces0[("A", "B")]) >= fracture_strength_new
    assert event_occurred is False


def test_pfc_002_material_change_triggers_verified_quasistatic_event() -> None:
    """A spring-supported B makes AB active and permits a real threshold event."""
    u0, k0, f0, free0 = solve_truss(BARS, P0, "spring", K_SPRING)
    n0 = bar_forces(BARS, u0)
    assert free_residual(k0, u0, f0, free0) < EPS
    assert all(abs(n0[bar]) < FY for bar in DIAGONALS)

    n_ab_reference = abs(n0[("A", "B")])
    assert n_ab_reference > EPS

    fracture_strength_old = 1.5 * n_ab_reference
    fracture_strength_new = 0.5 * n_ab_reference

    assert n_ab_reference < fracture_strength_old
    assert n_ab_reference >= fracture_strength_new

    # The reference equilibrium remains an equilibrium, but it is no longer
    # admissible as an intact state under the new fracture threshold.
    state_equilibrium_persists = free_residual(k0, u0, f0, free0) < EPS
    intact_state_admissible = n_ab_reference < fracture_strength_new
    assert state_equilibrium_persists
    assert not intact_state_admissible

    # Linear elastic scaling gives the first threshold load.
    event_load = P0 * fracture_strength_new / n_ab_reference
    assert 0.0 < event_load < P0

    u_event, k_event, f_event, free_event = solve_truss(
        BARS, event_load, "spring", K_SPRING
    )
    n_event = bar_forces(BARS, u_event)
    assert free_residual(k_event, u_event, f_event, free_event) < EPS
    assert abs(n_event[("A", "B")]) == pytest.approx(
        fracture_strength_new, rel=1.0e-9, abs=EPS
    )

    # Fracture is recorded only after the threshold has been verified.
    event_record = {
        "type": "fracture",
        "member": "AB",
        "load": event_load,
        "threshold": fracture_strength_new,
        "verified": abs(n_event[("A", "B")]) >= fracture_strength_new * (1 - 1e-9),
    }
    assert event_record["verified"]

    # Remove AB and re-equilibrate at the final load (quasi-static continuation).
    u1, k1, f1, free1 = solve_truss(DIAGONALS, P0, "spring", K_SPRING)
    n1 = bar_forces(DIAGONALS, u1)
    residual1 = free_residual(k1, u1, f1, free1)

    assert residual1 < EPS
    assert all(abs(n1[bar]) < FY for bar in DIAGONALS)

    # Explicit history links reference state, material change, event, and successor.
    history = {
        "reference_state": u0,
        "fracture_strength_old": fracture_strength_old,
        "fracture_strength_new": fracture_strength_new,
        "event": event_record,
        "successor_topology": DIAGONALS,
        "successor_state": u1,
        "successor_residual": residual1,
    }
    assert history["event"]["verified"]
    assert history["successor_residual"] < EPS


def test_postfracture_stiffness_is_not_singular() -> None:
    """The spring-supported successor has a solvable reduced stiffness matrix."""
    _, stiffness, _, free = solve_truss(
        DIAGONALS, P0, "spring", K_SPRING
    )
    reduced = [[stiffness[i][j] for j in free] for i in free]
    # A zero-load solve is enough to detect singularity.
    assert _solve_linear(reduced, [0.0] * len(free)) == pytest.approx(
        [0.0] * len(free), abs=EPS
    )
