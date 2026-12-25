"""Q8 volume-preserving tapered-beam model and cubic trial-field fitting.

This module is the engineering-model front end for the next certificate
pipeline. Finite-element solves and least-squares fitting are floating-point
operations and are explicitly diagnostics; rationalized trial coefficients
are fixed data, not a proof of coefficient enclosure or a compliance bound.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction as F
from itertools import product
import time

import numpy as np
from scipy.linalg import solve
from scipy.stats import qmc


D = np.array([
    [100.0 / 91.0, 30.0 / 91.0, 0.0],
    [30.0 / 91.0, 100.0 / 91.0, 0.0],
    [0.0, 0.0, 35.0 / 91.0],
])
GAUSS_3 = (-np.sqrt(3.0 / 5.0), 0.0, np.sqrt(3.0 / 5.0))
GAUSS_W3 = (5.0 / 9.0, 8.0 / 9.0, 5.0 / 9.0)


def q8_shape(xi: float, eta: float) -> np.ndarray:
    """Eight-node serendipity shape functions, corners then edge mids."""
    x, y = float(xi), float(eta)
    return np.array([
        -0.25*(1-x)*(1-y)*(1+x+y),
        -0.25*(1+x)*(1-y)*(1-x+y),
        -0.25*(1+x)*(1+y)*(1-x-y),
        -0.25*(1-x)*(1+y)*(1+x-y),
        0.5*(1-x*x)*(1-y),
        0.5*(1+x)*(1-y*y),
        0.5*(1-x*x)*(1+y),
        0.5*(1-x)*(1-y*y),
    ])


def q8_shape_derivatives(xi: float, eta: float) -> np.ndarray:
    """Rows are d/dxi and d/deta; columns follow q8_shape ordering."""
    x, y = float(xi), float(eta)
    dx = np.array([
        0.25*(1-y)*(2*x+y),
        0.25*(1-y)*(2*x-y),
        0.25*(1+y)*(2*x+y),
        0.25*(1+y)*(2*x-y),
        -x*(1-y),
        0.5*(1-y*y),
        -x*(1+y),
        -0.5*(1-y*y),
    ])
    dy = np.array([
        0.25*(1-x)*(x+2*y),
        0.25*(1+x)*(2*y-x),
        0.25*(1+x)*(x+2*y),
        0.25*(1-x)*(2*y-x),
        -0.5*(1-x*x),
        -(1+x)*y,
        0.5*(1-x*x),
        -(1-x)*y,
    ])
    return np.vstack((dx, dy))


def _integral_h0_hat(index: int, m: int) -> F:
    """Exact integral of H0(t)*phi_index(t) over [0,1]."""
    spacing = F(1, m+1)
    center = F(index+1, m+1)
    lo, hi = center-spacing, center+spacing
    cuts = sorted({lo, center, hi})
    total = F(0)

    def integrand(t):
        h0 = F(7, 5) - F(3, 5)*t
        phi = max(F(0), 1-abs(t-center)/spacing)
        return h0*phi

    for left, right in zip(cuts[:-1], cuts[1:]):
        mid = (left+right)/2
        # Simpson is exact on each support half because H0*phi is quadratic.
        total += (right-left)*(integrand(left)+4*integrand(mid)+integrand(right))/6
    return total


def volume_coefficients(m: int) -> tuple[F, ...]:
    """Coefficients c_j in V(z)=V(0)+8*a*sum(c_j*z_j)."""
    if m < 2:
        raise ValueError("at least two FFD parameters are required")
    return tuple(_integral_h0_hat(j, m) for j in range(m))


def volume_nullspace_map(y, coefficients: tuple[F, ...]) -> tuple[F, ...]:
    """Exact nullspace parametrization of sum(c_j*z_j)=0.

    The final coordinate is dependent. The returned point must still be
    checked against the original box constraints -1 <= z_j <= 1.
    """
    m = len(coefficients)
    if len(y) != m-1 or coefficients[-1] == 0:
        raise ValueError("invalid nullspace coordinates or dependent coefficient")
    free = tuple(x if isinstance(x, F) else F(str(float(x))) for x in y)
    dependent = -sum((coefficients[j]*free[j] for j in range(m-1)), F(0))/coefficients[-1]
    return free + (dependent,)


def volume_box_feasible(z, tolerance: F = F(0)) -> bool:
    """Check the explicit original-coordinate box constraints."""
    tol = tolerance if isinstance(tolerance, F) else F(str(tolerance))
    return len(z) > 0 and all(-1-tol <= x <= 1+tol for x in z)


def total_degree_exponents(dimension: int, degree: int) -> tuple[tuple[int, ...], ...]:
    if dimension < 1 or degree < 0:
        raise ValueError("dimension must be positive and degree nonnegative")
    return tuple(
        alpha for alpha in product(range(degree+1), repeat=dimension)
        if sum(alpha) <= degree
    )


def evaluate_monomial_basis(y, exponents) -> np.ndarray:
    point = np.asarray(y, dtype=float)
    return np.array([
        np.prod(np.power(point, np.asarray(alpha, dtype=int)))
        for alpha in exponents
    ], dtype=float)


@dataclass(frozen=True)
class CubicTrialField:
    """Rationalized polynomial displacement field on volume-nullspace coords."""
    exponents: tuple[tuple[int, ...], ...]
    coefficients: tuple[tuple[F, ...], ...]  # monomial x free-DOF
    fit_relative_residual: float
    sample_count: int
    rationalization_decimals: int

    def evaluate(self, y) -> tuple[F, ...]:
        basis = evaluate_monomial_basis(y, self.exponents)
        n_dof = len(self.coefficients[0])
        return tuple(
            sum((self.coefficients[k][j] * F(str(float(basis[k])))
                 for k in range(len(self.exponents))), F(0))
            for j in range(n_dof)
        )


class Q8TaperedBeamFE:
    """Structured Q8 plane-stress cantilever with volume-preserving FFD controls.

    Hat breakpoints are required to align with element boundaries so the
    intended piecewise-quadratic height map is represented exactly by Q8
    geometry interpolation on each element.
    """

    def __init__(self, nx: int = 5, ny: int = 2, m: int = 4,
                 amplitude: float = 0.30):
        if nx < 1 or ny < 1 or m < 2 or nx % (m+1) != 0:
            raise ValueError("nx must be divisible by m+1; ny>=1 and m>=2")
        if not 0.0 < amplitude < 1.0:
            raise ValueError("amplitude must lie in (0,1)")
        self.nx, self.ny, self.m = nx, ny, m
        self.amplitude = float(amplitude)
        self.volume_coefficients = volume_coefficients(m)

        # Q8 grid: odd/odd points are element interiors and are not nodes.
        self.node_ids = {}
        self.node_grid = []
        for ix in range(2*nx+1):
            for iy in range(2*ny+1):
                if ix % 2 and iy % 2:
                    continue
                self.node_ids[(ix, iy)] = len(self.node_grid)
                self.node_grid.append((ix, iy))
        self.nnodes = len(self.node_grid)
        self.ndof = 2*self.nnodes

        elements = []
        for i in range(nx):
            for j in range(ny):
                ix, iy = 2*i, 2*j
                grid = (
                    (ix, iy), (ix+2, iy), (ix+2, iy+2), (ix, iy+2),
                    (ix+1, iy), (ix+2, iy+1), (ix+1, iy+2), (ix, iy+1),
                )
                elements.append(tuple(self.node_ids[p] for p in grid))
        self.elements = tuple(elements)

        fixed = {2*self.node_ids[(0, iy)]+c
                 for iy in range(2*ny+1) for c in (0, 1)}
        self.free = np.array([d for d in range(self.ndof) if d not in fixed], dtype=int)
        self.free_index = {int(d): i for i, d in enumerate(self.free)}
        self.load = np.zeros(len(self.free))
        load_node = self.node_ids[(2*nx, ny)]
        load_dof = 2*load_node+1
        self.load[self.free_index[load_dof]] = -1.0

    def phi(self, t: float) -> np.ndarray:
        centers = np.arange(1, self.m+1, dtype=float)/(self.m+1)
        spacing = 1.0/(self.m+1)
        return np.maximum(0.0, 1.0-np.abs(float(t)-centers)/spacing)

    def coordinates(self, z) -> np.ndarray:
        z = np.asarray(z, dtype=float)
        if z.shape != (self.m,) or not volume_box_feasible(z, F(1, 10**12)):
            raise ValueError("z must satisfy the explicit box constraints [-1,1]^m")
        coords = np.zeros((self.nnodes, 2), dtype=float)
        for node, (ix, iy) in enumerate(self.node_grid):
            t = ix/(2*self.nx)
            eta = iy/(2*self.ny)-0.5
            h0 = 1.4-0.6*t
            height = h0*(1.0+self.amplitude*(self.phi(t) @ z))
            coords[node] = (8.0*t, eta*height)
        return coords

    def stiffness(self, z) -> np.ndarray:
        coords = self.coordinates(z)
        K = np.zeros((self.ndof, self.ndof), dtype=float)
        for nodes in self.elements:
            Xe = coords[list(nodes)]
            Ke = np.zeros((16, 16), dtype=float)
            for xi, wx in zip(GAUSS_3, GAUSS_W3):
                for eta, wy in zip(GAUSS_3, GAUSS_W3):
                    dN = q8_shape_derivatives(xi, eta)
                    J = dN @ Xe
                    det = float(np.linalg.det(J))
                    if not np.isfinite(det) or det <= 0:
                        raise ArithmeticError("non-positive Q8 Jacobian")
                    grad = np.linalg.solve(J, dN)
                    B = np.zeros((3, 16), dtype=float)
                    B[0, 0::2] = grad[0]
                    B[1, 1::2] = grad[1]
                    B[2, 0::2] = grad[1]
                    B[2, 1::2] = grad[0]
                    Ke += B.T @ D @ B * det * wx * wy
            dofs = np.array([d for node in nodes for d in (2*node, 2*node+1)])
            K[np.ix_(dofs, dofs)] += Ke
        return K[np.ix_(self.free, self.free)]

    def solve(self, z) -> np.ndarray:
        K = self.stiffness(z)
        return solve(K, self.load, assume_a="pos", check_finite=True)

    def compliance(self, z) -> float:
        u = self.solve(z)
        value = float(self.load @ u)
        if not np.isfinite(value) or value <= 0:
            raise ArithmeticError("non-positive or non-finite Q8 compliance")
        return value

    def independent_coordinates(self, y) -> tuple[F, ...]:
        return volume_nullspace_map(y, self.volume_coefficients)

    def feasible(self, y) -> bool:
        z = self.independent_coordinates(y)
        return all(-1 <= value <= 1 for value in z)

    def feasible_affine_slab(self):
        """Exact slab for the dependent physical control to remain in [-1,1].

        The independent coordinates already lie in [-1,1]^(m-1). The
        remaining physical constraint is -c_m <= sum(c_j*y_j) <= c_m.
        This tuple can be passed directly to subdivided_bernstein_slab_bound.
        """
        coefficients = self.volume_coefficients
        return (coefficients[:-1], -coefficients[-1], coefficients[-1])

    def quadrature_degree_support_profile(self, reciprocal_order: int = 5):
        """Structural per-quadrature-point support and tensor-degree ceiling.

        The profile assumes a total-degree-3 global trial field and a
        degree-(order-1) reciprocal majorant applied to an affine Jacobian
        thickness factor. The numerator is quadratic in (geometry * strain),
        giving degree <= 8 in a geometry-active variable; the reciprocal
        polynomial adds at most order-1. Variables absent from local geometry
        still enter through the global cubic field, giving degree <= 6.

        Supports are exact from hat/element interval overlap. If the
        eliminated final physical control is active, its nullspace expression
        couples every independent variable. This is a structural ceiling,
        not a claim that every coefficient attains the bound.
        """
        if not isinstance(reciprocal_order, int) or reciprocal_order < 1:
            raise ValueError("reciprocal_order must be a positive integer")
        d = self.m - 1
        spacing = F(1, self.m + 1)
        profile = []
        for ex in range(self.nx):
            left, right = F(ex, self.nx), F(ex + 1, self.nx)
            physical_support = []
            for j in range(self.m):
                center = F(j + 1, self.m + 1)
                support_left, support_right = center - spacing, center + spacing
                if max(left, support_left) < min(right, support_right):
                    physical_support.append(j)
            independent_support = set(j for j in physical_support if j < d)
            if self.m - 1 in physical_support:
                independent_support.update(range(d))
            degree = tuple(
                2 * (3 + 1) + reciprocal_order - 1
                if j in independent_support else 2 * 3
                for j in range(d)
            )
            for ey in range(self.ny):
                for qx in range(3):
                    for qy in range(3):
                        profile.append({
                            "element_x": ex,
                            "element_y": ey,
                            "gauss_x": qx,
                            "gauss_y": qy,
                            "physical_control_support": tuple(physical_support),
                            "independent_geometry_support": tuple(sorted(independent_support)),
                            # A generic fitted cubic field is global in y;
                            # geometry locality alone does not localize energy.
                            "trial_field_support": tuple(range(d)),
                            "energy_parameter_support": tuple(range(d)),
                            "energy_tensor_degree_ceiling": degree,
                        })
        return tuple(profile)


def fit_cubic_trial_field(model: Q8TaperedBeamFE, power: int = 8,
                          seed: int = 20261226, decimals: int = 10,
                          max_power: int = 12) -> CubicTrialField:
    """Fit a cubic displacement field on the volume-equality surface.

    Sobol sampling is expanded deterministically until the feasible design
    matrix has full column rank. The fit is diagnostic only; certification
    uses the rationalized coefficients as fixed trial data.
    """
    if power < 1 or decimals < 0 or max_power < power:
        raise ValueError("require 1 <= power <= max_power and decimals >= 0")
    dimension = model.m-1
    exponents = total_degree_exponents(dimension, 3)
    points = None
    design = None
    for current_power in range(power, max_power+1):
        sampler = qmc.Sobol(d=dimension, scramble=True, seed=seed)
        raw = 2.0*sampler.random_base2(m=current_power)-1.0
        candidate = [np.zeros(dimension)]
        candidate.extend(y for y in raw if model.feasible(y))
        candidate_design = np.vstack([
            evaluate_monomial_basis(y, exponents) for y in candidate
        ])
        if (len(candidate) >= len(exponents)
                and np.linalg.matrix_rank(candidate_design) == len(exponents)):
            points, design = candidate, candidate_design
            break
    if points is None:
        raise ValueError(
            f"could not obtain a full-rank feasible cubic design with "
            f"{len(exponents)} terms by Sobol power {max_power}"
        )

    values = np.vstack([
        model.solve(model.independent_coordinates(y)) for y in points
    ])
    floating_coefficients, *_ = np.linalg.lstsq(design, values, rcond=None)
    residual = design @ floating_coefficients-values
    denominator = 10**decimals
    rational = tuple(
        tuple(F(int(round(float(value)*denominator)), denominator)
              for value in row)
        for row in floating_coefficients
    )
    relative_residual = float(np.linalg.norm(residual)/max(np.linalg.norm(values), 1e-300))
    return CubicTrialField(
        exponents=exponents,
        coefficients=rational,
        fit_relative_residual=relative_residual,
        sample_count=len(points),
        rationalization_decimals=decimals,
    )

def mesh_refinement_check(m: int = 4, amplitude: float = 0.30,
                          ny: int = 2) -> dict:
    """Compare baseline and one uniform refinement at the zero design."""
    nx = m+1
    coarse = Q8TaperedBeamFE(nx=nx, ny=ny, m=m, amplitude=amplitude)
    fine = Q8TaperedBeamFE(nx=2*nx, ny=2*ny, m=m, amplitude=amplitude)
    c0 = coarse.compliance(np.zeros(m))
    c1 = fine.compliance(np.zeros(m))
    return {
        "coarse_mesh": (nx, ny),
        "fine_mesh": (2*nx, 2*ny),
        "coarse_compliance": c0,
        "fine_compliance": c1,
        "relative_change": abs(c1-c0)/abs(c1),
        "passes_half_percent": abs(c1-c0)/abs(c1) <= 0.005,
    }


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parameters", type=int, default=4)
    parser.add_argument("--nx", type=int, default=None)
    parser.add_argument("--ny", type=int, default=2)
    parser.add_argument("--amplitude", type=float, default=0.30)
    parser.add_argument("--fit-power", type=int, default=7)
    parser.add_argument("--mesh-refinement-only", action="store_true",
                        help="run the Q8 compliance mesh gate without fitting a field")
    args = parser.parse_args()
    if args.mesh_refinement_only:
        result = mesh_refinement_check(args.parameters, args.amplitude, args.ny)
        print("Q8_MESH_REFINEMENT_DIAGNOSTIC_ONLY")
        print(f"coarse_mesh={result['coarse_mesh']}; fine_mesh={result['fine_mesh']}")
        print(f"coarse_compliance={result['coarse_compliance']:.12g}; "
              f"fine_compliance={result['fine_compliance']:.12g}")
        print(f"relative_change={result['relative_change']:.12g}; "
              f"threshold=0.005; pass={result['passes_half_percent']}")
        if not result["passes_half_percent"]:
            raise SystemExit("Q8 mesh-refinement gate failed")
        return
    nx = args.nx if args.nx is not None else args.parameters+1
    start = time.perf_counter()
    model = Q8TaperedBeamFE(nx, args.ny, args.parameters, args.amplitude)
    field = fit_cubic_trial_field(model, power=args.fit_power)
    elapsed = time.perf_counter()-start
    print("Q8_CUBIC_FIELD_FLOATING_POINT_DIAGNOSTIC_ONLY")
    print(f"parameters={args.parameters}; independent={args.parameters-1}; "
          f"amplitude={args.amplitude}; mesh={args.nx or args.parameters+1}x{args.ny}")
    print(f"cubic_terms={len(field.exponents)}; fit_samples={field.sample_count}; "
          f"relative_fit_residual={field.fit_relative_residual:.12g}")
    print(f"free_dofs={len(model.free)}; runtime_seconds={elapsed:.6f}")
    print("INTERVAL_COEFFICIENT_ENCLOSURE=NOT_IMPLEMENTED; "
          "COMPLIANCE_CERTIFICATE=NOT_ATTEMPTED")


if __name__ == "__main__":
    main()
