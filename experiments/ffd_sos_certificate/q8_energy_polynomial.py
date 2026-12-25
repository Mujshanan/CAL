"""Exact Q8 quadrature polynomial numerators on the m=4 volume slab.

For each Gauss point this builds J(y), det(J(y)), the cofactor-gradient
matrix W(y)=det(J)B(y), and N(y)=W(y)^T D W(y) in Q(sqrt(15))[y].
It deliberately stops before reciprocal approximation or compliance claims.
"""
from __future__ import annotations

from fractions import Fraction as F
from itertools import product

from q8_exact_quadrature import (
    D_EXACT, GAUSS_POINTS, GAUSS_WEIGHTS, Q15, ZERO, exact_coordinates,
    enclose_q15, shape_derivatives,
)
from q8_volume_cubic import volume_coefficients


def _add(a, b):
    out = dict(a)
    for e, c in b.items():
        out[e] = out.get(e, ZERO) + c
        if out[e] == ZERO:
            del out[e]
    return out


def _scale(a, c):
    c = Q15.coerce(c)
    return {e: v*c for e, v in a.items() if v*c != ZERO}


def _mul(a, b):
    out = {}
    for ea, ca in a.items():
        for eb, cb in b.items():
            e = tuple(x+y for x, y in zip(ea, eb))
            out[e] = out.get(e, ZERO) + ca*cb
    return {e: c for e, c in out.items() if c != ZERO}


def _sub(a, b):
    return _add(a, _scale(b, -1))


def _dot_jacobian(nx, ny, m, amplitude, element_x, element_y, xi, eta):
    """Exact 2x2 J polynomial, affine in independent y variables."""
    dshape = shape_derivatives(xi, eta)
    coeff = volume_coefficients(m)
    dim = m-1
    zero_y = (F(0),)*dim
    z0 = (F(0),)*m
    coords0 = exact_coordinates(nx, ny, m, amplitude, z0)

    # Nodal indexing matches exact_coordinates' structured Q8 ordering.
    ids = {}
    node = 0
    for ix in range(2*nx+1):
        for iy in range(2*ny+1):
            if ix % 2 and iy % 2:
                continue
            ids[(ix, iy)] = node
            node += 1
    ix, iy = 2*element_x, 2*element_y
    grid = ((ix, iy), (ix+2, iy), (ix+2, iy+2), (ix, iy+2),
            (ix+1, iy), (ix+2, iy+1), (ix+1, iy+2), (ix, iy+1))
    nodes = tuple(ids[p] for p in grid)

    def coordinates_unchecked(controls):
        # Nullspace basis directions need not themselves lie in the physical box.
        out = []
        for ix_node in range(2*nx+1):
            for iy_node in range(2*ny+1):
                if ix_node % 2 and iy_node % 2:
                    continue
                t = F(ix_node, 2*nx)
                eta_node = F(iy_node, 2*ny) - F(1, 2)
                h0 = F(7, 5) - F(3, 5)*t
                spacing = F(1, m+1)
                phi = tuple(max(F(0), 1-abs(t-F(j+1, m+1))/spacing)
                            for j in range(m))
                height = h0*(1+amplitude*sum(
                    (p*v for p, v in zip(phi, controls)), F(0)
                ))
                out.append((F(8)*t, eta_node*height))
        return tuple(out)

    coords_by_axis = [coords0]
    for k in range(dim):
        direction = [F(0)]*m
        direction[k] = F(1)
        direction[-1] = -coeff[k]/coeff[-1]
        coords_by_axis.append(coordinates_unchecked(tuple(direction)))

    jac = [[{} for _ in range(2)] for _ in range(2)]
    for r in range(2):
        for c in range(2):
            constant = sum((dshape[r][a]*coords_by_axis[0][nodes[a]][c]
                            for a in range(8)), ZERO)
            terms = {(0,)*dim: constant}
            for k in range(dim):
                delta = sum((dshape[r][a] *
                             (coords_by_axis[k+1][nodes[a]][c] -
                              coords_by_axis[0][nodes[a]][c])
                             for a in range(8)), ZERO)
                if delta != ZERO:
                    exponent = tuple(1 if j == k else 0 for j in range(dim))
                    terms[exponent] = delta
            jac[r][c] = terms
    return jac, dshape


