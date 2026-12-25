"""Family B Q4 benchmark.

PropF retains the supplied geometry and element mechanics. Prob is a
contract reconstruction, not recovered historical source. The small C
namespace below supplies the NY/L/H/D constants required by the prototype;
L, H and D are shared with the FFD experiment's material/geometry constants.
"""
from __future__ import annotations

import argparse
from types import SimpleNamespace

import numpy as np
import mpmath as mp
from scipy.stats import qmc
import ffd_sos as _ffd
from exact_sos import certify_sos_lower_bound
from interval_coefficients import interval_polynomial_g
from fractions import Fraction

# Compatibility constants for the supplied PropF/Prob call contract.
# Set C.NY before constructing a model; do not mutate it while one is alive.
C = SimpleNamespace(NY=2)
L, H, D = _ffd.LENGTH, _ffd.HEIGHT, _ffd.D

FAM = {}
FAM['camber+thick']   = lambda mu,t,e: (L*t, e*H*(1+mu[1]*(1-2*t)) + mu[0]*np.sin(np.pi*t))
FAM['camber+camber2'] = lambda mu,t,e: (L*t, e*H + mu[0]*np.sin(np.pi*t) + mu[1]*np.sin(2*np.pi*t))
FAM['camber+thick2']  = lambda mu,t,e: (L*t, e*H*(1+mu[1]*np.sin(np.pi*t)) + mu[0]*np.sin(np.pi*t))

BASIS2 = [(0,0),(1,0),(0,1),(2,0),(1,1),(0,2)]
NODES2 = [(0,0),(1,0),(-1,0),(0,1),(0,-1),(1,1)]


