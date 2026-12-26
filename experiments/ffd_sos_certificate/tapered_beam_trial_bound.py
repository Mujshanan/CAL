"""Validated polynomial lower bound for tapered-beam FE compliance.

The construction uses a rationalized fixed trial displacement and exact
rational interval arithmetic around the algebraic 2x2 Gauss coordinates.
It certifies a lower bound on the minimum compliance; a certified feasible
upper bound is still required to report a relative gap.
"""
from __future__ import annotations

import argparse
from fractions import Fraction as F
from itertools import product
import numpy as np

from bernstein_bounds import (
    bernstein_upper_bound,
    coefficient_l1_error_bound,
    subdivided_bernstein_upper_bound,
)
from tapered_beam_fe import TaperedBeamFE


Interval = tuple[F, F]
Exponent = tuple[int, ...]
IPoly = dict[Exponent, Interval]


def q(x):
    if isinstance(x, F):
        return x
    if isinstance(x, (float, np.floating)):
        return F(str(float(x)))
    return F(x)


def iv(x) -> Interval:
    x = q(x)
    return x, x


def iadd(x: Interval, y: Interval) -> Interval:
    return x[0] + y[0], x[1] + y[1]


def ineg(x: Interval) -> Interval:
    return -x[1], -x[0]


def isub(x: Interval, y: Interval) -> Interval:
    return iadd(x, ineg(y))


def imul(x: Interval, y: Interval) -> Interval:
    values = (x[0]*y[0], x[0]*y[1], x[1]*y[0], x[1]*y[1])
    return min(values), max(values)


def idiv(x: Interval, y: Interval) -> Interval:
    if y[0] <= 0 <= y[1]:
        raise ZeroDivisionError("interval divisor contains zero")
    reciprocal = (1/y[1], 1/y[0]) if y[0] > 0 else (1/y[1], 1/y[0])
    return imul(x, reciprocal)


def iabsmax(x: Interval) -> F:
    return max(abs(x[0]), abs(x[1]))


def isigned(x: Interval, sign: int) -> Interval:
    """Multiply an interval by +/-1 while preserving endpoint order."""
    if sign == 1:
        return x
    if sign == -1:
        return -x[1], -x[0]
    raise ValueError("sign must be +1 or -1")


def ipoly_add(p: IPoly, r: IPoly) -> IPoly:
    out = dict(p)
    for alpha, value in r.items():
        out[alpha] = iadd(out.get(alpha, iv(0)), value)
    return {a: c for a, c in out.items() if c != (0, 0)}


def ipoly_scale(p: IPoly, scalar: Interval) -> IPoly:
    return {a: imul(c, scalar) for a, c in p.items()}


def ipoly_mul(p: IPoly, r: IPoly, dim: int) -> IPoly:
    out: IPoly = {}
    for a, x in p.items():
        for b, y in r.items():
            beta = tuple(a[i] + b[i] for i in range(dim))
            out[beta] = iadd(out.get(beta, iv(0)), imul(x, y))
    return {a: c for a, c in out.items() if c != (0, 0)}


def ipoly_constant(value: Interval, dim: int) -> IPoly:
    return {tuple(0 for _ in range(dim)): value}


def ipoly_power(p: IPoly, exponent: int, dim: int) -> IPoly:
    """Raise an interval polynomial to a nonnegative integer power."""
    if type(exponent) is not int or exponent < 0:
        raise ValueError("polynomial exponent must be a nonnegative integer")
    if type(dim) is not int or dim < 1:
        raise ValueError("polynomial dimension must be a positive integer")
    result = ipoly_constant(iv(1), dim)
    base = p
    n = exponent
    while n:
        if n & 1:
            result = ipoly_mul(result, base, dim)
        n >>= 1
        if n:
            base = ipoly_mul(base, base, dim)
    return result


def interval_gauss_root() -> Interval:
    # Exact rational enclosure of 1/sqrt(3), verified by squaring.
    lo = F(5773502691896257645, 10**19)
    hi = F(5773502691896257646, 10**19)
    assert 3*lo*lo < 1 < 3*hi*hi
    return lo, hi


def shape_derivatives_interval(xi: Interval, eta: Interval):
    if xi[0] > xi[1] or eta[0] > eta[1]:
        raise ValueError("shape-derivative input intervals must be ordered")
    one = iv(1)
    quarter = iv(F(1, 4))
    one_minus_eta = isub(one, eta)
    one_plus_eta = iadd(one, eta)
    one_minus_xi = isub(one, xi)
    one_plus_xi = iadd(one, xi)
    dxi = [
        ineg(imul(quarter, one_minus_eta)),
        imul(quarter, one_minus_eta),
        imul(quarter, one_plus_eta),
        ineg(imul(quarter, one_plus_eta)),
    ]
    deta = [
        ineg(imul(quarter, one_minus_xi)),
        ineg(imul(quarter, one_plus_xi)),
        imul(quarter, one_plus_xi),
        imul(quarter, one_minus_xi),
    ]
    return dxi, deta