def quadrature_polynomial(nx, ny, m, amplitude, element_x, element_y,
                          xi, eta, build_numerator=True):
    """Return exact det(J), W=det(J)B, and optionally N=W^T D W.

    Set build_numerator=False when contracting a fixed trial field; this avoids
    constructing the 16x16 polynomial matrix only to contract it immediately.
    """
    J, dshape = _dot_jacobian(nx, ny, m, amplitude, element_x, element_y,
                              xi, eta)
    det = _sub(_mul(J[0][0], J[1][1]), _mul(J[0][1], J[1][0]))
    if any(sum(e) > 1 for e in det):
        raise ArithmeticError("Q8 determinant is not affine in free controls")
    adj = ((J[1][1], _scale(J[0][1], -1)),
           (_scale(J[1][0], -1), J[0][0]))
    Fgrad = [[{} for _ in range(8)] for _ in range(2)]
    for r in range(2):
        for a in range(8):
            Fgrad[r][a] = _add(
                _scale(adj[r][0], dshape[0][a]),
                _scale(adj[r][1], dshape[1][a]),
            )
    W = [[{} for _ in range(16)] for _ in range(3)]
    for a in range(8):
        W[0][2*a] = Fgrad[0][a]
        W[1][2*a+1] = Fgrad[1][a]
        W[2][2*a] = Fgrad[1][a]
        W[2][2*a+1] = Fgrad[0][a]

    if not build_numerator:
        return det, W, None

    N = [[{} for _ in range(16)] for _ in range(16)]
    for i, j in product(range(16), repeat=2):
        value = {}
        for r in range(3):
            for s in range(3):
                value = _add(value, _scale(
                    _mul(W[r][i], W[s][j]), D_EXACT[r][s]
                ))
        if any(sum(e) > 2 for e in value):
            raise ArithmeticError("Q8 energy numerator degree exceeds two")
        N[i][j] = value
    return det, W, N


def interval_width_report(polynomial, decimal_places=24):
    """Coefficient-wise rational enclosure widths and their collective L1 sum."""
    radii = []
    for coefficient in polynomial.values():
        lo, hi = enclose_q15(coefficient, decimal_places)
        midpoint = (lo + hi) / 2
        radii.append(max(midpoint-lo, hi-midpoint))
    return {
        "coefficient_count": len(radii),
        "max_coefficient_radius": max(radii, default=F(0)),
        "sum_coefficient_radii": sum(radii, F(0)),
    }


def matrix_numerator_width_report(N, decimal_places=24):
    """Collective enclosure width across every entry and monomial of N."""
    reports = [interval_width_report(N[i][j], decimal_places)
               for i, j in product(range(16), repeat=2)]
    return {
        "matrix_entries": 256,
        "nonzero_polynomial_entries": sum(r["coefficient_count"] > 0 for r in reports),
        "coefficient_count": sum(r["coefficient_count"] for r in reports),
        "max_coefficient_radius": max(r["max_coefficient_radius"] for r in reports),
        "sum_coefficient_radii": sum(
            (r["sum_coefficient_radii"] for r in reports), F(0)
        ),
    }


def quadrature_polynomial_profile(nx=5, ny=2, m=4, amplitude=F(3, 10),
                                  decimal_places=24):
    """Build and report every Q8 Gauss-point N_q coefficient width."""
    rows = []
    for ex in range(nx):
        for ey in range(ny):
            for qx, xi in enumerate(GAUSS_POINTS):
                for qy, eta in enumerate(GAUSS_POINTS):
                    det, _W, N = quadrature_polynomial(
                        nx, ny, m, amplitude, ex, ey, xi, eta
                    )
                    det_report = interval_width_report(det, decimal_places)
                    n_report = matrix_numerator_width_report(N, decimal_places)
                    rows.append({
                        "element": [ex, ey],
                        "gauss_index": [qx, qy],
                        "determinant_degree": max(map(sum, det), default=0),
                        "determinant_coefficients": len(det),
                        "determinant_interval": det_report,
                        "N": n_report,
                    })
    return {
        "status": "EXACT_Q8_NUMERATOR_ONLY_NO_RECIPROCAL_OR_COMPLIANCE_CERTIFICATE",
        "parameters": m,
        "free_variables": m-1,
        "elements": nx*ny,
        "quadrature_points": len(rows),
        "rows": rows,
    }


def _poly_add(a, b):
    return _add(a, b)


def _poly_mul(a, b):
    return _mul(a, b)


