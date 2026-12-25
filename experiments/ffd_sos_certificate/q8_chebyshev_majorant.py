"""Rigorous rational-interval Chebyshev reciprocal majorants for Q8 polynomials."""
from fractions import Fraction as F
from math import isqrt
from q8_exact_quadrature import Q15, enclose_q15


def _iv(a, b=None):
    a = F(a); b = a if b is None else F(b)
    if a > b: raise ValueError("reversed interval")
    return a, b


def _iadd(a, b): return a[0]+b[0], a[1]+b[1]
def _ineg(a): return -a[1], -a[0]
def _isub(a, b): return _iadd(a, _ineg(b))


def _imul(a, b):
    v = (a[0]*b[0], a[0]*b[1], a[1]*b[0], a[1]*b[1])
    return min(v), max(v)


def _idiv_pos(a, b):
    if b[0] <= 0: raise ValueError("denominator interval must be positive")
    return _imul(a, (1/b[1], 1/b[0]))


def sqrt_interval(value, decimal_places=30):
    value = F(value)
    if value < 0 or decimal_places < 1:
        raise ValueError("invalid square-root input or precision")
    if value == 0: return _iv(0)
    scale = 10**decimal_places
    n = isqrt(value.numerator*scale*scale//value.denominator)
    lo, hi = F(n, scale), F(n+1, scale)
    assert lo*lo <= value <= hi*hi
    return lo, hi


def _padd(a, b):
    out = dict(a)
    for e, c in b.items():
        out[e] = _iadd(out.get(e, _iv(0)), c)
        if out[e] == (0, 0): del out[e]
    return out


def _pscale(a, c):
    c = c if isinstance(c, tuple) else _iv(c)
    return {e: _imul(v, c) for e, v in a.items()
            if _imul(v, c) != (0, 0)}


def _pmul(a, b):
    out = {}
    for ea, ca in a.items():
        for eb, cb in b.items():
            e = tuple(x+y for x, y in zip(ea, eb))
            out[e] = _iadd(out.get(e, _iv(0)), _imul(ca, cb))
    return {e: c for e, c in out.items() if c != (0, 0)}


def _constant(dim, value):
    return {(0,)*dim: _iv(value)}


def _enclose_poly(poly, decimal_places):
    return {e: enclose_q15(c, decimal_places) for e, c in poly.items()}


def affine_theta_bound(t_poly, decimal_places=24):
    """Exact rational upper bound for |affine t(y)| on the unit cube."""
    total = F(0)
    for alpha, c in t_poly.items():
        if sum(alpha) > 1: raise ValueError("t must be affine")
        if not any(alpha): continue
        lo, hi = enclose_q15(c, decimal_places)
        total += max(abs(lo), abs(hi))
    if total >= 1:
        raise ValueError(f"cannot prove |t|<1: theta={total}")
    return total


def q15_affine_ratio(det_poly):
    """Exact t=det(J)/det(J at y=0)-1 and its positive reference determinant."""
    zero = (0,)*len(next(iter(det_poly)))
    det0 = det_poly.get(zero)
    if det0 is None or det0.sign() <= 0:
        raise ValueError("reference determinant is not positive")
    t = {}
    for alpha, c in det_poly.items():
        value = c/det0 - (Q15.coerce(1) if alpha == zero else Q15())
        if value != Q15(): t[alpha] = value
    return t, det0


def det0_inverse_interval(det0, decimal_places=24):
    lo, hi = enclose_q15(det0, decimal_places)
    if lo <= 0: raise ValueError("reference determinant enclosure not positive")
    return F(1, 1)/hi, F(1, 1)/lo


def chebyshev_reciprocal_interval_polynomial(t_poly, theta, order=5,
                                             decimal_places=30):
    """Interval coefficients enclosing the Chebyshev upper majorant P_s(t)."""
    theta = F(theta)
    if not 0 <= theta < 1 or order < 1:
        raise ValueError("require 0<=theta<1 and order>=1")
    dim = len(next(iter(t_poly)))
    if theta == 0: return _constant(dim, 1), F(0)
    root = sqrt_interval(1-theta*theta, decimal_places)
    A = _idiv_pos(_iv(1), root)
    q = _idiv_pos(_iv(theta), _iadd(_iv(1), root))
    t = _enclose_poly(t_poly, decimal_places)
    x = _pscale(t, _idiv_pos(_iv(1), _iv(theta)))
    t0, t1 = _constant(dim, 1), x
    series = dict(t0)
    qk = _iv(1)
    for k in range(1, order):
        qk = _imul(qk, q)
        signed = qk if k % 2 == 0 else _ineg(qk)
        series = _padd(series, _pscale(t1, _imul(_iv(2), signed)))
        t0, t1 = t1, _padd(_pscale(_pmul(x, t1), 2),
                            _pscale(t0, -1))
    qtail = _iv(1)
    for _ in range(order): qtail = _imul(qtail, q)
    tail = _idiv_pos(_imul(_imul(_iv(2), A), qtail),
                     _isub(_iv(1), q))
    result = _pscale(series, A)
    result = _padd(result, {(0,)*dim: tail})
    return result, tail[1]


def coefficient_midpoint_and_error(interval_poly):
    """Midpoint polynomial and rigorous uniform error on [-1,1]^d."""
    midpoint, error = {}, F(0)
    for alpha, (lo, hi) in interval_poly.items():
        mid = (lo+hi)/2
        if mid: midpoint[alpha] = mid
        error += (hi-lo)/2
    return midpoint, error


def polynomial_interval_product(exact_q15_poly, interval_poly,
                                decimal_places=24):
    return _pmul(_enclose_poly(exact_q15_poly, decimal_places), interval_poly)
