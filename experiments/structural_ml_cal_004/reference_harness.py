"""CAL-STRUCTURAL-ML-004 deterministic reference harness (stdlib only).

This is a bounded software-assurance benchmark for a planar, three-member,
linear-elastic truss. It is not a building-design solver.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

SOLVER_ID = "cal-structural-ml-004/direct-stiffness-v0.1"
DOF_COUNT = 6
FREE_DOFS = (2, 4, 5)  # right support ux; apex ux, uy
ELEMENTS = ((0, 2), (1, 2), (0, 1))


class ReferenceSolveError(ValueError):
    pass


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha256(value: Any) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def _solve_3x3(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting; rejects singular systems."""
    a = [list(map(float, row)) + [float(rhs[i])] for i, row in enumerate(matrix)]
    scale = max((abs(v) for row in matrix for v in row), default=0.0)
    if not math.isfinite(scale) or scale == 0.0:
        raise ReferenceSolveError("zero or non-finite stiffness matrix")
    for col in range(3):
        pivot = max(range(col, 3), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) <= 1e-12 * scale:
            raise ReferenceSolveError("singular or ill-conditioned stiffness matrix")
        a[col], a[pivot] = a[pivot], a[col]
        p = a[col][col]
        for j in range(col, 4):
            a[col][j] /= p
        for row in range(3):
            if row == col:
                continue
            factor = a[row][col]
            for j in range(col, 4):
                a[row][j] -= factor * a[col][j]
    result = [a[i][3] for i in range(3)]
    if not all(math.isfinite(x) for x in result):
        raise ReferenceSolveError("non-finite displacement solution")
    return result


def solve_truss(case: dict[str, Any]) -> dict[str, Any]:
    """Solve the fixed topology: two base nodes and one apex node.

    Inputs use SI: L,H [m], A [m²], E [Pa], Fx,Fy [N].
    Node 0 is pinned; node 1 is a vertical roller; node 2 is the apex.
    """
    required = ("L", "H", "A", "E", "Fx", "Fy")
    if any(k not in case for k in required):
        raise ReferenceSolveError("missing required input")
    vals = {k: float(case[k]) for k in required}
    if not all(math.isfinite(v) for v in vals.values()):
        raise ReferenceSolveError("non-finite input")
    L, H, A, E = (vals[k] for k in ("L", "H", "A", "E"))
    if min(L, H, A, E) <= 0.0:
        raise ReferenceSolveError("L, H, A and E must be positive")

    nodes = ((0.0, 0.0), (L, 0.0), (0.5 * L, H))
    stiffness = [[0.0] * DOF_COUNT for _ in range(DOF_COUNT)]
    geom = []
    for ni, nj in ELEMENTS:
        xi, yi = nodes[ni]
        xj, yj = nodes[nj]
        dx, dy = xj - xi, yj - yi
        length = math.hypot(dx, dy)
        c, s = dx / length, dy / length
        scale_k = A * E / length
        k = tuple(tuple(scale_k * value for value in row) for row in (
            (c*c, c*s, -c*c, -c*s),
            (c*s, s*s, -c*s, -s*s),
            (-c*c, -c*s, c*c, c*s),
            (-c*s, -s*s, c*s, s*s),
        ))
        dofs = (2*ni, 2*ni+1, 2*nj, 2*nj+1)
        for r in range(4):
            for col in range(4):
                stiffness[dofs[r]][dofs[col]] += k[r][col]
        geom.append((length, c, s, dofs))

    load = [0.0] * DOF_COUNT
    load[4], load[5] = vals["Fx"], vals["Fy"]
    reduced = [[stiffness[i][j] for j in FREE_DOFS] for i in FREE_DOFS]
    rhs = [load[i] for i in FREE_DOFS]
    u_free = _solve_3x3(reduced, rhs)
    u = [0.0] * DOF_COUNT
    for dof, value in zip(FREE_DOFS, u_free):
        u[dof] = value

    axial = []
    for length, c, s, dofs in geom:
        extension = (u[dofs[2]] - u[dofs[0]]) * c + (u[dofs[3]] - u[dofs[1]]) * s
        axial.append((A * E / length) * extension)

    # Independent global equilibrium residual check.
    residual = [sum(stiffness[i][j] * u[j] for j in range(DOF_COUNT)) - load[i]
                for i in range(DOF_COUNT)]
    free_residual = max(abs(residual[i]) for i in FREE_DOFS)
    force_scale = max(1.0, abs(vals["Fx"]), abs(vals["Fy"]))
    if free_residual > 1e-8 * force_scale:
        raise ReferenceSolveError("free-DOF equilibrium residual exceeds tolerance")

    return {
        "solver_id": SOLVER_ID,
        "apex_displacement_x": u[4],
        "apex_displacement_y": u[5],
        "member_axial_forces": axial,
        "free_dof_residual_inf": free_residual,
        "units": {"displacement": "m", "force": "N"},
    }