def contract_numerator_with_trial_field(N, field_exponents,
                                        field_coefficients,
                                        local_free_dofs):
    """Contract N=W^T D W with an exact rational polynomial trial field.

    field_coefficients is [monomial][free displacement DOF], with entries
    accepted by Fraction. local_free_dofs maps each of the 16 element DOFs
    to a global free-DOF index, or None for a fixed DOF (whose trial value is
    exactly zero). The result is the exact Q(sqrt(15))[y] numerator
    v_e(y)^T N(y) v_e(y), before division by det(J) and Gauss weighting.
    """
    if len(N) != 16 or any(len(row) != 16 for row in N):
        raise ValueError("N must be a 16x16 polynomial matrix")
    if len(local_free_dofs) != 16:
        raise ValueError("local_free_dofs must contain 16 entries")
    if len(field_exponents) != len(field_coefficients):
        raise ValueError("trial exponents and coefficient rows differ in length")
    if not field_exponents:
        raise ValueError("trial field must contain at least one monomial")
    dimension = len(field_exponents[0])
    if any(len(alpha) != dimension for alpha in field_exponents):
        raise ValueError("inconsistent trial-field exponent dimensions")
    if any(len(row) == 0 for row in field_coefficients):
        raise ValueError("trial coefficient rows must be nonempty")
    nfree = len(field_coefficients[0])
    if any(len(row) != nfree for row in field_coefficients):
        raise ValueError("inconsistent trial-field coefficient row lengths")
    if any(index is not None and (index < 0 or index >= nfree)
           for index in local_free_dofs):
        raise ValueError("local free-DOF index outside trial coefficient matrix")

    displacement = []
    for local_index, global_index in enumerate(local_free_dofs):
        polynomial = {}
        if global_index is not None:
            for alpha, row in zip(field_exponents, field_coefficients):
                coefficient = F(row[global_index])
                if coefficient:
                    polynomial[tuple(alpha)] = Q15.coerce(coefficient)
        displacement.append(polynomial)

    energy = {}
    for i in range(16):
        if not displacement[i]:
            continue
        for j in range(16):
            if not displacement[j] or not N[i][j]:
                continue
            term = _mul(N[i][j], _mul(displacement[i], displacement[j]))
            energy = _add(energy, term)
    return energy



def contract_cofactor_with_trial_field(W, field_exponents,
                                       field_coefficients,
                                       local_free_dofs):
    """Compute v^T W^T D W v as (Wv)^T D (Wv), without forming N.

    This is algebraically identical to contract_numerator_with_trial_field,
    but avoids constructing and multiplying all 256 entries of N.
    """
    if len(W) != 3 or any(len(row) != 16 for row in W):
        raise ValueError("W must be a 3x16 polynomial matrix")
    if len(local_free_dofs) != 16:
        raise ValueError("local_free_dofs must contain 16 entries")
    if len(field_exponents) != len(field_coefficients) or not field_exponents:
        raise ValueError("invalid trial field dimensions")
    dimension = len(field_exponents[0])
    if any(len(alpha) != dimension for alpha in field_exponents):
        raise ValueError("inconsistent trial exponent dimensions")
    nfree = len(field_coefficients[0])
    if any(len(row) != nfree for row in field_coefficients):
        raise ValueError("inconsistent trial coefficient dimensions")
    if any(index is not None and (index < 0 or index >= nfree)
           for index in local_free_dofs):
        raise ValueError("local free-DOF index outside trial coefficient matrix")

    displacement = [{} for _ in range(16)]
    for local_index, global_index in enumerate(local_free_dofs):
        if global_index is None:
            continue
        poly = {}
        for alpha, row in zip(field_exponents, field_coefficients):
            value = F(row[global_index])
            if value:
                poly[tuple(alpha)] = Q15.coerce(value)
        displacement[local_index] = poly

    strain_numerator = []
    for r in range(3):
        component = {}
        for i in range(16):
            if W[r][i] and displacement[i]:
                component = _add(component, _mul(W[r][i], displacement[i]))
        strain_numerator.append(component)

    energy = {}
    for r in range(3):
        for s in range(3):
            if strain_numerator[r] and strain_numerator[s] and D_EXACT[r][s]:
                energy = _add(
                    energy,
                    _scale(_mul(strain_numerator[r], strain_numerator[s]),
                           D_EXACT[r][s])
                )
    return energy


def contracted_numerator_width_report(N, field_exponents,
                                      field_coefficients,
                                      local_free_dofs,
                                      decimal_places=24):
    """Coefficient enclosure widths after the full v^T N v contraction."""
    polynomial = contract_numerator_with_trial_field(
        N, field_exponents, field_coefficients, local_free_dofs
    )
    report = interval_width_report(polynomial, decimal_places)
    report["polynomial_total_degree"] = max(
        map(sum, polynomial), default=0
    )
    return report
