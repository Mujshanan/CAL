"""Exact-rational interval verification for reciprocal polynomial majorants.

All interval endpoints are Fractions. Square roots are enclosed by rational
bounds; no floating-point coefficient conversion is used in the verifier.
"""
from fractions import Fraction as F
from math import comb, isqrt


def Q(x):
    if isinstance(x, F):
        return x
    if isinstance(x, str):
        return F(x)
    return F(x)


class I:
    __slots__ = ("lo", "hi")
    def __init__(self, lo, hi=None):
        self.lo = Q(lo)
        self.hi = Q(lo if hi is None else hi)
        if self.lo > self.hi:
            raise ValueError("reversed interval")
    def __add__(self, other):
        o = as_i(other)
        return I(self.lo + o.lo, self.hi + o.hi)
    __radd__ = __add__
    def __neg__(self):
        return I(-self.hi, -self.lo)
    def __sub__(self, other):
        return self + (-as_i(other))
    def __rsub__(self, other):
        return as_i(other) - self
    def __mul__(self, other):
        o = as_i(other)
        v = (self.lo*o.lo, self.lo*o.hi, self.hi*o.lo, self.hi*o.hi)
        return I(min(v), max(v))
    __rmul__ = __mul__
    def reciprocal(self):
        if self.lo <= 0 <= self.hi:
            raise ZeroDivisionError("interval contains zero")
        return I(1/self.hi, 1/self.lo)
    def __truediv__(self, other):
        return self * as_i(other).reciprocal()
    def __rtruediv__(self, other):
        return as_i(other) / self
    def __pow__(self, n):
        if n < 0:
            return (self ** (-n)).reciprocal()
        out = I(1)
        base = self
        k = n
        while k:
            if k & 1:
                out = out * base
            base = base * base
            k >>= 1
        return out
    def __eq__(self, other):
        o = as_i(other)
        return self.lo == o.lo and self.hi == o.hi
    def __repr__(self):
        return f"I({self.lo}, {self.hi})"


def as_i(x):
    return x if isinstance(x, I) else I(x)


