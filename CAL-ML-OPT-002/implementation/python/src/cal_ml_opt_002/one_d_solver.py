"""Exact-rational P1 finite-element producer for the 1D Poisson benchmark."""

from __future__ import annotations

from fractions import Fraction
from typing import Sequence

from .rational import format_q
from .one_d_contract import PROBLEM_ID


def _solve_exact(matrix: list[list[Fraction]], rhs: list[Fraction]) -> list[Fraction]:
    n = len(rhs)
    if n == 0:
        return []
    a = [row[:] + [rhs[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = next((row for row in range(col, n) if a[row][col] != 0), None)
        if pivot is None:
            raise ValueError("singular finite-element stiffness matrix")
        a[col], a[pivot] = a[pivot], a[col]
        scale = a[col][col]
        a[col] = [entry / scale for entry in a[col]]
        for row in range(n):
            if row == col:
                continue
            factor = a[row][col]
            if factor:
                a[row] = [a[row][j] - factor * a[col][j] for j in range(n + 1)]
    return [a[i][n] for i in range(n)]


def _estimator_squared(
    nodes: Sequence[Fraction],
    coefficients: Sequence[Fraction],
    values: Sequence[Fraction],
    flux_offset: Fraction,
) -> Fraction:
    total = Fraction(0)
    for i, a in enumerate(coefficients):
        x0, x1 = nodes[i], nodes[i + 1]
        h = x1 - x0
        slope = (values[i + 1] - values[i]) / h
        d = flux_offset - a * slope
        integral = (
            d * d * h
            - d * (x1 * x1 - x0 * x0)
            + (x1 * x1 * x1 - x0 * x0 * x0) / 3
        ) / a
        total += integral
    return total


def build_certificate(
    mesh_nodes: Sequence[Fraction],
    element_coefficients: Sequence[Fraction],
    acceptance_tolerance_squared: Fraction = Fraction(1, 100),
) -> dict:
    """Solve -(a u')'=1 with homogeneous Dirichlet data and emit exact evidence."""
    raw_values = (*mesh_nodes, *element_coefficients, acceptance_tolerance_squared)
    if any(isinstance(x, bool) or isinstance(x, float) or not isinstance(x, (int, Fraction)) for x in raw_values):
        raise ValueError("1D benchmark inputs must be integers or Fractions; floats are prohibited")
    nodes = tuple(Fraction(x) for x in mesh_nodes)
    coeffs = tuple(Fraction(a) for a in element_coefficients)
    if len(nodes) < 2 or nodes[0] != 0 or nodes[-1] != 1:
        raise ValueError("mesh must cover the closed interval [0, 1]")
    if any(nodes[i + 1] <= nodes[i] for i in range(len(nodes) - 1)):
        raise ValueError("mesh nodes must be strictly increasing")
    if len(coeffs) != len(nodes) - 1:
        raise ValueError("one coefficient is required per mesh element")
    if any(a <= 0 for a in coeffs):
        raise ValueError("diffusion coefficients must be strictly positive")
    tolerance = Fraction(acceptance_tolerance_squared)
    if tolerance < 0:
        raise ValueError("acceptance tolerance squared must be nonnegative")

    n = len(nodes)
    stiffness = [[Fraction(0) for _ in range(n)] for _ in range(n)]
    load = [Fraction(0) for _ in range(n)]
    for i, a in enumerate(coeffs):
        h = nodes[i + 1] - nodes[i]
        k = a / h
        stiffness[i][i] += k
        stiffness[i][i + 1] -= k
        stiffness[i + 1][i] -= k
        stiffness[i + 1][i + 1] += k
        load[i] += h / 2
        load[i + 1] += h / 2

    interior = list(range(1, n - 1))
    reduced_matrix = [[stiffness[i][j] for j in interior] for i in interior]
    reduced_rhs = [load[i] for i in interior]
    interior_values = _solve_exact(reduced_matrix, reduced_rhs)
    values = (Fraction(0), *interior_values, Fraction(0))

    # q(x)=C-x; choose C so integral(q/a)=0 and both Dirichlet data hold.
    denominator = Fraction(0)
    numerator = Fraction(0)
    for i, a in enumerate(coeffs):
        x0, x1 = nodes[i], nodes[i + 1]
        denominator += (x1 - x0) / a
        numerator += (x1 * x1 - x0 * x0) / (2 * a)
    flux_offset = numerator / denominator

    eta_squared = _estimator_squared(nodes, coeffs, values, flux_offset)
    if eta_squared < 0:
        raise ArithmeticError("exact estimator calculation produced a negative value")

    return {
        "schema_version": "0.1.0",
        "problem_id": PROBLEM_ID,
        "domain": ["0", "1"],
        "rhs_constant": "1",
        "mesh_nodes": [format_q(x) for x in nodes],
        "element_coefficients": [format_q(a) for a in coeffs],
        "uh_nodal_values": [format_q(u) for u in values],
        "equilibrated_flux": {
            "representation": "affine",
            "offset": format_q(flux_offset),
            "slope": "-1",
        },
        "estimator": {
            "kind": "prager-synge-1d",
            "squared_energy_error_upper_bound": format_q(eta_squared),
            "acceptance_tolerance_squared": format_q(tolerance),
            "units": "problem-consistent energy-squared units",
        },
    }