class Prob:
    def __init__(s, NX, b):
        s.NX, s.b = NX, np.asarray(b, float)
        s.NDOF = 2*(NX+1)*(C.NY+1)
        g = 1/np.sqrt(3)
        s.ELQ = [(i,j,xi,et) for i in range(NX) for j in range(C.NY)
                 for xi in (-g,g) for et in (-g,g)]
        s.FREE = np.arange(2*(C.NY+1), s.NDOF)          # clamp i=0
        P = np.zeros(s.NDOF)
        P[2*s.nid(NX, C.NY//2)+1] = -1.0                # unit tip load
        s.P = P[s.FREE]
        s.Kc, s.theta = None, None

    def nid(s, i, j):
        return i*(C.NY+1) + j

    def omega(s, z):
        K = np.zeros((s.NDOF, s.NDOF))
        for dof, k, d in s.quad(s.b*np.asarray(z, float)):
            # quad() already returns the Jacobian-weighted Q4 contribution
            # k = B.T @ D @ B * det(J); do not divide out the measure.
            K[np.ix_(dof, dof)] += k
        K = K[np.ix_(s.FREE, s.FREE)]
        return float(s.P @ np.linalg.solve(K, s.P))

    def build(s, order):
        """Build the polynomial stiffness majorant coefficients.

        Returns (Kc, theta), or (None, theta) when theta >= 1. The analytical
        majorant relies on positive det(J), D PSD, positive quadrature weights,
        affine det(J), and a degree-2 numerator. Interpolation residual checks
        are numerical diagnostics, not exact proofs.
        """
        if order < 1:
            raise ValueError("order must be >= 1")
        # Build N(z)=(d(z)B(z)).T D (d(z)B(z)) directly.
        # For these geometry families dB is affine in z, so three evaluations
        # determine its two directional coefficients without six-point
        # interpolation of the quadratic numerator.
        Q0 = s.quad(np.zeros(2), include_factor=True)
        Qx = s.quad(s.b*np.array([1.0, 0.0]), include_factor=True)
        Qy = s.quad(s.b*np.array([0.0, 1.0]), include_factor=True)
        rng = np.random.default_rng(0)
        Kc, theta = {}, 0.0
        for qi in range(len(s.ELQ)):
            dof = Q0[qi][0]
            d0 = float(Q0[qi][2])
            assert d0 > 0, "d0 <= 0"
            dx, dy = float(Qx[qi][2]), float(Qy[qi][2])
            # All implemented families have determinant independent of z0
            # and affine in z1. Check the first structural identity.
            assert abs(dx-d0) <= 1e-11*max(1.0, abs(d0)), "det depends on z0"
            alpha = np.array([0.0, (dy-d0)/d0])
            th_q = float(np.abs(alpha).sum())
            theta = max(theta, th_q)

            F0 = Q0[qi][3]
            F1 = Qx[qi][3] - F0
            F2 = Qy[qi][3] - F0
            Ncoeff = {
                (0,0): F0.T @ D @ F0,
                (1,0): F0.T @ D @ F1 + F1.T @ D @ F0,
                (0,1): F0.T @ D @ F2 + F2.T @ D @ F0,
                (2,0): F1.T @ D @ F1,
                (1,1): F1.T @ D @ F2 + F2.T @ D @ F1,
                (0,2): F2.T @ D @ F2,
            }

            if th_q >= 1:
                continue
            for z in rng.uniform(-1, 1, (4,2)):
                factor = F0 + z[0]*F1 + z[1]*F2
                Ndirect = factor.T @ D @ factor
                _, kq, dq = s.quad(s.b*z)[qi]
                assert np.abs(Ndirect-kq*dq).max() <= 1e-8*max(
                    1.0, np.abs(kq*dq).max()
                ), "direct dB numerator identity failed"

            series = {(0,0): th_q**order/(1-th_q)}
            term = {(0,0): 1.0}
            for _ in range(order):
                for m,c in term.items():
                    series[m] = series.get(m, 0.0) + c
                nxt = {}
                for (a,b),c in term.items():
                    nxt[(a+1,b)] = nxt.get((a+1,b), 0.0) - c*alpha[0]
                    nxt[(a,b+1)] = nxt.get((a,b+1), 0.0) - c*alpha[1]
                term = nxt
            for (na, nb), Na in Ncoeff.items():
                for (c1,c2), pc in series.items():
                    m = (na+c1, nb+c2)
                    Kc.setdefault(m, np.zeros((s.NDOF, s.NDOF)))
                    Kc[m][np.ix_(dof,dof)] += Na*pc/d0
        s.theta = theta
        if theta >= 1:
            s.Kc = None
            return None, theta
        s.Kc = {m: M[np.ix_(s.FREE,s.FREE)] for m,M in Kc.items()}
        s.keys = sorted(s.Kc)
        s.kcoeff = np.array([s.Kc[m] for m in s.keys])
        s.p = s.P
        return s.Kc, theta

    def exact_stiffness(s, z):
        K = np.zeros((s.NDOF, s.NDOF))
        for dof, k, _ in s.quad(s.b*np.asarray(z, float)):
            K[np.ix_(dof, dof)] += k
        return K[np.ix_(s.FREE, s.FREE)]

    def Ks(s, z):
        mon = np.array([z[0]**a*z[1]**b for a,b in s.keys])
        return np.tensordot(mon, s.kcoeff, axes=1)


class PropF(Prob):
    def __init__(s,NX,b,fam):
        if fam not in FAM:
            raise ValueError(f"unknown Family B geometry: {fam}")
        super().__init__(NX,b)
        s.family_name = fam
        s.fam = FAM[fam]
    def quad(s,mu, include_factor=False):
        NX=s.NX; X=np.zeros((s.NDOF//2,2))
        for i in range(NX+1):
            t=i/NX
            for j in range(C.NY+1): X[s.nid(i,j)]=s.fam(mu,t,j/C.NY-.5)
        out=[]
        for (i,j,xi,et) in s.ELQ:
            n=[s.nid(i,j),s.nid(i+1,j),s.nid(i+1,j+1),s.nid(i,j+1)]; dof=[d for a in n for d in(2*a,2*a+1)]
            dN=.25*np.array([[-(1-et),1-et,1+et,-(1+et)],[-(1-xi),-(1+xi),1+xi,1-xi]])
            J=dN@X[n]; d=np.linalg.det(J); assert d>0,"inverted"
            G=np.linalg.solve(J,dN); B=np.zeros((3,8)); B[0,0::2]=G[0];B[1,1::2]=G[1];B[2,0::2]=G[1];B[2,1::2]=G[0]
            item=(dof,B.T@D@B*d,d)
            if include_factor:
                item = item + (d*B,)
            out.append(item)
        return out


def taylor_vector(model, degree):
    """Total-degree Taylor polynomial of K_s(z)^(-1) p at z=0.

    This is only a trial vector; no Taylor remainder claim is needed.
    """
    if degree < 0:
        raise ValueError("Taylor degree must be nonnegative")
    coeff = {key: matrix for key, matrix in zip(model.keys, model.kcoeff)}
    K0 = coeff.get((0, 0))
    if K0 is None:
        raise ValueError("constant stiffness coefficient is missing")
    vectors = {(0, 0): np.linalg.solve(K0, model.p)}
    residual = float(np.linalg.norm(K0 @ vectors[(0, 0)] - model.p))
    for total in range(1, degree + 1):
        for ax in range(total + 1):
            gamma = (ax, total - ax)
            rhs = np.zeros_like(model.p)
            for alpha, Ka in coeff.items():
                if alpha == (0, 0):
                    continue
                beta = (gamma[0] - alpha[0], gamma[1] - alpha[1])
                if beta[0] >= 0 and beta[1] >= 0 and beta in vectors:
                    rhs += Ka @ vectors[beta]
            vectors[gamma] = -np.linalg.solve(K0, rhs)
            check = K0 @ vectors[gamma] + rhs
            residual = max(residual, float(np.linalg.norm(check)))
    basis = _ffd.monomials_u(degree)
    Y = np.vstack([vectors[monomial] for monomial in basis])
    return basis, Y, residual

def sobol_vector(model, degree, sample_power=7, validation_power=6, seed=20261225,
                 fit_center=None, fit_scale=0.35):
    """Fit K_s(z)^(-1)p by minimizing sampled stiffness-energy error.

    The normal equations minimize sum_j (u_m(z_j)-u*(z_j))^T
    K_s(z_j) (u_m(z_j)-u*(z_j)). Since K_s(z_j)u*(z_j)=p,
    the right-hand side uses p directly. The polynomial remains a trial
    vector; its fit error affects tightness, not validity of the SOS bound.
    """
    if degree < 0 or sample_power < 1 or validation_power < 1:
        raise ValueError("degree and Sobol powers must be nonnegative/positive")
    basis = _ffd.monomials_u(degree)
    sampler = qmc.Sobol(d=2, scramble=True, seed=seed)
    points = 2.0 * sampler.random_base2(m=sample_power) - 1.0
    n, nb = len(model.p), len(basis)
    if fit_scale <= 0:
        raise ValueError("Sobol fit scale must be positive")
    if fit_center is None:
        weights = np.ones(len(points))
    else:
        center = np.asarray(fit_center, dtype=float)
        if center.shape != (2,) or np.any(np.abs(center) > 1):
            raise ValueError("Sobol fit center must lie in [-1,1]^2")
        distance2 = np.sum((points - center) ** 2, axis=1)
        weights = np.exp(-0.5 * distance2 / (fit_scale ** 2))
        weights *= len(weights) / np.sum(weights)
    normal = np.zeros((nb * n, nb * n))
    rhs = np.zeros(nb * n)
    for z, weight in zip(points, weights):
        v = np.array([z[0]**a * z[1]**b for a, b in basis])
        K = model.Ks(z)
        normal += weight * np.kron(np.outer(v, v), K)
        rhs += weight * np.kron(v, model.p)
    normal = (normal + normal.T) / 2
    Y = np.linalg.solve(normal, rhs).reshape(nb, n)
    validation_sampler = qmc.Sobol(d=2, scramble=True, seed=seed + 1)
    validation = 2.0 * validation_sampler.random_base2(m=validation_power) - 1.0
    error_energy, reference_energy = 0.0, 0.0
    for z in validation:
        K = model.Ks(z)
        u_exact = np.linalg.solve(K, model.p)
        v = np.array([z[0]**a * z[1]**b for a, b in basis])
        delta = Y.T @ v - u_exact
        error_energy += float(delta @ K @ delta)
        reference_energy += float(model.p @ u_exact)
    relative_error = float(np.sqrt(max(error_energy, 0.0) / max(reference_energy, 1e-300)))
    return basis, Y, relative_error



def interval_compliance(model, z, dps=40):
    """Enclose p.T K(z)^(-1) p using outward-rounded interval arithmetic.

    Geometry, Gauss points, constitutive constants, Jacobians, element
    stiffnesses, assembly, and the linear solve are all evaluated as mpmath
    intervals. The input parameter point is interpreted as its exact decimal
    value. This certifies a pointwise compliance upper bound, not a box-wide
    maximum or continuum-mesh limit.
    """
    iv = mp.iv
    old_dps = iv.dps
    iv.dps = int(dps)
    try:
        def rational(value):
            from fractions import Fraction
            f = Fraction(str(value))
            return iv.mpf(f.numerator) / f.denominator

        nx, ny = model.NX, C.NY
        z0, z1 = (rational(v) for v in z)
        b0, b1 = (rational(v) for v in model.b)
        mu0, mu1 = b0*z0, b1*z1
        ndof = model.NDOF
        free = list(range(2*(ny+1), ndof))
        nfree = len(free)
        K = iv.matrix(nfree, nfree)
        coords = []
        for i in range(nx+1):
            t = rational(i) / nx
            for j in range(ny+1):
                e = rational(j) / ny - rational("0.5")
                st = iv.sin(iv.pi*t)
                if model.family_name == "camber+thick":
                    y = e*rational(H)*(1 + mu1*(1-2*t)) + mu0*st
                elif model.family_name == "camber+camber2":
                    y = e*rational(H) + mu0*st + mu1*iv.sin(2*iv.pi*t)
                elif model.family_name == "camber+thick2":
                    y = e*rational(H)*(1 + mu1*st) + mu0*st
                else:
                    raise ValueError(
                        f"interval compliance is not implemented for {model.family_name!r}"
                    )
                coords.append((rational(L)*t, y))

        gauss = 1 / iv.sqrt(3)
        zero = rational(0)
        Dm = (
            (rational(100)/91, rational(30)/91, zero),
            (rational(30)/91, rational(100)/91, zero),
            (zero, zero, rational(35)/91),
        )
        for i in range(nx):
            for j in range(ny):
                nodes = (i*(ny+1)+j, (i+1)*(ny+1)+j,
                         (i+1)*(ny+1)+j+1, i*(ny+1)+j+1)
                dofs = [d for node in nodes for d in (2*node, 2*node+1)]
                X = iv.matrix([[coords[node][0], coords[node][1]] for node in nodes])
                for xi in (-gauss, gauss):
                    for eta in (-gauss, gauss):
                        dN = iv.matrix([
                            [-(1-eta)/4, (1-eta)/4, (1+eta)/4, -(1+eta)/4],
                            [-(1-xi)/4, -(1+xi)/4, (1+xi)/4, (1-xi)/4],
                        ])
                        J = dN * X
                        det = J[0,0]*J[1,1] - J[0,1]*J[1,0]
                        if not det.a > 0:
                            raise ArithmeticError("Jacobian interval is not strictly positive")
                        invJ = iv.matrix([
                            [J[1,1]/det, -J[0,1]/det],
                            [-J[1,0]/det, J[0,0]/det],
                        ])
                        G = invJ*dN
                        B = iv.matrix(3, 8)
                        for a in range(4):
                            B[0,2*a] = G[0,a]
                            B[1,2*a+1] = G[1,a]
                            B[2,2*a] = G[1,a]
                            B[2,2*a+1] = G[0,a]
                        DB = iv.matrix(3, 8)
                        for a in range(3):
                            for col in range(8):
                                DB[a,col] = sum(
                                    (Dm[a][k]*B[k,col] for k in range(3)), zero
                                )
                        for a in range(8):
                            ga_dof = dofs[a]
                            if ga_dof not in free:
                                continue
                            ia = free.index(ga_dof)
                            for col in range(8):
                                gc_dof = dofs[col]
                                if gc_dof in free:
                                    ic = free.index(gc_dof)
                                    kval = sum(
                                        (B[k,a]*DB[k,col] for k in range(3)), zero
                                    ) * det
                                    K[ia,ic] += kval

        load_dof = 2*(nx*(ny+1)+ny//2)+1
        p = iv.matrix([zero for _ in range(nfree)])
        p[free.index(load_dof)] = rational(-1)
        lu, pivots = iv.LU_decomp(K)
        for k in range(nfree):
            pivot = lu[k,k]
            if not (pivot.a > 0 or pivot.b < 0):
                raise ArithmeticError(f"interval LU pivot {k} contains zero")
        u = iv.lu_solve(K, p)
        value = sum((p[k]*u[k] for k in range(nfree)), zero)
        if not (value.a > 0 and mp.isfinite(value.a) and mp.isfinite(value.b)):
            raise ArithmeticError("compliance interval is not finite and positive")
        return value
    finally:
        iv.dps = old_dps

def grid_minimum(model, grid_n=41):
    grid = np.linspace(-1.0, 1.0, grid_n)
    best = (float("inf"), None)
    for x in grid:
        for y in grid:
            value = model.omega((x, y))
            if value < best[0]:
                best = (value, (float(x), float(y)))
    return best


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", default="camber+thick",
                        choices=sorted(FAM))
    parser.add_argument("--meshes", nargs="+", default=["4x2", "8x2", "16x2"])
    parser.add_argument("--box", nargs=2, type=float, default=(1.5, 0.3))
    parser.add_argument("--order", type=int, default=3)
    parser.add_argument("--grid-n", type=int, default=41)
    parser.add_argument("--degree", type=int, default=1)
    parser.add_argument("--vector-method", choices=("grid", "taylor", "sobol"), default="grid")
    parser.add_argument("--m-values", nargs="+", type=int, default=[0, 1, 2, 3])
    parser.add_argument("--sobol-power", type=int, default=7)
    parser.add_argument("--validation-power", type=int, default=6)
    parser.add_argument("--sobol-center", nargs=2, type=float, default=None,
                        help="optional Gaussian-weight center in normalized z coordinates")
    parser.add_argument("--sobol-scale", type=float, default=0.35,
                        help="Gaussian weighting length scale when --sobol-center is set")
    parser.add_argument("--seed", type=int, default=20261225)
    parser.add_argument("--skip-sos", action="store_true")
    parser.add_argument("--exact-gram", action="store_true",
                        help="discharge the numerical SOS result with exact rational LDL")
    parser.add_argument("--coefficient-error-l1", type=float, default=0.0,
                        help="externally certified l1 coefficient-radius allowance; zero certifies only the represented polynomial")
    parser.add_argument("--interval-upper", action="store_true",
                        help="enclose compliance at the selected feasible grid point")
    args = parser.parse_args()
    for item in args.meshes:
        nx, ny = map(int, item.lower().split("x"))
        C.NY = ny
        model = PropF(nx, tuple(args.box), args.family)
        _, theta = model.build(args.order)
        if theta >= 1:
            print(f"{args.family} {item}: ABSTAIN theta={theta:.9g}")
            continue
        upper, argmin = grid_minimum(model, args.grid_n)
        print(f"{args.family} {item}: theta={theta:.9g} "
              f"grid_UB_candidate={upper:.10f} argmin={argmin}")
        model.grid_upper_candidate = upper
        if args.interval_upper:
            enclosure = interval_compliance(model, argmin)
            print(f"  interval compliance enclosure at feasible point: {enclosure}")
        if not args.skip_sos:
            candidates = ([('grid', args.degree)] if args.vector_method == 'grid'
                          else [(args.vector_method, m) for m in args.m_values])
            for method, degree in candidates:
                if method == 'grid':
                    basis, Y = _ffd.choose_u(model, degree)
                    taylor_residual = None
                elif method == "taylor":
                    basis, Y, taylor_residual = taylor_vector(model, degree)
                else:
                    basis, Y, taylor_residual = sobol_vector(
                        model, degree, args.sobol_power, args.validation_power, args.seed,
                        args.sobol_center, args.sobol_scale
                    )
                interval_data = None
                coefficient_radius = Fraction(0)
                if args.exact_gram:
                    g, coefficient_radius, interval_data = interval_polynomial_g(
                        model, basis, Y, args.order, dps=70
                    )
                else:
                    g = _ffd.polynomial_g(model, basis, Y)
                lower, status, grams = _ffd.sos_lower_bound(g)
                grid = np.linspace(-1.0, 1.0, args.grid_n)
                grid_g_min = min(_ffd.evaluate_poly(g, (x, y)) for x in grid for y in grid)
                vector_part = upper - grid_g_min
                sos_part = grid_g_min - lower
                identity = _ffd.sos_identity_residual(g, lower, grams)
                gram_min = min(float(np.linalg.eigvalsh((G + G.T) / 2).min()) for G in grams)
                print(f"  {method} m={degree} SOS status={status} lower={lower:.10f} candidate_gap={100*(upper-lower)/abs(upper):.6f}%")
                print(f"    sampled gap split: UB-grid_min(g)={vector_part:.8g}; grid_min(g)-SOS={sos_part:.8g}; sum={vector_part+sos_part:.8g}")
                print(f"    SOS identity residual={identity:.3e}; Gram min eigenvalue={gram_min:.3e}")
                if args.exact_gram:
                    external_radius = Fraction(str(args.coefficient_error_l1))
                    total_radius = coefficient_radius + external_radius
                    exact = certify_sos_lower_bound(
                        g, lower, grams, coefficient_error_l1=total_radius,
                    )
                    print("    interval coefficient enclosure: "
                          f"theta_upper={float(interval_data['theta_upper']):.12g}; "
                          f"d0_lower={float(interval_data['d0_lower']):.12g}; "
                          f"coefficients={interval_data['coefficient_count']}; "
                          f"radius_L1={float(coefficient_radius):.3e}")
                    print("    exact rational Gram discharge: "
                          f"lower={exact['certified_lower_float']:.12g}; "
                          f"shift={float(exact['diagonal_shift']):.3e}; "
                          f"identity_L1={float(exact['identity_residual_l1']):.3e}; "
                          f"total_coefficient_error_L1={float(total_radius):.3e}; "
                          f"LDLT={exact['exact_ldlt_positive_definite']}")
                if taylor_residual is not None:
                    metric = "Taylor recurrence residual" if method == "taylor" else "Sobol validation relative energy error"
                    print(f"    {metric}={taylor_residual:.3e}")


if __name__ == "__main__":
    main()
