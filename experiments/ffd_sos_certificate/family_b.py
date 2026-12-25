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
import ffd_sos as _ffd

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
        V = np.array([[z[0]**a*z[1]**b for a,b in BASIS2] for z in NODES2], float)
        Vi = np.linalg.inv(V)
        Q = [s.quad(s.b*np.array(z, float)) for z in NODES2]
        rng = np.random.default_rng(0)
        Kc, theta = {}, 0.0
        for qi in range(len(s.ELQ)):
            dof = Q[0][qi][0]
            Ns = [Q[k][qi][1]*Q[k][qi][2] for k in range(6)]
            ds = np.array([Q[k][qi][2] for k in range(6)])
            Nc = [sum(Vi[a,k]*Ns[k] for k in range(6)) for a in range(6)]
            dc = Vi @ ds
            assert dc[0] > 0, "d0 <= 0"
            assert abs(dc[3])+abs(dc[4])+abs(dc[5]) <= 1e-9*abs(dc[0]), "det not affine"
            alpha = dc[1:3]/dc[0]
            th_q = float(np.abs(alpha).sum())
            theta = max(theta, th_q)
            if th_q >= 1:
                continue
            for z in rng.uniform(-1, 1, (4,2)):          # numerator identity
                Nint = sum(Nc[a]*z[0]**BASIS2[a][0]*z[1]**BASIS2[a][1] for a in range(6))
                _, kq, dq = s.quad(s.b*z)[qi]
                assert np.abs(Nint-kq*dq).max() <= 1e-8*max(1.0, np.abs(kq*dq).max()), \
                    "numerator not quadratic"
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
            for a, Na in enumerate(Nc):
                for (c1,c2), pc in series.items():
                    m = (BASIS2[a][0]+c1, BASIS2[a][1]+c2)
                    Kc.setdefault(m, np.zeros((s.NDOF, s.NDOF)))
                    Kc[m][np.ix_(dof,dof)] += Na*pc/dc[0]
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
    def __init__(s,NX,b,fam): super().__init__(NX,b); s.fam=FAM[fam]
    def quad(s,mu):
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
            out.append((dof,B.T@D@B*d,d))
        return out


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
    parser.add_argument("--skip-sos", action="store_true")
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
        if not args.skip_sos:
            basis, Y = _ffd.choose_u(model, args.degree)
            g = _ffd.polynomial_g(model, basis, Y)
            lower, status, grams = _ffd.sos_lower_bound(g)
            grid = np.linspace(-1.0, 1.0, args.grid_n)
            grid_g_min = min(
                _ffd.evaluate_poly(g, (x, y)) for x in grid for y in grid
            )
            total = upper - lower
            vector_part = upper - grid_g_min
            sos_part = grid_g_min - lower
            identity = _ffd.sos_identity_residual(g, lower, grams)
            print(f"  SOS status={status} lower={lower:.10f} "
                  f"candidate_gap={100*total/abs(upper):.6f}%")
            print(f"  sampled gap split: UB-grid_min(g)={vector_part:.8g}; "
                  f"grid_min(g)-SOS={sos_part:.8g}; "
                  f"sum={vector_part+sos_part:.8g}")
            print(f"  SOS identity residual={identity:.3e}; "
                  f"Gram min eigenvalue={min(np.linalg.eigvalsh((G+G.T)/2).min() for G in grams):.3e}")


if __name__ == "__main__":
    main()