def analytical_symmetric_vertical_anchor(case: dict[str, Any]) -> dict[str, float]:
    """Closed-form symmetry anchor for Fx=0; validates the assembled solver."""
    if abs(float(case["Fx"])) > 1e-14:
        raise ValueError("anchor requires zero horizontal load")
    L, H, A, E, Fy = (float(case[k]) for k in ("L", "H", "A", "E", "Fy"))
    length = math.hypot(0.5 * L, H)
    # Closed-form reduced system for the asymmetric pin/roller restraints:
    # free DOFs are right-base ux and apex ux,uy.
    c, s = (0.5 * L / length), (H / length)
    q, q_base = (A * E / length), (A * E / L)
    d = q_base + 0.5 * q * c * c
    coupling = q * c * s
    uy = Fy / (2.0 * q * s * s - coupling * coupling / d)
    right_base_ux = -coupling * uy / d
    ux = 0.5 * right_base_ux
    diagonal_force = Fy * length / (2.0 * H)
    base_force = Fy * L / (4.0 * H)
    return {
        "apex_displacement_x": ux,
        "apex_displacement_y": uy,
        "left_diagonal_force": diagonal_force,
        "right_diagonal_force": diagonal_force,
        "bottom_chord_force": base_force,
    }


def make_case(case_id: str, *, L: float, H: float, A: float, E: float,
              Fx: float, Fy: float) -> dict[str, Any]:
    return {"case_id": case_id, "L": L, "H": H, "A": A, "E": E, "Fx": Fx, "Fy": Fy}


def generate_cases() -> list[dict[str, Any]]:
    """Deterministic illustrative corpus; labels are response-limit labels, not code checks."""
    cases = []
    for i, (L, H, A, E, Fy) in enumerate([
        (6.0, 3.0, 0.004, 200e9, -100e3),
        (8.0, 4.0, 0.006, 200e9, -150e3),
        (10.0, 5.0, 0.005, 190e9, -120e3),
        (6.0, 4.0, 0.003, 210e9, -80e3),
        (9.0, 3.5, 0.007, 200e9, -180e3),
        (7.0, 4.5, 0.0045, 195e9, -110e3),
    ]):
        cases.append(make_case(f"anchor-{i:03d}", L=L, H=H, A=A, E=E, Fx=0.0, Fy=Fy))
    return cases


def build_reference_corpus() -> dict[str, Any]:
    rows = []
    for case in generate_cases():
        result = solve_truss(case)
        anchor = analytical_symmetric_vertical_anchor(case)
        for key in ("apex_displacement_x", "apex_displacement_y"):
            if not math.isclose(result[key], anchor[key], rel_tol=1e-9, abs_tol=1e-12):
                raise AssertionError(f"analytical anchor mismatch: {case['case_id']} {key}")
        rows.append({
            "case": case,
            "input_sha256": sha256(case),
            "reference": result,
            "reference_sha256": sha256(result),
            "ground_truth_label": "VALID",
            "fault_injection": None,
            "domain_status": "IN_DOMAIN",
            "reference_solver_id": SOLVER_ID,
        })
    return {
        "benchmark_id": "CAL-STRUCTURAL-ML-004",
        "version": "0.1.0",
        "status": "REFERENCE_CORPUS_GENERATED_NOT_ML_EVALUATION",
        "solver_id": SOLVER_ID,
        "cases": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="reference_corpus.json")
    args = parser.parse_args()
    corpus = build_reference_corpus()
    Path(args.output).write_bytes(canonical_json(corpus) + b"\n")
    print(json.dumps({
        "status": corpus["status"],
        "case_count": len(corpus["cases"]),
        "corpus_sha256": sha256(corpus),
        "output": args.output,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
