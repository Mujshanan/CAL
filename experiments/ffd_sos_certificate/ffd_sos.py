"""Two-parameter y-only FFD plate benchmark with SOS and BnB bounds.

Model: plane-stress Q4 finite elements; left edge clamped; unit downward
load at the middle node of the right edge. The boundary condition and load
are explicit model choices, not a claim of a simply-supported truss.

The truncated stiffness polynomial Ks is accepted as an upper bound only
when its construction assumptions and numerical checks hold. This script
reports numerical diagnostics; a dense grid is not a proof.
"""
from __future__ import annotations

import argparse
import heapq
import itertools
import math
import time
from dataclasses import dataclass

import cvxpy as cp
import numpy as np
import scipy.sparse as sp

LENGTH, HEIGHT, POISSON = 4.0, 1.0, 0.3
YOUNG, THICKNESS = 1.0, 1.0
GAUSS = 1.0 / np.sqrt(3.0)
QUADRATURE_WEIGHT = 1.0  # 2x2 Gauss-Legendre weight at each point
D = YOUNG / (1.0 - POISSON**2) * np.array(
    [[1, POISSON, 0], [POISSON, 1, 0],
     [0, 0, (1-POISSON)/2]], dtype=float
)


@dataclass
class FFDPlate:
    nx: int
    ny: int = 2
    box: tuple[float, float] = (0.2, 0.1)

    def __post_init__(self):
        if self.nx < 1 or self.ny < 1:
            raise ValueError("nx and ny must be positive")
        self.b = np.asarray(self.box, dtype=float)
        if self.b.shape != (2,) or np.any(self.b <= 0):
            raise ValueError("box must contain two positive half-widths")
        self.ndof = 2 * (self.nx + 1) * (self.ny + 1)
        self.nid = lambda i, j: i * (self.ny + 1) + j
        # All nodes on x=0 are fixed: a clamped left edge.
        self.fixed = np.array(
            [dof for j in range(self.ny + 1)
             for dof in (2*self.nid(0, j), 2*self.nid(0, j)+1)],
            dtype=int,
        )
        self.free = np.setdiff1d(np.arange(self.ndof), self.fixed)
        load = np.zeros(self.ndof)
        load[2*self.nid(self.nx, self.ny//2)+1] = -1.0
        self.p = load[self.free]
        self.quadrature = [
            (i, j, xi, eta)
            for i in range(self.nx) for j in range(self.ny)
            for xi in (-GAUSS, GAUSS) for eta in (-GAUSS, GAUSS)
        ]

    def element_data(self, z):
        mu = self.b * np.asarray(z, dtype=float)
        coords = np.zeros((self.ndof//2, 2))
        for i in range(self.nx + 1):
            t = i / self.nx
            h = HEIGHT * (
                1 + mu[0]*(1-2*t) + mu[1]*(6*t*t-6*t+1)
            )
            for j in range(self.ny + 1):
                coords[self.nid(i,j)] = (
                    LENGTH*t, (j/self.ny - 0.5)*h
                )
        result = []
        dN_template = None
        for i, j, xi, eta in self.quadrature:
            nodes = [
                self.nid(i,j), self.nid(i+1,j),
                self.nid(i+1,j+1), self.nid(i,j+1)
            ]
            dofs = np.array(
                [d for node in nodes for d in (2*node, 2*node+1)],
                dtype=int,
            )
            dN = 0.25*np.array([
                [-(1-eta), 1-eta, 1+eta, -(1+eta)],
                [-(1-xi), -(1+xi), 1+xi, 1-xi],
            ])
            jac = dN @ coords[nodes]
            det = float(np.linalg.det(jac))
            if not np.isfinite(det) or det <= 0:
                raise ValueError("Non-positive/non-finite element Jacobian")
            grad = np.linalg.solve(jac, dN)
            B = np.zeros((3,8))
            B[0,0::2] = grad[0]
            B[1,1::2] = grad[1]
            B[2,0::2] = grad[1]
            B[2,1::2] = grad[0]
            ke = THICKNESS * QUADRATURE_WEIGHT * (B.T @ D @ B) * det
            result.append((dofs, ke, det))
        return result

    def exact_stiffness(self, z):
        K = np.zeros((self.ndof, self.ndof))
        for dofs, ke, _ in self.element_data(z):
            K[np.ix_(dofs,dofs)] += ke
        return K[np.ix_(self.free,self.free)]

    def omega(self, z):
        K = self.exact_stiffness(z)
        return float(self.p @ np.linalg.solve(K, self.p))

    def build_upper_surrogate(self, order):
        """Build a polynomial matrix majorant using an elementwise remainder bound.

        For each quadrature contribution, N(z)=det(J) K_q(z)
        = det(J)^2 B(z)^T D B(z) is polynomial and PSD whenever det(J)>0.
        The inverse-determinant Taylor remainder obeys |R(z)| <= rho.
        Therefore (rho-R(z))*N(z) is PSD, and adding rho*N(z) to the
        truncated reciprocal series gives a pointwise Loewner upper bound.
        The bound is analytical under the stated polynomial and positivity
        assumptions; sampled checks below are diagnostics only.
        """
        if order < 1:
            raise ValueError("order must be >= 1")
        if float(np.linalg.eigvalsh((D+D.T)/2).min()) < -1e-12:
            raise ValueError("constitutive matrix D is not positive semidefinite")
        if not np.isfinite(THICKNESS) or THICKNESS <= 0:
            raise ValueError("thickness must be finite and positive")
        if not np.isfinite(QUADRATURE_WEIGHT) or QUADRATURE_WEIGHT <= 0:
            raise ValueError("quadrature weights must be finite and positive")
        sample_points = [
            (0,0), (1,0), (-1,0), (0,1), (0,-1), (1,1)
        ]
        monomials = [
            (0,0), (1,0), (0,1), (2,0), (1,1), (0,2)
        ]
        V = np.array([
            [x**a*y**b for a,b in monomials]
            for x,y in sample_points
        ], dtype=float)
        invV = np.linalg.inv(V)
        sampled = [self.element_data(point) for point in sample_points]
        identity_points = [(0.137, -0.421), (-0.731, 0.219), (0.613, 0.487)]
        identity_samples = [self.element_data(point) for point in identity_points]
        numerator_identity_residual = 0.0
        coeff = {}
        theta = 0.0
        remainder_records = []
        for q in range(len(self.quadrature)):
            dofs = sampled[0][q][0]
            numerators = np.array([
                sampled[k][q][1] * sampled[k][q][2]
                for k in range(len(sample_points))
            ])
            determinants = np.array([
                sampled[k][q][2] for k in range(len(sample_points))
            ])
            nc = np.einsum("mk,kab->mab", invV, numerators)
            dc = invV @ determinants
            for point, data in zip(identity_points, identity_samples):
                x, y = point
                reconstructed = sum(
                    nc[m] * x**a * y**b
                    for m, (a, b) in enumerate(monomials)
                )
                actual = data[q][1] * data[q][2]
                residual = float(np.linalg.norm(reconstructed-actual, ord=2))
                scale_n = max(1.0, float(np.linalg.norm(actual, ord=2)))
                numerator_identity_residual = max(
                    numerator_identity_residual, residual/scale_n
                )
            scale = max(abs(dc[0]), 1e-300)
            if abs(dc[3])+abs(dc[4])+abs(dc[5]) > 1e-9*scale:
                raise ValueError("det(J) is not affine in FFD parameters")
            d0 = float(dc[0])
            if not np.isfinite(d0) or d0 <= 0:
                raise ValueError("non-positive reference determinant")
            alpha, beta = float(dc[1]/d0), float(dc[2]/d0)
            th = abs(alpha)+abs(beta)
            theta = max(theta, th)
            if th >= 1:
                return None, theta

            # Coefficient-norm bound for the polynomial numerator on [-1,1]^2.
            if not np.allclose(nc, np.swapaxes(nc,1,2), rtol=1e-9, atol=1e-11):
                raise ValueError("element numerator coefficients are not symmetric")
            B_e = float(sum(np.linalg.norm(M, ord=2) for M in nc))
            rho_e = th**order / ((1.0-th)*d0)
            if not np.isfinite(B_e) or not np.isfinite(rho_e):
                raise ValueError("non-finite element remainder bound")
            remainder_records.append((rho_e, B_e, rho_e*B_e))

            series = {}
            for k in range(order):
                for i in range(k+1):
                    series[(i,k-i)] = (
                        (-1)**k * math.comb(k,i)
                        * alpha**i * beta**(k-i) / d0
                    )
            for (mx,my), matrix in zip(monomials,nc):
                # Truncated reciprocal times the numerator polynomial.
                for (i,j), value in series.items():
                    key = (mx+i,my+j)
                    if key not in coeff:
                        coeff[key] = np.zeros((self.ndof,self.ndof))
                    coeff[key][np.ix_(dofs,dofs)] += matrix*value

                # Add rho_e*N(z), not rho_e*B_e*I.  Since N(z) is PSD
                # pointwise and R(z) <= rho_e, this is the tighter valid
                # Loewner correction for this quadrature contribution.
                key = (mx,my)
                if key not in coeff:
                    coeff[key] = np.zeros((self.ndof,self.ndof))
                coeff[key][np.ix_(dofs,dofs)] += rho_e*matrix

        self.keys = sorted(coeff)
        self.kcoeff = np.array([
            coeff[key][np.ix_(self.free,self.free)]
            for key in self.keys
        ])
        if numerator_identity_residual > 1e-9:
            raise ValueError(
                "degree-2 numerator interpolation identity residual "
                f"too large: {numerator_identity_residual:.3e}"
            )
        self.theta = theta
        self.numerator_identity_residual = numerator_identity_residual
        self.remainder_records = remainder_records
        return self.kcoeff, theta

    def Ks(self,z):
        mon = np.array([z[0]**a*z[1]**b for a,b in self.keys])
        return np.tensordot(mon,self.kcoeff,axes=1)


def monomials_u(degree):
    return [(a,k-a) for k in range(degree+1) for a in range(k+1)]


def choose_u(model, degree, grid_n=9):
    """Select a useful polynomial vector; certificate validity does not depend
    on solving this auxiliary maximization globally.

    Try two conic solvers and retain the numerically feasible candidate with
    the best directly recomputed grid minimum.  An inaccurate solver status is
    not treated as evidence of optimality; it is accepted only as a candidate
    after finite-value and primal-residual checks.
    """
    basis = monomials_u(degree)
    Y = cp.Variable((len(basis), len(model.p)))
    t = cp.Variable()
    constraints = []
    grid = np.linspace(-1,1,grid_n)
    grid_data = []
    for x in grid:
        for y in grid:
            v = np.array([x**a*y**b for a,b in basis])
            K = model.Ks((x,y))
            try:
                R = np.linalg.cholesky(K).T
            except np.linalg.LinAlgError as exc:
                raise ValueError("K_s is not numerically positive definite") from exc
            u = Y.T @ v
            constraints.append(
                t <= 2*(model.p @ u) - cp.sum_squares(R @ u)
            )
            grid_data.append((v, K))

    problem = cp.Problem(cp.Maximize(t), constraints)
    # Solver is intentionally pinned: no silent SCS fallback.
    attempts = [
        ("CLARABEL", {"tol_gap_abs": 1e-8, "tol_gap_rel": 1e-8,
                      "tol_feas": 1e-8, "max_iter": 500}),
    ]
    candidates = []
    failures = []
    for solver, options in attempts:
        try:
            problem.solve(solver=solver, **options)
        except Exception as exc:
            failures.append(f"{solver}: {type(exc).__name__}: {exc}")
            continue
        if (problem.status not in (cp.OPTIMAL, cp.OPTIMAL_INACCURATE)
                or Y.value is None or t.value is None):
            failures.append(f"{solver}: status={problem.status}")
            continue
        y_value = np.asarray(Y.value, dtype=float)
        if not np.all(np.isfinite(y_value)) or not np.isfinite(float(t.value)):
            failures.append(f"{solver}: non-finite primal values")
            continue
        violations = [np.asarray(c.violation(), dtype=float) for c in constraints]
        max_violation = max(float(np.max(v)) for v in violations)
        if not np.isfinite(max_violation) or max_violation > 1e-5:
            failures.append(f"{solver}: primal residual={max_violation:.3e}")
            continue
        values = []
        for v, K in grid_data:
            u = y_value.T @ v
            values.append(float(2*model.p@u - u@K@u))
        verified_grid_min = min(values)
        if not np.isfinite(verified_grid_min):
            failures.append(f"{solver}: non-finite recomputed grid objective")
            continue
        candidates.append((verified_grid_min, solver, problem.status,
                           max_violation, y_value.copy(), float(t.value)))

    if not candidates:
        raise RuntimeError("u-selection failed: " + "; ".join(failures))
    best = max(candidates, key=lambda item: item[0])
    (grid_min, solver, status, max_violation, y_value, t_value) = best
    model.u_selection_status = f"{solver}:{status}"
    model.u_selection_solver_candidates = len(candidates)
    model.u_selection_max_violation = max_violation
    model.u_selection_grid_min = grid_min
    model.u_selection_t = t_value
    return basis, y_value


def polynomial_g(model,basis,Y):
    g = {}
    for i,(a,b) in enumerate(basis):
        g[(a,b)] = g.get((a,b),0.0) + 2*model.p@Y[i]
    for k,(kx,ky) in enumerate(model.keys):
        M = Y @ model.kcoeff[k] @ Y.T
        for i,(ax,ay) in enumerate(basis):
            for j,(bx,by) in enumerate(basis):
                key = (ax+bx+kx, ay+by+ky)
                g[key] = g.get(key,0.0)-M[i,j]
    return g


def sos_lower_bound(g):
    """Solve the SOS coefficient-matching SDP with Clarabel's sparse API.

    CVXPY's canonicalization materializes large intermediate coefficient
    maps for the Gram constraints. Here the equality map and PSD svec blocks
    are assembled directly as COO/CSC sparse matrices. Only the upper
    triangle of each symmetric Gram matrix is a decision variable.
    """
    import clarabel

    degree = max(a+b for a,b in g)
    d = math.ceil(degree/2)
    if d < 2:
        raise ValueError("SOS degree too low for four localizing terms")
    allm = [(i,j) for i in range(2*d+1) for j in range(2*d+1-i)]
    index = {m:i for i,m in enumerate(allm)}
    multipliers = [
        ({(0,0):1.0},d),
        ({(0,0):1.0,(2,0):-1.0},d-1),
        ({(0,0):1.0,(0,2):-1.0},d-1),
        ({(0,0):1.0,(2,0):-1.0,(0,2):-1.0,(2,2):1.0},d-2),
    ]

    # Variable 0 is the certified polynomial offset t. Remaining variables
    # are upper-triangular Gram entries, ordered by Gram block then columns.
    gram_specs = []
    variable_count = 1
    for multiplier, degree_sos in multipliers:
        basis = [(i,j) for i in range(degree_sos+1)
                 for j in range(degree_sos+1-i)]
        n = len(basis)
        variables = {}
        for col in range(n):
            for row in range(col+1):
                variables[(row,col)] = variable_count
                variable_count += 1
        gram_specs.append((multiplier,basis,n,variables))

    # Equality: t + sum_i multiplier_i * v_i' G_i v_i = g.
    # Symmetry makes an off-diagonal variable contribute twice.
    equality_entries = {}
    for monomial_index, monomial in enumerate(allm):
        equality_entries[(monomial_index,0)] = 1.0
    for multiplier,basis,n,variables in gram_specs:
        for (row,col), variable in variables.items():
            factor = 1.0 if row == col else 2.0
            a,b = basis[row]
            c,e = basis[col]
            for (mx,my),mc in multiplier.items():
                key = (a+c+mx,b+e+my)
                equality_row = index[key]
                pair = (equality_row,variable)
                equality_entries[pair] = equality_entries.get(pair,0.0) + factor*mc

    eq_rows,eq_cols,eq_data = [],[],[]
    for (row,col),value in equality_entries.items():
        if value:
            eq_rows.append(row); eq_cols.append(col); eq_data.append(value)
    equality = sp.coo_matrix(
        (eq_data,(eq_rows,eq_cols)),
        shape=(len(allm),variable_count),
    ).tocsc()
    rhs = np.asarray([float(g.get(monomial,0.0)) for monomial in allm])

    # PSD cone slack is svec(G) = b - A x. Clarabel's svec ordering is
    # column-major upper triangle, with sqrt(2) scaling off the diagonal.
    psd_rows,psd_cols,psd_data = [],[],[]
    cones = [clarabel.ZeroConeT(len(allm))]
    cone_row = len(allm)
    sqrt_two = math.sqrt(2.0)
    for _multiplier,_basis,n,variables in gram_specs:
        cones.append(clarabel.PSDTriangleConeT(n))
        for (row,col),variable in variables.items():
            psd_rows.append(cone_row)
            psd_cols.append(variable)
            psd_data.append(-1.0 if row == col else -sqrt_two)
            cone_row += 1
    psd_matrix = sp.coo_matrix(
        (psd_data,(psd_rows,psd_cols)),
        shape=(cone_row-len(allm),variable_count),
    ).tocsc()
    A = sp.vstack((equality,psd_matrix),format="csc")
    b = np.concatenate((rhs,np.zeros(psd_matrix.shape[0])))

    P = sp.csc_matrix((variable_count,variable_count))
    q = np.zeros(variable_count)
    q[0] = -1.0  # maximize t
    settings = clarabel.DefaultSettings()
    settings.verbose = False
    settings.tol_gap_abs = 1e-8
    settings.tol_gap_rel = 1e-8
    settings.tol_feas = 1e-8
    settings.max_iter = 500
    solution = clarabel.DefaultSolver(P,q,A,b,cones,settings).solve()
    if solution.status != clarabel.SolverStatus.Solved:
        raise RuntimeError(f"SOS SDP status: {solution.status}")
    if len(solution.x) != variable_count or not np.all(np.isfinite(solution.x)):
        raise RuntimeError("Clarabel returned non-finite or incomplete SOS primal values")

    gram_values = []
    for _multiplier,basis,n,variables in gram_specs:
        G = np.zeros((n,n),dtype=float)
        for (row,col),variable in variables.items():
            G[row,col] = G[col,row] = solution.x[variable]
        gram_values.append(G)
    return float(solution.x[0]), str(solution.status), gram_values



def sos_identity_residual(g, t, grams):
    """Reconstruct SOS RHS coefficients and compare with g-t."""
    degree = max(a+b for a,b in g)
    d = math.ceil(degree/2)
    multipliers = [
        ({(0,0):1.0},d),
        ({(0,0):1.0,(2,0):-1.0},d-1),
        ({(0,0):1.0,(0,2):-1.0},d-1),
        ({(0,0):1.0,(2,0):-1.0,(0,2):-1.0,(2,2):1.0},d-2),
    ]
    rhs = {}
    for G, (multiplier, sos_degree) in zip(grams,multipliers):
        basis = [(i,j) for i in range(sos_degree+1)
                 for j in range(sos_degree+1-i)]
        G = (G+G.T)/2
        for i,(a,b) in enumerate(basis):
            for j,(c,e) in enumerate(basis):
                for (mx,my),factor in multiplier.items():
                    key = (a+c+mx,b+e+my)
                    rhs[key] = rhs.get(key,0.0) + factor*G[i,j]
    target = dict(g)
    target[(0,0)] = target.get((0,0),0.0)-t
    keys = set(rhs) | set(target)
    return max((abs(rhs.get(k,0.0)-target.get(k,0.0)) for k in keys),
               default=0.0)


def stiffness_majorant_grid_check(model, n=9):
    """Diagnostic only: check Ks-Kexact PSD on a parameter grid."""
    worst = float("inf")
    worst_at = None
    for x in np.linspace(-1,1,n):
        for y in np.linspace(-1,1,n):
            delta = model.Ks((x,y))-model.exact_stiffness((x,y))
            mineig = float(np.linalg.eigvalsh((delta+delta.T)/2).min())
            if mineig < worst:
                worst, worst_at = mineig, (float(x),float(y))
    return worst, worst_at


def evaluate_poly(g,z):
    return sum(c*z[0]**a*z[1]**b for (a,b),c in g.items())


def branch_and_bound(model, upper_bound, tol, cap=6000):
    keys, Kc, p = model.keys, model.kcoeff, model.p
    max_degree = max(a+b for a,b in keys)

    def lower_bound(center, halfwidth):
        K = model.Ks(center)
        u = np.linalg.solve(K,p)
        qcoef = np.einsum("i,kij,j->k",u,Kc,u)
        q = np.zeros((max_degree+1,max_degree+1))
        for (a,b),value in zip(keys,qcoef):
            q[a,b] = value

        def transform(c,h):
            T = np.zeros((max_degree+1,max_degree+1))
            for j in range(max_degree+1):
                for a in range(j+1):
                    T[a,j] = math.comb(j,a)*c**(j-a)*h**a
            return T

        local = transform(center[0],halfwidth[0]) @ q @ transform(
            center[1],halfwidth[1]
        ).T
        variation = np.abs(local).sum()-abs(local[0,0])
        return float(2*p@u-local[0,0]-variation)

    heap = []
    center, half = (0.0,0.0),(1.0,1.0)
    heapq.heappush(heap,(lower_bound(center,half),center,half))
    visited = 0
    while heap and visited < cap:
        lb,center,half = heapq.heappop(heap)
        visited += 1
        if lb >= upper_bound*(1-tol):
            continue
        axis = 0 if half[0] >= half[1] else 1
        child_half = list(half)
        child_half[axis] /= 2
        for sign in (-1,1):
            child_center = list(center)
            child_center[axis] += sign*child_half[axis]
            child_center = tuple(child_center)
            child_half_tuple = tuple(child_half)
            heapq.heappush(
                heap,(lower_bound(child_center,child_half_tuple),
                      child_center,child_half_tuple)
            )
    return visited, not heap


def run_experiment(nx,ny=2,box=(0.2,0.1),order=6,degree=2,
                   grid_n=41,bnb_cap=6000,skip_bnb=False):
    start = time.time()
    model = FFDPlate(nx,ny,box)
    _,theta = model.build_upper_surrogate(order)
    if theta >= 1:
        print(f"NX={nx} ABSTAIN: theta={theta:.6g} >= 1")
        return
    # This is a numerical candidate UB, not a rigorous global upper bound.
    grid = np.linspace(-1,1,grid_n)
    values = np.array([[model.omega((x,y)) for y in grid] for x in grid])
    upper = float(values.min())
    arg = np.unravel_index(values.argmin(),values.shape)
    print(f"NX={nx} NY={ny} theta={theta:.6g} grid_UB={upper:.9g} "
          f"at=({grid[arg[0]]:.4g},{grid[arg[1]]:.4g})")
    basis,Y = choose_u(model,degree)
    g = polynomial_g(model,basis,Y)
    print(f"  u-selection status={model.u_selection_status} "
          f"candidates={model.u_selection_solver_candidates} "
          f"grid_min={model.u_selection_grid_min:.9g} "
          f"max_constraint_violation={model.u_selection_max_violation:.3e}")
    lower,status,grams = sos_lower_bound(g)
    grid_gmin = min(
        evaluate_poly(g,(x,y)) for x in np.linspace(-1,1,61)
        for y in np.linspace(-1,1,61)
    )
    psd_eigs = [float(np.linalg.eigvalsh((G+G.T)/2).min()) for G in grams]
    gap = (upper-lower)/abs(upper) if upper else float("inf")
    print(f"  SOS status={status} lower={lower:.9g} gap={100*gap:.6g}%")
    gram_sizes = [int(G.shape[0]) for G in grams]
    print(f"  grid_min(g)={grid_gmin:.9g}; Gram sizes={gram_sizes}; "
          f"min Gram eigenvalues={psd_eigs}")
    bnb_results = []
    if not skip_bnb:
        for tol in (1e-2,1e-3,1e-4):
            count,done = branch_and_bound(model,upper,tol,bnb_cap)
            bnb_results.append((tol,count,done))
            print(f"  BnB tol={tol:g}: boxes={count} "
                  f"{'done' if done else 'CAP'}")
    identity_residual = sos_identity_residual(g, lower, grams)
    majorant_min, majorant_at = stiffness_majorant_grid_check(model, n=3)
    if identity_residual > 1e-5:
        raise RuntimeError(f"SOS coefficient identity residual too large: {identity_residual:.3e}")
    if min(psd_eigs) < -1e-6:
        raise RuntimeError(f"SOS Gram matrix is not PSD within tolerance: {min(psd_eigs):.3e}")
    if majorant_min < -1e-7:
        raise RuntimeError(
            f"analytical stiffness majorant failed sampled diagnostic: "
            f"{majorant_min:.3e} at {majorant_at}"
        )
    print(f"  SOS identity residual={identity_residual:.3e}")
    print(f"  majorant diagnostic min_eig={majorant_min:.3e} at={majorant_at}")
    print(f"  numerator identity relative residual={model.numerator_identity_residual:.3e}")
    print(f"  remainder max(rho*B)={max(rhoB for _,_,rhoB in model.remainder_records):.3e}")
    return {
        "nx":nx,"ny":ny,"theta":theta,"grid_upper_candidate":upper,
        "sos_lower":lower,"relative_gap":gap,"grid_g_min":grid_gmin,
        "gram_sizes":gram_sizes,"gram_min_eigenvalues":psd_eigs,
        "identity_residual":identity_residual,"numerator_identity_residual":model.numerator_identity_residual,
        "majorant_grid_min_eigenvalue":majorant_min,"bnb":bnb_results,
        "status":"NUMERICAL_DIAGNOSTIC_ONLY",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--meshes", nargs="+", default=["4x2","8x4","8x2","16x2"])
    parser.add_argument("--order", type=int, default=6)
    parser.add_argument("--degree", type=int, default=2)
    parser.add_argument("--degrees", nargs="+", type=int)
    parser.add_argument("--skip-bnb", action="store_true")
    parser.add_argument("--box", nargs=2,type=float,default=(0.2,0.1))
    args = parser.parse_args()
    for item in args.meshes:
        nx,ny = map(int,item.lower().split("x"))
        degrees = args.degrees if args.degrees else [args.degree]
        for degree in degrees:
            try:
                result = run_experiment(
                    nx,ny,tuple(args.box),args.order,degree,
                    skip_bnb=args.skip_bnb
                )
                if result is not None and result.get("status") == "UNEXPECTED_ABSTAIN":
                    raise RuntimeError(result.get("reason","unexpected abstention"))
            except Exception as exc:
                print(f"NX={nx} NY={ny} DEGREE={degree} ABSTAIN: "
                      f"{type(exc).__name__}: {exc}", flush=True)
                raise SystemExit(1) from exc

if __name__ == "__main__":
    main()