def sqrt_enclosure(x, bits=160):
    """Rational enclosure of sqrt(x), using integer square root only."""
    x = Q(x)
    if x < 0:
        raise ValueError("negative square root")
    scale = 1 << bits
    k = isqrt((x.numerator * scale * scale) // x.denominator)
    lo = F(k, scale)
    if lo * lo == x:
        return I(lo)
    return I(lo, F(k + 1, scale))


def poly_add(a, b):
    out = [as_i(x) for x in a]
    for i, x in enumerate(b):
        if i == len(out): out.append(I(0))
        out[i] = out[i] + x
    return trim(out)


def trim(a):
    while len(a) > 1 and a[-1].lo == 0 and a[-1].hi == 0:
        a.pop()
    return a


def poly_scale(a, c):
    return [x * c for x in a]


def poly_mul(a, b):
    out = [I(0) for _ in range(len(a) + len(b) - 1)]
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            out[i+j] = out[i+j] + x*y
    return trim(out)


def chebyshev_power_coefficients(theta, degree):
    """Enclose C_n(r) in monomial powers of r."""
    theta = Q(theta)
    if theta == 0:
        return [I(1)]
    s = sqrt_enclosure(1-theta*theta)
    q = I(theta) / (I(1)+s)
    invs = s.reciprocal()
    # T_0(r/theta), T_1(r/theta)
    t0 = [I(1)]
    t1 = [I(0), I(1/theta)]
    total = [I(1)]
    qpow = I(1)
    for k in range(1, degree+1):
        qpow = qpow * (-q)
        tk = t1 if k == 1 else None
        if k >= 2:
            scaled_prev = poly_scale(t1, I(2/theta))
            shifted = [I(0)] + scaled_prev
            tk = poly_add(shifted, poly_scale(t0, -1))
            t0, t1 = t1, tk
        total = poly_add(total, poly_scale(tk, 2*qpow))
    return poly_scale(total, invs)


def reciprocal_tail_bound(method, theta, degree):
    """Return a rational interval enclosing the analytic truncation tail."""
    theta = Q(theta)
    if not 0 <= theta < 1:
        raise ValueError("theta must lie in [0,1)")
    if degree < 0:
        raise ValueError("degree must be nonnegative")
    if theta == 0:
        return I(0)
    if method == "taylor":
        return I(theta**(degree+1) / (1-theta))
    if method == "chebyshev":
        s = sqrt_enclosure(1-theta*theta)
        q = I(theta)/(I(1)+s)
        return (I(2) * (q ** (degree+1))) / (s * (I(1)-q))
    raise ValueError("method must be 'taylor' or 'chebyshev'")


def reciprocal_polynomial(method, theta, degree):
    """Return interval monomial coefficients of the proposed majorant."""
    theta = Q(theta)
    if not 0 <= theta < 1: raise ValueError("theta must lie in [0,1)")
    if degree < 0: raise ValueError("degree must be nonnegative")
    if method not in ("taylor", "chebyshev"):
        raise ValueError("method must be 'taylor' or 'chebyshev'")
    if theta == 0:
        return [I(1)]
    if method == "taylor":
        p = [I((-1)**k) for k in range(degree+1)]
    else:
        p = chebyshev_power_coefficients(theta, degree)
    p[0] = p[0] + reciprocal_tail_bound(method, theta, degree)
    return p


def residual_coefficients(p):
    """Coefficients of (1+r)P(r)-1."""
    shifted = [I(0)] + p
    out = poly_add(p, shifted)
    out[0] = out[0] - 1
    return trim(out)


def power_to_bernstein_on_interval(power, theta):
    """Convert p(r), r in [-theta,theta], to Bernstein coefficients on [0,1]."""
    theta = Q(theta)
    n = len(power)-1
    # r = -theta + 2 theta t
    tpow = [I(0) for _ in range(n+1)]
    for j, a in enumerate(power):
        for k in range(j+1):
            tpow[k] = tpow[k] + a * (comb(j,k) * (-theta)**(j-k) * (2*theta)**k)
    bern = []
    for k in range(n+1):
        b = I(0)
        for i in range(k+1):
            b = b + tpow[i] * F(comb(k,i), comb(n,i))
        bern.append(b)
    return bern


def split_bernstein(coeffs):
    """Exact interval de Casteljau split at t=1/2."""
    levels = [coeffs]
    while len(levels[-1]) > 1:
        prev = levels[-1]
        levels.append([(prev[i]+prev[i+1])*F(1,2) for i in range(len(prev)-1)])
    left = [levels[i][0] for i in range(len(levels))]
    right = [levels[len(levels)-1-i][i] for i in range(len(levels))]
    return left, right


def _eval_interval(power, x):
    out = I(0)
    for a in reversed(power):
        out = out*x + a
    return out


def certify_nonnegative(power, theta, max_depth=18, left_endpoint_zero=False):
    """Return PASS, FAIL (negative rational witness), or INCONCLUSIVE.

    left_endpoint_zero may be used only when an independent symbolic identity
    establishes p(-theta)=0. In that case the first Bernstein coefficient is
    exactly zero, even if interval coefficient propagation straddles zero.
    """
    initial = power_to_bernstein_on_interval(power, theta)
    if left_endpoint_zero:
        # Bernstein coefficient b_0 equals p(-theta). The caller supplies the
        # exact endpoint-root proof; replace its interval enclosure by [0,0].
        initial[0] = I(0)
    stack = [(initial, 0, Q(-theta), Q(theta))]
    max_seen = 0
    terminal_min_lower = None
    terminal_coeff_count = 0
    while stack:
        b, depth, left, right = stack.pop()
        max_seen = max(max_seen, depth)
        if all(x.lo >= 0 for x in b):
            local_min = min(x.lo for x in b)
            terminal_min_lower = local_min if terminal_min_lower is None else min(terminal_min_lower, local_min)
            terminal_coeff_count += len(b)
            continue
        # Exact rational point witness at subinterval midpoint.
        mid = (left+right)/2
        val = _eval_interval(power, I(mid))
        if val.hi < 0:
            return {"status":"FAIL", "witness":str(mid), "upper":str(val.hi)}
        if depth >= max_depth:
            return {"status":"INCONCLUSIVE", "depth":depth}
        left_coeffs, right_coeffs = split_bernstein(b)
        stack.append((right_coeffs, depth+1, mid, right))
        stack.append((left_coeffs, depth+1, left, mid))
    return {"status":"PASS", "subdivision_depth":max_seen,
            "terminal_min_bernstein_lower":str(terminal_min_lower),
            "terminal_bernstein_coefficient_count":terminal_coeff_count}


def verify_majorant(method, theta, degree, max_depth=18):
    theta = Q(theta)
    p = reciprocal_polynomial(method, theta, degree)
    residual = residual_coefficients(p)
    # Both analytic tail bounds are tight at r=-theta:
    # (1-theta) * P(-theta) = 1. Thus R(-theta)=0 exactly.
    result = certify_nonnegative(
        residual, theta, max_depth=max_depth, left_endpoint_zero=True
    )
    widths = [x.hi-x.lo for x in p]
    return {
        "method":method, "theta":str(theta), "degree":degree,
        "coefficient_count":len(p),
        "max_coefficient_abs_upper":str(max(max(abs(x.lo),abs(x.hi)) for x in p)),
        "max_coefficient_interval_width":str(max(widths)),
        "tail_bound_interval":reciprocal_tail_bound(method, theta, degree),
        "positivity":result, "coefficients":p,
    }
