"""Exact Q8 quadrature primitives over Q(sqrt(15)).

The 3x3 Gauss rule has abscissae 0, +/-sqrt(15)/5 and rational weights.
This module evaluates Q8 geometry, Jacobians, physical gradients and element
stiffness exactly for rational physical FFD controls. It is an exact point
evaluator, not yet a parameter-polynomial or interval certificate builder.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction as F
from math import isqrt
from math import isqrt


@dataclass(frozen=True)
class Q15:
    """An exact element a + b*sqrt(15), with rational a and b."""
    a: F = F(0)
    b: F = F(0)

    def __post_init__(self):
        object.__setattr__(self, "a", self.a if isinstance(self.a, F) else F(self.a))
        object.__setattr__(self, "b", self.b if isinstance(self.b, F) else F(self.b))

    @staticmethod
    def coerce(value):
        return value if isinstance(value, Q15) else Q15(F(value), F(0))

    def __add__(self, other):
        other = self.coerce(other)
        return Q15(self.a + other.a, self.b + other.b)

    __radd__ = __add__

    def __neg__(self):
        return Q15(-self.a, -self.b)

    def __sub__(self, other):
        return self + (-self.coerce(other))

    def __rsub__(self, other):
        return self.coerce(other) - self

    def __mul__(self, other):
        other = self.coerce(other)
        return Q15(self.a*other.a + 15*self.b*other.b,
                   self.a*other.b + self.b*other.a)

    __rmul__ = __mul__

    def inverse(self):
        denominator = self.a*self.a - 15*self.b*self.b
        if denominator == 0:
            raise ZeroDivisionError("zero element in Q(sqrt(15))")
        return Q15(self.a/denominator, -self.b/denominator)

    def __truediv__(self, other):
        return self * self.coerce(other).inverse()

    def __rtruediv__(self, other):
        return self.coerce(other) / self

    def sign(self):
        """Exact sign in the ordered real embedding sqrt(15)>0."""
        if self.b == 0:
            return (self.a > 0) - (self.a < 0)
        if self.a == 0:
            return (self.b > 0) - (self.b < 0)
        if (self.a > 0 and self.b > 0) or (self.a < 0 and self.b < 0):
            return 1 if self.a > 0 else -1
        comparison = self.a*self.a - 15*self.b*self.b
        if self.a > 0:  # a - |b|sqrt(15)
            return (comparison > 0) - (comparison < 0)
        # -|a| + b*sqrt(15), with b>0
        return -(comparison > 0) + (comparison < 0)

    def __float__(self):
        return float(self.a) + float(self.b)*(15.0**0.5)


def sqrt15_bounds(decimal_places: int = 30):
    """Rational enclosure l < sqrt(15) < u, proved by integer squares."""
    if not isinstance(decimal_places, int) or decimal_places < 1:
        raise ValueError("decimal_places must be a positive integer")
    scale = 10**decimal_places
    numerator = isqrt(15*scale*scale)
    lower, upper = F(numerator, scale), F(numerator+1, scale)
    assert lower*lower < 15 < upper*upper
    return lower, upper


def enclose_q15(value: Q15, decimal_places: int = 30):
    """Rigorous rational interval containing an algebraic Q(sqrt(15)) value."""
    lower_root, upper_root = sqrt15_bounds(decimal_places)
    if value.b >= 0:
        return (value.a + value.b*lower_root,
                value.a + value.b*upper_root)
    return (value.a + value.b*upper_root,
            value.a + value.b*lower_root)


def sqrt15_bounds(decimal_places: int = 30):
    """Rational enclosure l < sqrt(15) < u, proved by integer squares."""
    if not isinstance(decimal_places, int) or decimal_places < 1:
        raise ValueError("decimal_places must be a positive integer")
    scale = 10**decimal_places
    numerator = isqrt(15*scale*scale)
    lower, upper = F(numerator, scale), F(numerator+1, scale)
    assert lower*lower < 15 < upper*upper
    return lower, upper


def enclose_q15(value: Q15, decimal_places: int = 30):
    """Rigorous rational interval containing an algebraic Q(sqrt(15)) value."""
    lower_root, upper_root = sqrt15_bounds(decimal_places)
    if value.b >= 0:
        return (value.a + value.b*lower_root,
                value.a + value.b*upper_root)
    return (value.a + value.b*upper_root,
            value.a + value.b*lower_root)


ZERO = Q15()
ONE = Q15(F(1))
SQRT15 = Q15(F(0), F(1))
GAUSS_POINTS = (-SQRT15/F(5), ZERO, SQRT15/F(5))
GAUSS_WEIGHTS = (F(5, 9), F(8, 9), F(5, 9))
D_EXACT = (
    (F(100, 91), F(30, 91), F(0)),
    (F(30, 91), F(100, 91), F(0)),
    (F(0), F(0), F(35, 91)),
)


def shape_derivatives(xi, eta):
    """Exact Q8 derivative matrix (parametric direction x node)."""
    x, y = Q15.coerce(xi), Q15.coerce(eta)
    dx = (
        F(1, 4)*(1-y)*(2*x+y),
        F(1, 4)*(1-y)*(2*x-y),
        F(1, 4)*(1+y)*(2*x+y),
        F(1, 4)*(1+y)*(2*x-y),
        -x*(1-y),
        F(1, 2)*(1-y*y),
        -x*(1+y),
        -F(1, 2)*(1-y*y),
    )
    dy = (
        F(1, 4)*(1-x)*(x+2*y),
        F(1, 4)*(1+x)*(2*y-x),
        F(1, 4)*(1+x)*(x+2*y),
        F(1, 4)*(1-x)*(2*y-x),
        -F(1, 2)*(1-x*x),
        -(1+x)*y,
        F(1, 2)*(1-x*x),
        -(1-x)*y,
    )
    return (tuple(Q15.coerce(v) for v in dx),
            tuple(Q15.coerce(v) for v in dy))


def exact_coordinates(nx: int, ny: int, m: int, amplitude: F, z):
    """Q8 nodal coordinates for rational controls, in the FE node ordering."""
    if nx < 1 or ny < 1 or m < 2 or nx % (m+1):
        raise ValueError("nx must be divisible by m+1; ny>=1 and m>=2")
    amp = amplitude if isinstance(amplitude, F) else F(amplitude)
    controls = tuple(v if isinstance(v, F) else F(v) for v in z)
    if len(controls) != m or any(v < -1 or v > 1 for v in controls):
        raise ValueError("physical FFD controls must be rational and in [-1,1]")
    nodes = []
    for ix in range(2*nx+1):
        for iy in range(2*ny+1):
            if ix % 2 and iy % 2:
                continue
            t = F(ix, 2*nx)
            eta = F(iy, 2*ny) - F(1, 2)
            h0 = F(7, 5) - F(3, 5)*t
            spacing = F(1, m+1)
            phi = tuple(max(F(0), 1-abs(t-F(j+1, m+1))/spacing)
                        for j in range(m))
            height = h0*(1+amp*sum((p*v for p, v in zip(phi, controls)), F(0)))
            nodes.append((F(8)*t, eta*height))
    return tuple(nodes)


def _det2(matrix):
    return matrix[0][0]*matrix[1][1] - matrix[0][1]*matrix[1][0]


def _matmul(left, right):
    return tuple(tuple(
        sum((left[i][k]*right[k][j] for k in range(len(right))), ZERO)
        for j in range(len(right[0])))
        for i in range(len(left)))


def _transpose(matrix):
    return tuple(tuple(matrix[i][j] for i in range(len(matrix)))
                 for j in range(len(matrix[0])))


def _b_matrix(gradients):
    out = [[ZERO for _ in range(16)] for _ in range(3)]
    for node in range(8):
        gx, gy = gradients[0][node], gradients[1][node]
        out[0][2*node] = gx
        out[1][2*node+1] = gy
        out[2][2*node] = gy
        out[2][2*node+1] = gx
    return tuple(tuple(row) for row in out)


def element_quadrature_data(nx: int, ny: int, m: int, amplitude: F,
                            z, element_x: int, element_y: int):
    """Yield exact (B, detJ, weight) at each of the nine Gauss points."""
    coords = exact_coordinates(nx, ny, m, amplitude, z)
    node_ids = {}
    node_grid = []
    for ix in range(2*nx+1):
        for iy in range(2*ny+1):
            if ix % 2 and iy % 2:
                continue
            node_ids[(ix, iy)] = len(node_grid)
            node_grid.append((ix, iy))
    ix, iy = 2*element_x, 2*element_y
    grid = ((ix, iy), (ix+2, iy), (ix+2, iy+2), (ix, iy+2),
            (ix+1, iy), (ix+2, iy+1), (ix+1, iy+2), (ix, iy+1))
    nodes = tuple(node_ids[p] for p in grid)
    xe = tuple(coords[n] for n in nodes)
    for qx, xi in enumerate(GAUSS_POINTS):
        for qy, eta in enumerate(GAUSS_POINTS):
            dshape = shape_derivatives(xi, eta)
            jac = tuple(tuple(
                sum((dshape[a][n]*xe[n][b] for n in range(8)), ZERO)
                for b in range(2)) for a in range(2))
            det = _det2(jac)
            if det.sign() <= 0:
                raise ArithmeticError("non-positive exact Q8 Jacobian")
            inv = ((jac[1][1]/det, -jac[0][1]/det),
                   (-jac[1][0]/det, jac[0][0]/det))
            gradients = _matmul(inv, dshape)
            B = _b_matrix(gradients)
            weight = GAUSS_WEIGHTS[qx]*GAUSS_WEIGHTS[qy]
            yield B, det, weight, (xi, eta)


def exact_element_stiffness(nx: int, ny: int, m: int, amplitude: F, z,
                            element_x: int, element_y: int):
    """Return the exact 16x16 Q(sqrt(15)) element stiffness matrix."""
    result = [[ZERO for _ in range(16)] for _ in range(16)]
    D = tuple(tuple(Q15.coerce(v) for v in row) for row in D_EXACT)
    for B, det, weight, _point in element_quadrature_data(
            nx, ny, m, amplitude, z, element_x, element_y):
        DB = _matmul(D, B)
        local = _matmul(_transpose(B), DB)
        scale = det*weight
        for i in range(16):
            for j in range(16):
                result[i][j] = result[i][j] + scale*local[i][j]
    return tuple(tuple(row) for row in result)



def enclose_element_stiffness(nx: int, ny: int, m: int, amplitude: F, z,
                             element_x: int, element_y: int,
                             decimal_places: int = 30):
    """Return rational interval entries enclosing the exact element matrix."""
    matrix = exact_element_stiffness(
        nx, ny, m, amplitude, z, element_x, element_y
    )
    return tuple(tuple(enclose_q15(value, decimal_places) for value in row)
                 for row in matrix)