def node_height_coefficients(nx: int, m: int, column: int, eta_node: F,
                             amplitude: F = F(1, 5)):
    t = F(column, nx)
    h0 = F(7, 5) - F(3, 5)*t
    spacing = F(1, m+1)
    coefficients = [eta_node*h0]
    for k in range(m):
        center = F(k+1, m+1)
        phi = max(F(0), 1-abs(t-center)/spacing)
        coefficients.append(eta_node*h0*amplitude*phi)
    return coefficients


def interval_polynomial_center_radius(poly: IPoly):
    centers = {}
    radii = {}
    for alpha, (lo, hi) in poly.items():
        center = (lo+hi)/2
        radius = (hi-lo)/2
        if center:
            centers[alpha] = center
        if radius:
            radii[alpha] = radius
    return centers, radii


def build_trial_energy_majorant(model: TaperedBeamFE, trial, order: int):
    if order < 1:
        raise ValueError("order must be positive")
    nx, ny, m = model.nx, model.ny, model.m
    dim = m
    zero = tuple(0 for _ in range(dim))
    global_trial = [F(0) for _ in range(model.ndof)]
    for dof, value in zip(model.free, trial):
        global_trial[int(dof)] = q(value)

    gauss_root = interval_gauss_root()
    gauss = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
    D = (
        (F(100, 91), F(30, 91), F(0)),
        (F(30, 91), F(100, 91), F(0)),
        (F(0), F(0), F(35, 91)),
    )
    total: IPoly = {}
    theta_max = F(0)
    nq = 0

    for i in range(nx):
        a = F(4, nx)
        for j in range(ny):
            nodes = (
                i*(ny+1)+j,
                (i+1)*(ny+1)+j,
                (i+1)*(ny+1)+j+1,
                i*(ny+1)+j+1,
            )
            node_columns = (i, i+1, i+1, i)
            node_etas = (
                F(j, ny)-F(1, 2),
                F(j, ny)-F(1, 2),
                F(j+1, ny)-F(1, 2),
                F(j+1, ny)-F(1, 2),
            )
            y_coeffs = [
                node_height_coefficients(nx, m, col, eta_node, q(model.amplitude))
                for col, eta_node in zip(node_columns, node_etas)
            ]
            local_trial = []
            for node in nodes:
                local_trial.extend((global_trial[2*node], global_trial[2*node+1]))

            for sx, sy in gauss:
                xi = isigned(gauss_root, sx)
                eta = isigned(gauss_root, sy)
                dxi, deta = shape_derivatives_interval(xi, eta)

                # h(z) = dy/deta and b(z) = dy/dxi, both affine in z.
                h_coeff = []
                b_coeff = []
                for k in range(m+1):
                    h_value = iv(0)
                    b_value = iv(0)
                    for n in range(4):
                        h_value = iadd(h_value, imul(deta[n], iv(y_coeffs[n][k])))
                        b_value = iadd(b_value, imul(dxi[n], iv(y_coeffs[n][k])))
                    h_coeff.append(h_value)
                    b_coeff.append(b_value)
                h0 = h_coeff[0]
                if h0[0] <= 0:
                    raise ArithmeticError("Gauss-point reference height is not positive")
                theta = sum((iabsmax(h_coeff[k+1])/h0[0] for k in range(m)), F(0))
                if theta >= 1:
                    raise ArithmeticError(f"reciprocal majorant fails: theta={theta}")
                theta_max = max(theta_max, theta)

                # Reference derivatives of the fixed trial displacement.
                ux_xi = iv(0); ux_eta = iv(0)
                uy_xi = iv(0); uy_eta = iv(0)
                for n in range(4):
                    ux = local_trial[2*n]
                    uy = local_trial[2*n+1]
                    ux_xi = iadd(ux_xi, imul(dxi[n], iv(ux)))
                    ux_eta = iadd(ux_eta, imul(deta[n], iv(ux)))
                    uy_xi = iadd(uy_xi, imul(dxi[n], iv(uy)))
                    uy_eta = iadd(uy_eta, imul(deta[n], iv(uy)))

                h_poly = {zero: h0}
                b_poly = {zero: b_coeff[0]}
                for k in range(m):
                    exponent = tuple(1 if t == k else 0 for t in range(m))
                    h_poly[exponent] = h_coeff[k+1]
                    b_poly[exponent] = b_coeff[k+1]

                w0 = ipoly_add(
                    ipoly_scale(h_poly, ux_xi),
                    ipoly_scale(b_poly, ineg(ux_eta)),
                )
                w1 = ipoly_constant(imul(iv(a), uy_eta), dim)
                w2 = ipoly_add(
                    ipoly_add(ipoly_constant(imul(iv(a), ux_eta), dim),
                              ipoly_scale(h_poly, uy_xi)),
                    ipoly_scale(b_poly, ineg(uy_eta)),
                )
                W = (w0, w1, w2)

                numerator: IPoly = {}
                for r in range(3):
                    for c in range(3):
                        if D[r][c]:
                            term = ipoly_scale(
                                ipoly_mul(W[r], W[c], dim), iv(D[r][c])
                            )
                            numerator = ipoly_add(numerator, term)

                # t(z) = (h(z)-h(0))/h(0).
                inv_h0 = idiv(iv(1), h0)
                t_poly: IPoly = {}
                for k in range(m):
                    exponent = tuple(1 if t == k else 0 for t in range(m))
                    t_poly[exponent] = imul(h_coeff[k+1], inv_h0)

                # P_s(t) = sum_{k=0}^{s-1}(-t)^k + theta^s/(1-theta).
                reciprocal: IPoly = ipoly_constant(
                    iv(1 + theta**order/(1-theta)), dim
                )
                for k in range(1, order):
                    power = ipoly_power(t_poly, k, dim)
                    if k % 2:
                        power = ipoly_scale(power, iv(-1))
                    reciprocal = ipoly_add(reciprocal, power)

                contribution = ipoly_mul(numerator, reciprocal, dim)
                contribution = ipoly_scale(
                    contribution, idiv(iv(1), imul(iv(a), h0))
                )
                total = ipoly_add(total, contribution)
                nq += 1

    return total, theta_max, nq


