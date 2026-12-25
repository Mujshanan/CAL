"""Q4 elasticity solves for the multi-parameter tapered-beam FFD model.

All outputs are floating-point diagnostics. This module supplies the physical
compliance objective and feasible design candidates; it does not claim a
box-wide lower bound or an SOS certificate.
"""
from __future__ import annotations

import argparse
import time
import numpy as np
from scipy.linalg import solve


D = np.array([
    [100.0 / 91.0, 30.0 / 91.0, 0.0],
    [30.0 / 91.0, 100.0 / 91.0, 0.0],
    [0.0, 0.0, 35.0 / 91.0],
])
GAUSS = (-1.0 / np.sqrt(3.0), 1.0 / np.sqrt(3.0))


def shape_derivatives(xi: float, eta: float) -> np.ndarray:
    return 0.25 * np.array([
        [-(1-eta), 1-eta, 1+eta, -(1+eta)],
        [-(1-xi), -(1+xi), 1+xi, 1-xi],
    ])


class TaperedBeamFE:
    """Plane-stress cantilever with localized vertical FFD section controls."""

    def __init__(self, nx: int = 8, ny: int = 2, m: int = 4,
                 amplitude: float = 0.20):
        if min(nx, ny, m) < 1 or not 0.0 < amplitude < 1.0:
            raise ValueError("invalid mesh, parameter count, or amplitude")
        self.nx, self.ny, self.m = nx, ny, m
        self.amplitude = float(amplitude)
        self.centers = np.linspace(0.0, 1.0, m + 2)[1:-1]
        self.spacing = 1.0 / (m + 1)
        self.nnodes = (nx + 1) * (ny + 1)
        self.ndof = 2 * self.nnodes
        self.free = np.arange(2 * (ny + 1), self.ndof)
        self.load = np.zeros(len(self.free))
        right_mid = nx * (ny + 1) + ny // 2
        self.load[np.where(self.free == 2 * right_mid + 1)[0][0]] = -1.0
        self.elements = []
        for i in range(nx):
            for j in range(ny):
                nodes = (
                    i * (ny + 1) + j,
                    (i + 1) * (ny + 1) + j,
                    (i + 1) * (ny + 1) + j + 1,
                    i * (ny + 1) + j + 1,
                )
                dofs = np.array([d for n in nodes for d in (2*n, 2*n+1)])
                self.elements.append((nodes, dofs))

    def phi(self, t: float) -> np.ndarray:
        return np.maximum(0.0, 1.0 - np.abs(t - self.centers) / self.spacing)

    def coordinates(self, z) -> np.ndarray:
        z = np.asarray(z, dtype=float)
        if z.shape != (self.m,) or np.any(np.abs(z) > 1.0):
            raise ValueError("z must lie in [-1,1]^m")
        X = np.zeros((self.nnodes, 2))
        for i in range(self.nx + 1):
            t = i / self.nx
            h0 = 1.4 - 0.6 * t
            height = h0 * (1.0 + self.amplitude * (self.phi(t) @ z))
            for j in range(self.ny + 1):
                eta = j / self.ny - 0.5
                X[i * (self.ny + 1) + j] = (8.0 * t, eta * height)
        return X

    def stiffness(self, z) -> np.ndarray:
        X = self.coordinates(z)
        K = np.zeros((self.ndof, self.ndof))
        for nodes, dofs in self.elements:
            Xe = X[list(nodes)]
            Ke = np.zeros((8, 8))
            for xi in GAUSS:
                for eta in GAUSS:
                    dN = shape_derivatives(xi, eta)
                    J = dN @ Xe
                    det = float(np.linalg.det(J))
                    if not np.isfinite(det) or det <= 0:
                        raise ArithmeticError("non-positive Q4 Jacobian")
                    grad = np.linalg.solve(J, dN)
                    B = np.zeros((3, 8))
                    B[0, 0::2] = grad[0]
                    B[1, 1::2] = grad[1]
                    B[2, 0::2] = grad[1]
                    B[2, 1::2] = grad[0]
                    Ke += B.T @ D @ B * det
            K[np.ix_(dofs, dofs)] += Ke
        return K[np.ix_(self.free, self.free)]

    def compliance(self, z) -> float:
        K = self.stiffness(z)
        u = solve(K, self.load, assume_a="pos", check_finite=True)
        value = float(self.load @ u)
        if not np.isfinite(value) or value <= 0:
            raise ArithmeticError("non-positive or non-finite compliance")
        return value

    def sobol_candidates(self, power: int = 8, seed: int = 20261225):
        """Return the best sampled feasible point; not a global optimum proof."""
        from scipy.stats import qmc
        sampler = qmc.Sobol(d=self.m, scramble=True, seed=seed)
        points = 2.0 * sampler.random_base2(m=power) - 1.0
        points = np.vstack([np.zeros(self.m), points])
        values = np.array([self.compliance(z) for z in points])
        index = int(np.argmin(values))
        return points[index], float(values[index]), len(points)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meshes", nargs="+", type=int, default=[4, 8, 16])
    parser.add_argument("--parameters", nargs="+", type=int, default=[4])
    parser.add_argument("--ny", type=int, default=2)
    parser.add_argument("--sobol-power", type=int, default=8)
    parser.add_argument("--seed", type=int, default=20261225)
    args = parser.parse_args()
    print("FLOATING_POINT_FE_CANDIDATE_SEARCH_ONLY")
    print("m,nx,ny,samples,best_feasible_compliance,z,seconds")
    for m in args.parameters:
        for nx in args.meshes:
            start = time.perf_counter()
            model = TaperedBeamFE(nx, args.ny, m)
            z, value, count = model.sobol_candidates(args.sobol_power, args.seed)
            elapsed = time.perf_counter() - start
            print(f"{m},{nx},{args.ny},{count},{value:.12g},"
                  f"{np.array2string(z, precision=5, separator=',')},{elapsed:.6f}")
    print("GLOBAL_LOWER_BOUND=NOT_COMPUTED; CERTIFIED_GAP=NOT_CLAIMED")


if __name__ == "__main__":
    main()
