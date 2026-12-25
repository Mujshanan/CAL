"""Rigorous interval Chebyshev reciprocal majorants for Q8 energy polynomials.

All interval endpoints are Fractions. Algebraic Q(sqrt(15)) inputs are enclosed
before polynomial operations; the final coefficient radii are propagated to a
uniform error bound on the independent-coordinate cube.
"""
from __future__ import annotations

from fractions import Fraction as F
from itertools import product
from math import isqrt

from q8_exact_quadrature import Q15, enclose_q15


def _iv(a, b=None):
    a = F(a)
    b = a if b is None else F(b)
    if a > b:
        raise ValueError("reversed interval")
    return (a, b)


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def _neg(a):
    return (-a[1], -a[0])


def _sub(a, b):
    return _add(a, _neg(b))


def _mul(a, b):
    values = (a[0]*b[0], a[0]*b[1], a[1]*b[0], a[1]*b[1])
    return (min(values), max(values))


def _scale(a, c):
    return _mul(a, _iv(c))


def _div_positive(a, b):
    if b[0] <= 0:
        raise ValueError("denominator interval must be strictly positive")
    return _mul(a, (1/b[1], 1/b[0]))


def sqrt_interval(value, decimal_places=30):
    """Rational enclosure of sqrt(value), using integer-square arithmetic."""
    value = F(value)
    if value < 0 or decimal_places < 1:
        raise ValueError("sqrt input must be nonnegative and precision positive")
    if value == 0:
        return _iv(0)
    scale = 10**decimal_places
    n = isqrt((value.numerator*scale*scale)//value.denominator)
    lo, hi = F(n, scale), F(n+1, scale)
    assert lo*lo <= value <= hi*hi
    return lo, hi


def enclose_algebraic(value: Q15, decimal_places=24):
    return enclose_q15(value, decimal_places)


def _padd(a, b):
    out = dict(a)
    for alpha, value in b.items():
        out[alpha] = _add(out.get(alpha, _iv(0)), value)
        if out[alpha] == (0, 0):
            del out[alpha]
    return out


def _pscale(a, c):
    c = _iv(c) if not isinstance(c, tuple) else c
    out = {alpha: _mul(value, c) for alpha, value in a.items()}
    return {alpha: value for alpha, value in out.items() if value != (0, 0)}


def _pmul(a, b):
    out = {}
    for ea, ca in a.items():
        for eb, cb in b.items():
            alpha = tuple(x+y for x, y in zip(ea, eb))
            out[alpha] = _add(out.get(alpha, _iv(0)), _mul(ca, cb))
    return {alpha: value for alpha, value in out.items() if value != (0, 0)}


def _constant(dim, value):
    return {(0,)*dim: _iv(value)}


def _poly_enclose_q15(poly, decimal_places):
    return {alpha: enclose_algebraic(value, decimal_places)
            for alpha, value in poly.items()}


def affine_theta_bound(t_poly, decimal_places=24):
    """Bound |t(y)| over [-1,1]^d for an affine Q(sqrt(15)) polynomial."""
    total = F(0)
    for alpha, coefficient in t_poly.items():
        if sum(alpha) > 1:
            raise ValueError("reciprocal argument must be affine")
        if not any(alpha):
            continue
        lo, hi = enclose_algebraic(coefficient, decimal_places)
        total += max(abs(lo), abs(hi))
    if total >= 1:
        raise ValueError(f"reciprocal domain not certified: theta bound {total} >= 1")
    return total


def chebyshev_reciprocal_interval_polynomial(t_poly, theta, order=5,
                                             decimal_places=30):
    """Return interval polynomial P with P(y)>=1/(1+t(y)) on the cube.

    The analytic Chebyshev tail is included as a positive constant. Interval
    coefficients enclose every exact coefficient; callers must add the
    coefficient-radius L1 bound before using the midpoint polynomial as an
    upper polynomial.
    """
    theta = F(theta)
    if not 0 <= theta < 1 or order < 1:
        raise ValueError("require 0<=theta<1 and positive truncation order")
    dim = len(next(iter(t_poly)))
    if theta == 0:
        return _constant(dim, F(1)), F(0), F(0)
    root = sqrt_interval(1-theta*theta, decimal_places)
    A = _div_positive(_iv(1), root)
    q = _div_positive(_iv(theta), _add(_iv(1), root))
    t_interval = _poly_enclose_q15(t_poly, decimal_places)
    x_poly = _pscale(t_interval, _div_positive(_iv(1), _iv(theta)))
    T_prev = _constant(dim, F(1))
    T_curr = x_poly
    series = dict(T_prev)
    q_power = _iv(1)
    for k in range(1, order):
        q_power = _mul(q_power, q)
        signed = q_power if k % 2 == 0 else _neg(q_power)
        series = _padd(series, _pscale(T_curr, _scale(signed, 2)))
        T_next = _padd(_pscale(_pmul(x_poly, T_curr), 2),
                       _pscale(T_prev, -1))
        T_prev, T_curr = T_curr, T_next
    q_to_order = _iv(1)
    for _ in range(order):
        q_to_order = _mul(q_to_order, q)
    tail = _div_positive(_scale(_mul(A, q_to_order), 2),
                         _sub(_iv(1), q))
    result = _pscale(series, A)
    result = _padd(result, {(0,)*dim: tail})
    return result, tail[1], theta


def coefficient_midpoint_and_error(interval_poly):
    """Return rational midpoint polynomial and cube-uniform L1 coefficient error."""
    midpoint = {}
    error = F(0)
    for alpha, (lo, hi) in interval_poly.items():
        mid = (lo+hi)/2
        radius = (hi-lo)/2
        if mid:
            midpoint[alpha] = mid
        error += radius
    return midpoint, error


def polynomial_interval_product(exact_q15_poly, interval_poly,
                                decimal_places=24):
    """Multiply an algebraic exact polynomial by an interval polynomial."""
    return _pmul(_poly_enclose_q15(exact_q15_poly, decimal_places),
                 interval_poly)


def interval_polynomial_sum(items):
    out = {}
    for poly in items:
        out = _padd(out, poly)
    return out


def q15_affine_ratio(det_poly):
    """Return exact t=det/det(0)-1 as Q(sqrt(15)) polynomial."""
    zero = (0,)*len(next(iter(det_poly)))
    det0 = det_poly.get(zero)
    if det0 is None or det0.sign() <= 0:
        raise ValueError("positive constant reference determinant required")
    out = {}
    for alpha, coefficient in det_poly.items():
        value = coefficient/det0
        if alpha == zero:
            value = value-Q15.coerce(1)
        if value != Q15():
            out[alpha] = value
    return out, det0


def det0_inverse_interval(det0, decimal_places=24):
    lo, hi = enclose_algebraic(det0, decimal_places)
    if lo <= 0:
        raise ValueError("reference determinant interval is not positive")
    return (1/hi, 1/lo)


def chebyshev_majorant_diagnostic(t_poly, order=5, decimal_places=30):
    theta = affine_theta_bound(t_poly, min(decimal_places, 24))
    p, tail_upper, _ = chebyshev_reciprocal_interval_polynomial(
        t_poly, theta, order, decimal_places
    )
    midpoint, error = coefficient_midpoint_and_error(p)
    return {
        "theta_upper": str(theta),
        "order": order,
        "polynomial_coefficient_count": len(p),
        "coefficient_l1_error_on_cube": str(error),
        "tail_upper": str(tail_upper),
        "midpoint_polynomial": {
            ",".join(map(str, alpha)): str(value)
            for alpha, value in midpoint.items()
        },
    }
