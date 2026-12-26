"""4/6/8-parameter tapered-beam geometry and reciprocal-theta preflight.

This deliberately does NOT claim a compliance/SOS certificate. It tests the
geometry prerequisite for extending the current bivariate FFD certificate.
"""
from __future__ import annotations
import argparse
import math
import time
import numpy as np

LENGTH = 8.0


class TaperedBeam:
    """Cantilever-like tapered section: y=eta*H0(t)*(1+a*sum z_j phi_j(t))."""

    def __init__(self, nx: int, ny: int, m: int, amplitude: float = 0.20):
        if min(nx, ny, m) < 1 or not 0 < amplitude < 1:
            raise ValueError("require nx, ny, m > 0 and 0 < amplitude < 1")
        self.nx, self.ny, self.m, self.amplitude = nx, ny, m, amplitude
        self.centers = np.linspace(0.0, 1.0, m + 2)[1:-1]
        self.spacing = 1.0 / (m + 1)
        g = 1.0 / math.sqrt(3.0)
        self.qdata = [
            (xi, eta, 0.25*np.array([
                [-(1-eta), 1-eta, 1+eta, -(1+eta)],
                [-(1-xi), -(1+xi), 1+xi, 1-xi],
            ]))
            for xi in (-g, g) for eta in (-g, g)
        ]

    def phi(self, t):
        return np.maximum(0.0, 1.0 - np.abs(t-self.centers)/self.spacing)

    def coordinates(self, z):
        z = np.asarray(z, dtype=float)
        if z.shape != (self.m,) or np.any(np.abs(z) > 1):
            raise ValueError("z must be in [-1,1]^m")
        X = np.zeros(((self.nx+1)*(self.ny+1), 2))
        for i in range(self.nx+1):
            t = i/self.nx
            h0 = 1.4 - 0.6*t
            h = h0*(1 + self.amplitude*(self.phi(t) @ z))
            for j in range(self.ny+1):
                X[i*(self.ny+1)+j] = (LENGTH*t, (j/self.ny-0.5)*h)
        return X

    def determinant_affine_data(self):
        """Return (d0, dcoeff) with detJ(z)=d0+dcoeff.z at each Gauss point."""
        zero = np.zeros(self.m)
        X0 = self.coordinates(zero)
        records = []
        for i in range(self.nx):
            for j in range(self.ny):
                nodes = [i*(self.ny+1)+j, (i+1)*(self.ny+1)+j,
                         (i+1)*(self.ny+1)+j+1, i*(self.ny+1)+j+1]
                for _, _, dN in self.qdata:
                    d0 = float(np.linalg.det(dN @ X0[nodes]))
                    dc = np.empty(self.m)
                    for k in range(self.m):
                        ek = np.zeros(self.m); ek[k] = 1.0
                        dc[k] = np.linalg.det(dN @ self.coordinates(ek)[nodes])-d0
                    records.append((d0, dc))
        return records

    def theta_and_det_lower(self):
        records = self.determinant_affine_data()
        theta = max(np.sum(np.abs(dc/d0)) for d0, dc in records)
        det_lower = min(d0-np.sum(np.abs(dc)) for d0, dc in records)
        return float(theta), float(det_lower), len(records)

    def check_affine_identity(self, seed=20261225, samples=20):
        records = self.determinant_affine_data()
        rng = np.random.default_rng(seed)
        for z in rng.uniform(-1, 1, (samples, self.m)):
            X = self.coordinates(z)
            k = 0
            for i in range(self.nx):
                for j in range(self.ny):
                    nodes = [i*(self.ny+1)+j, (i+1)*(self.ny+1)+j,
                             (i+1)*(self.ny+1)+j+1, i*(self.ny+1)+j+1]
                    for _, _, dN in self.qdata:
                        d0, dc = records[k]
                        actual = float(np.linalg.det(dN @ X[nodes]))
                        assert abs(actual-(d0+dc@z)) <= 2e-11*max(1, abs(actual))
                        k += 1


def reciprocal_order(theta, remainder=0.01, max_order=100000):
    """Return a bounded reciprocal-series order or fail closed."""
    if not np.isfinite(theta) or not 0 <= theta < 1:
        raise ValueError("theta must be finite and lie in [0, 1)")
    if not np.isfinite(remainder) or remainder <= 0:
        raise ValueError("remainder target must be finite and strictly positive")
    if type(max_order) is not int or max_order < 1:
        raise ValueError("max_order must be a positive integer")
    s = 1
    while theta**s/(1-theta) > remainder*(1.0 + 1e-12):
        if s >= max_order:
            raise TimeoutError(
                f"reciprocal order target not reached by max_order={max_order}"
            )
        s += 1
    return s

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--meshes", nargs="+", type=int, default=[16, 32, 64, 128])
    ap.add_argument("--parameters", nargs="+", type=int, default=[4, 6, 8])
    ap.add_argument("--ny", type=int, default=2)
    ap.add_argument("--amplitude", type=float, default=0.20)
    args = ap.parse_args()
    print("GEOMETRY_THETA_PREFLIGHT_ONLY")
    print("m,nx,ny,theta,det_lower,nq,order_for_1pct_reciprocal_remainder,seconds")
    for m in args.parameters:
        for nx in args.meshes:
            start = time.perf_counter()
            model = TaperedBeam(nx, args.ny, m, args.amplitude)
            theta, det_lower, nq = model.theta_and_det_lower()
            model.check_affine_identity()
            elapsed = time.perf_counter()-start
            if theta >= 1 or det_lower <= 0:
                raise SystemExit(f"ABSTAIN m={m} nx={nx}: theta={theta}, det_lower={det_lower}")
            print(f"{m},{nx},{args.ny},{theta:.12g},{det_lower:.12g},"
                  f"{nq},{reciprocal_order(theta)},{elapsed:.6f}")
    print("COMPLIANCE_CERTIFICATE=NOT_ATTEMPTED; MULTIVARIATE_SOS=NOT_IMPLEMENTED")


if __name__ == "__main__":
    main()