def rational_trial_from_reference(model: TaperedBeamFE, decimals: int = 10):
    # The floating solve only selects a trial vector. Rational rounding makes
    # the subsequent variational inequality exact for that fixed vector.
    u = np.linalg.solve(model.stiffness(np.zeros(model.m)), model.load)
    scale = 10**decimals
    return tuple(F(int(round(float(x)*scale)), scale) for x in u)


def certify_compliance_lower_bound(nx=2, ny=2, m=1, order=3, decimals=10,
                                   depth=0):
    model = TaperedBeamFE(nx=nx, ny=ny, m=m)
    trial = rational_trial_from_reference(model, decimals)
    polynomial, theta, nq = build_trial_energy_majorant(model, trial, order)
    center, radii = interval_polynomial_center_radius(polynomial)
    box = tuple((F(-1), F(1)) for _ in range(m))
    coefficient_error = coefficient_l1_error_bound(radii, box)
    bernstein_upper = bernstein_upper_bound(center, box, F(0))
    initial_upper = bernstein_upper + coefficient_error
    subdivision_upper = initial_upper
    subdivision_leaves = 1
    if depth:
        # The maximum leaf bound remains rigorous even if the target is not
        # reached before max_depth.
        epsilon = max(F(1, 10**30), abs(initial_upper)/10**12)
        upper_result = subdivided_bernstein_upper_bound(
            center, box, target=initial_upper-epsilon, max_depth=depth,
            coefficient_error=coefficient_error,
        )
        subdivision_upper = upper_result.upper_bound
        subdivision_leaves = len(upper_result.leaves)
    energy_upper = subdivision_upper
    load_work = sum((q(f)*v for f, v in zip(model.load, trial)), F(0))
    compliance_lower = 2*load_work-energy_upper
    feasible_upper = certified_compliance_upper_at_zero(model, trial)
    compliance_upper = feasible_upper["compliance_upper"]
    if compliance_lower > compliance_upper:
        raise ArithmeticError("global lower bound exceeds certified feasible upper bound")
    relative_gap = (
        (compliance_upper-compliance_lower)/compliance_lower
        if compliance_lower > 0 else None
    )
    return {
        "compliance_lower": compliance_lower,
        "compliance_upper": compliance_upper,
        "relative_gap_over_lower": relative_gap,
        "trial_load_work": load_work,
        "trial_energy_upper": energy_upper,
        "bernstein_upper_without_coefficient_error": bernstein_upper,
        "coefficient_error": coefficient_error,
        "coefficient_uncertainty_fraction_of_energy_upper": (
            coefficient_error/energy_upper if energy_upper > 0 else None
        ),
        "unsplit_energy_upper": initial_upper,
        "subdivision_energy_upper": subdivision_upper,
        "bernstein_subdivision_reduction": initial_upper-subdivision_upper,
        "bernstein_subdivision_leaves": subdivision_leaves,
        "theta_max": theta,
        "quadrature_points": nq,
        "polynomial_terms": len(center),
        "inverse_residual_norm_upper": feasible_upper["inverse_residual_norm_upper"],
        "inverse_norm_upper": feasible_upper["inverse_norm_upper"],
        "residual_norm_sq_upper": feasible_upper["residual_norm_sq_upper"],
        "order": order,
        "trial": trial,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nx", type=int, default=2)
    parser.add_argument("--ny", type=int, default=2)
    parser.add_argument("--parameters", type=int, default=1)
    parser.add_argument("--order", type=int, default=3)
    parser.add_argument(
        "--orders", type=int, nargs="+", default=None,
        help="optional order sweep; each order uses the same deterministic FE trial",
    )
    parser.add_argument("--decimals", type=int, default=10)
    parser.add_argument("--depth", type=int, default=0,
                        help="maximum Bernstein subdivision depth for the energy upper bound")
    args = parser.parse_args()
    orders = args.orders if args.orders is not None else [args.order]
    if any(order < 1 for order in orders):
        parser.error("all polynomial orders must be positive")
    print("TAPERED_BEAM_CERTIFICATE_DIAGNOSTICS")
    print(f"mesh={args.nx}x{args.ny}; parameters={args.parameters}; "
          f"orders={','.join(map(str, orders))}; bernstein_depth={args.depth}")
    keys = (
        "compliance_lower", "compliance_upper", "relative_gap_over_lower",
        "trial_load_work", "trial_energy_upper",
        "bernstein_upper_without_coefficient_error", "coefficient_error",
        "coefficient_uncertainty_fraction_of_energy_upper",
        "unsplit_energy_upper", "subdivision_energy_upper",
        "bernstein_subdivision_reduction", "bernstein_subdivision_leaves",
        "theta_max", "quadrature_points", "polynomial_terms",
        "inverse_residual_norm_upper", "inverse_norm_upper",
        "residual_norm_sq_upper", "order",
    )
    for order in orders:
        result = certify_compliance_lower_bound(
            args.nx, args.ny, args.parameters, order, args.decimals, args.depth
        )
        print(f"ORDER_RESULT order={order}")
        for key in keys:
            print(f"{key}={result[key]}")
        print("ORDER_RESULT_END")
    print("ALL_COMPLIANCE_BOUNDS_ARE_EXACT_RATIONAL_CERTIFICATES")



def stiffness_interval_at_zero(model: TaperedBeamFE):
    """Assemble an exact-rational interval enclosure of the free stiffness."""
    nx, ny, m = model.nx, model.ny, model.m
    nfree = len(model.free)
    free_index = {int(dof): i for i, dof in enumerate(model.free)}
    global_K = [[iv(0) for _ in range(nfree)] for _ in range(nfree)]
    root = interval_gauss_root()
    gauss = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
    D = (
        (F(100, 91), F(30, 91), F(0)),
        (F(30, 91), F(100, 91), F(0)),
        (F(0), F(0), F(35, 91)),
    )

    for i in range(nx):
        a = F(4, nx)
        for j in range(ny):
            nodes = (
                i*(ny+1)+j,
                (i+1)*(ny+1)+j,
                (i+1)*(ny+1)+j+1,
                i*(ny+1)+j+1,
            )
            columns = (i, i+1, i+1, i)
            etas = (
                F(j, ny)-F(1, 2),
                F(j, ny)-F(1, 2),
                F(j+1, ny)-F(1, 2),
                F(j+1, ny)-F(1, 2),
            )
            y0 = [
                node_height_coefficients(nx, m, col, eta_node, q(model.amplitude))[0]
                for col, eta_node in zip(columns, etas)
            ]
            element_K = [[iv(0) for _ in range(8)] for _ in range(8)]

            for sx, sy in gauss:
                xi = isigned(root, sx)
                eta = isigned(root, sy)
                dxi, deta = shape_derivatives_interval(xi, eta)
                h0 = iv(0)
                b0 = iv(0)
                for n in range(4):
                    h0 = iadd(h0, imul(deta[n], iv(y0[n])))
                    b0 = iadd(b0, imul(dxi[n], iv(y0[n])))
                if h0[0] <= 0:
                    raise ArithmeticError("non-positive interval height in stiffness")
                inv_det = idiv(iv(1), imul(iv(a), h0))

                W = []
                for dof in range(8):
                    node = dof // 2
                    component = dof % 2
                    ux_xi = dxi[node] if component == 0 else iv(0)
                    ux_eta = deta[node] if component == 0 else iv(0)
                    uy_xi = dxi[node] if component == 1 else iv(0)
                    uy_eta = deta[node] if component == 1 else iv(0)
                    w0 = isub(imul(h0, ux_xi), imul(b0, ux_eta))
                    w1 = imul(iv(a), uy_eta)
                    w2 = isub(
                        iadd(imul(iv(a), ux_eta), imul(h0, uy_xi)),
                        imul(b0, uy_eta),
                    )
                    W.append((w0, w1, w2))

                for k in range(8):
                    for ell in range(8):
                        value = iv(0)
                        for r in range(3):
                            for c in range(3):
                                if D[r][c]:
                                    value = iadd(
                                        value,
                                        imul(
                                            iv(D[r][c]),
                                            imul(W[k][r], W[ell][c]),
                                        ),
                                    )
                        element_K[k][ell] = iadd(
                            element_K[k][ell], imul(value, inv_det)
                        )

            dofs = model.elements[i*ny+j][1]
            for k, global_k in enumerate(dofs):
                if int(global_k) not in free_index:
                    continue
                row = free_index[int(global_k)]
                for ell, global_ell in enumerate(dofs):
                    if int(global_ell) not in free_index:
                        continue
                    col = free_index[int(global_ell)]
                    global_K[row][col] = iadd(
                        global_K[row][col], element_K[k][ell]
                    )
    return global_K


def sqrt_upper_rational(value: F, scale: int = 10**12) -> F:
    """Return a rational d with d >= sqrt(value), using integer arithmetic."""
    if value < 0:
        raise ValueError("square-root argument must be nonnegative")
    scaled_ceiling = (
        value.numerator*scale*scale + value.denominator - 1
    ) // value.denominator
    root = __import__("math").isqrt(scaled_ceiling)
    if root*root < scaled_ceiling:
        root += 1
    return F(root, scale)


def certified_compliance_upper_at_zero(model: TaperedBeamFE, trial,
                                       inverse_decimals: int = 12):
    """Certify C(0) from interval stiffness and a rational approximate inverse."""
    K = stiffness_interval_at_zero(model)
    n = len(K)
    centers = [[(K[i][j][0]+K[i][j][1])/2 for j in range(n)]
               for i in range(n)]
    center_float = np.array([[float(x) for x in row] for row in centers])
    inverse_float = np.linalg.inv(center_float)
    scale = 10**inverse_decimals
    B = [[F(int(round(float(inverse_float[i, j])*scale)), scale)
          for j in range(n)] for i in range(n)]

    # Prove ||I-BK||_2 <= ||I-BK||_F <= delta < 1.
    delta_sq = F(0)
    for i in range(n):
        for j in range(n):
            product_ij = iv(0)
            for k in range(n):
                product_ij = iadd(
                    product_ij, imul(iv(B[i][k]), K[k][j])
                )
            residual_matrix_ij = isub(iv(1 if i == j else 0), product_ij)
            delta_sq += iabsmax(residual_matrix_ij)**2
    delta = sqrt_upper_rational(delta_sq)
    if delta >= 1:
        raise ArithmeticError(
            f"approximate inverse failed validation: residual norm bound {delta}"
        )

    bnorm_sq = sum((x*x for row in B for x in row), F(0))
    bnorm = sqrt_upper_rational(bnorm_sq)
    inverse_norm_upper = bnorm/(1-delta)

    # Residual r=f-Ku and its Euclidean norm enclosure.
    residual = []
    for i in range(n):
        value = iv(q(model.load[i]))
        for j in range(n):
            value = isub(value, imul(K[i][j], iv(q(trial[j]))))
        residual.append(value)
    residual_norm_sq_upper = sum((iabsmax(x)**2 for x in residual), F(0))

    # Lower bound u^T K u and exact work f^T u.
    energy = iv(0)
    for i in range(n):
        for j in range(n):
            energy = iadd(
                energy,
                imul(iv(q(trial[i])*q(trial[j])), K[i][j]),
            )
    work = sum((q(model.load[i])*q(trial[i]) for i in range(n)), F(0))
    compliance_upper = (
        2*work - energy[0] + inverse_norm_upper*residual_norm_sq_upper
    )
    return {
        "compliance_upper": compliance_upper,
        "energy_lower": energy[0],
        "load_work": work,
        "residual_norm_sq_upper": residual_norm_sq_upper,
        "inverse_norm_upper": inverse_norm_upper,
        "inverse_residual_norm_upper": delta,
    }


if __name__ == "__main__":
    main()
