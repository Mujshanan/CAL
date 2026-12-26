"""Exact-rational multivariate Bernstein lower bounds.

Sparse polynomials map exponent tuples to Fraction-compatible coefficients.
Boxes are tuples of (lower, upper) endpoints. Exact arithmetic certifies the
supplied rational polynomial. Floating-point coefficient uncertainty must be
covered by a caller-supplied uniform error bound.
"""
from dataclasses import dataclass
from fractions import Fraction
from math import comb
from itertools import product


def q(x):
    return x if isinstance(x, Fraction) else Fraction(x)


def _poly(poly, dim):
    out = {}
    for a, c in poly.items():
        a = tuple(a)
        if len(a) != dim or any(not isinstance(k, int) or k < 0 for k in a):
            raise ValueError("invalid exponent")
        out[a] = out.get(a, Fraction(0)) + q(c)
    return {a: c for a, c in out.items() if c}


def _affine_power(k, lo, width):
    return {j: Fraction(comb(k, j))*lo**(k-j)*width**j
            for j in range(k+1)}


def _expand_monomial(alpha, box):
    terms = {tuple(0 for _ in box): Fraction(1)}
    for i, exponent in enumerate(alpha):
        factor = _affine_power(exponent, box[i][0],
                               box[i][1]-box[i][0])
        nxt = {}
        for a, c in terms.items():
            for j, d in factor.items():
                b = list(a); b[i] = j; b = tuple(b)
                nxt[b] = nxt.get(b, Fraction(0)) + c*d
        terms = nxt
    return terms


def power_to_bernstein(poly, box):
    """Tensor Bernstein coefficients after mapping the box to [0,1]^d."""
    box = tuple((q(a), q(b)) for a, b in box)
    dim = len(box)
    if dim == 0 or any(a >= b for a, b in box):
        raise ValueError("box must have positive-width intervals")
    p = _poly(poly, dim)
    degree = tuple(max((a[i] for a in p), default=0) for i in range(dim))
    local = {}
    for alpha, c in p.items():
        for beta, d in _expand_monomial(alpha, box).items():
            local[beta] = local.get(beta, Fraction(0)) + c*d
    result = {}
    for beta in product(*(range(n+1) for n in degree)):
        value = Fraction(0)
        for alpha, c in local.items():
            if all(alpha[i] <= beta[i] for i in range(dim)):
                factor = Fraction(1)
                for i in range(dim):
                    factor *= Fraction(comb(beta[i], alpha[i]),
                                       comb(degree[i], alpha[i]))
                value += c*factor
        result[beta] = value
    return result


def bernstein_lower_bound(poly, box, coefficient_error=Fraction(0)):
    """Lower bound; coefficient_error must be a uniform absolute error bound."""
    error = q(coefficient_error)
    if error < 0:
        raise ValueError("coefficient_error must be nonnegative")
    return min(power_to_bernstein(poly, box).values()) - error


@dataclass(frozen=True)
class LeafCertificate:
    box: tuple
    lower_bound: Fraction
    depth: int


@dataclass(frozen=True)
class SubdivisionResult:
    lower_bound: Fraction
    certified: bool
    leaves: tuple
    target: Fraction


def _bisect(box):
    axis = max(range(len(box)), key=lambda i: box[i][1]-box[i][0])
    lo, hi = box[axis]
    mid = (lo+hi)/2
    left, right = list(box), list(box)
    left[axis], right[axis] = (lo, mid), (mid, hi)
    return tuple(left), tuple(right)


def subdivided_bernstein_bound(poly, box, target=Fraction(0), max_depth=8,
                               coefficient_error=Fraction(0), max_nodes=100000):
    """Return a valid global lower bound and whether all leaves meet target."""
    target = q(target)
    if type(max_depth) is not int or not 0 <= max_depth <= 128:
        raise ValueError("max_depth must be an integer in [0, 128]")
    if type(max_nodes) is not int or max_nodes < 1:
        raise ValueError("max_nodes must be a positive integer")
    leaves = []
    visited = 0

    def visit(cell, depth):
        nonlocal visited
        visited += 1
        if visited > max_nodes:
            raise TimeoutError("Bernstein lower-bound subdivision exceeded max_nodes")
        lower = bernstein_lower_bound(poly, cell, coefficient_error)
        if lower >= target or depth == max_depth:
            leaves.append(LeafCertificate(cell, lower, depth))
        else:
            left, right = _bisect(cell)
            visit(left, depth+1)
            visit(right, depth+1)

    visit(tuple((q(a), q(b)) for a, b in box), 0)
    lower = min(leaf.lower_bound for leaf in leaves)
    return SubdivisionResult(lower, all(x.lower_bound >= target for x in leaves),
                             tuple(leaves), target)


def coefficient_l1_error_bound(coefficient_radii, box):
    """Bound polynomial error from independent monomial coefficient radii.

    If |c_alpha - c_hat_alpha| <= radius_alpha, then on the supplied box
    |p(z)-p_hat(z)| is bounded by the returned exact rational sum
    sum_alpha radius_alpha * product_i max(|lo_i|,|hi_i|)**alpha_i.
    This is conservative but valid, and can be passed as coefficient_error
    to bernstein_lower_bound.
    """
    box = tuple((q(a), q(b)) for a, b in box)
    dim = len(box)
    if dim == 0 or any(a > b for a, b in box):
        raise ValueError("box intervals must be nonempty")
    error = Fraction(0)
    for alpha, radius in coefficient_radii.items():
        alpha = tuple(alpha)
        radius = q(radius)
        if len(alpha) != dim or any(not isinstance(k, int) or k < 0 for k in alpha):
            raise ValueError("invalid exponent in coefficient radii")
        if radius < 0:
            raise ValueError("coefficient radii must be nonnegative")
        weight = Fraction(1)
        for i, exponent in enumerate(alpha):
            weight *= max(abs(box[i][0]), abs(box[i][1])) ** exponent
        error += radius * weight
    return error


def bernstein_upper_bound(poly, box, coefficient_error=Fraction(0)):
    """Rigorous upper bound obtained from the maximum Bernstein coefficient."""
    error = q(coefficient_error)
    if error < 0:
        raise ValueError("coefficient_error must be nonnegative")
    return max(power_to_bernstein(poly, box).values()) + error


@dataclass(frozen=True)
class UpperLeafCertificate:
    box: tuple
    upper_bound: Fraction
    depth: int


@dataclass(frozen=True)
class UpperSubdivisionResult:
    upper_bound: Fraction
    certified: bool
    leaves: tuple
    target: Fraction


def subdivided_bernstein_upper_bound(poly, box, target, max_depth=8,
                                     coefficient_error=Fraction(0), max_nodes=100000):
    """Certify a global polynomial upper bound by adaptive box subdivision."""
    target = q(target)
    if type(max_depth) is not int or not 0 <= max_depth <= 128:
        raise ValueError("max_depth must be an integer in [0, 128]")
    if type(max_nodes) is not int or max_nodes < 1:
        raise ValueError("max_nodes must be a positive integer")
    leaves = []
    visited = 0

    def visit(cell, depth):
        nonlocal visited
        visited += 1
        if visited > max_nodes:
            raise TimeoutError("Bernstein upper-bound subdivision exceeded max_nodes")
        upper = bernstein_upper_bound(poly, cell, coefficient_error)
        if upper <= target or depth == max_depth:
            leaves.append(UpperLeafCertificate(cell, upper, depth))
        else:
            left, right = _bisect(cell)
            visit(left, depth+1)
            visit(right, depth+1)

    visit(tuple((q(a), q(b)) for a, b in box), 0)
    upper = max(leaf.upper_bound for leaf in leaves)
    return UpperSubdivisionResult(upper, all(leaf.upper_bound <= target for leaf in leaves),
                                  tuple(leaves), target)


@dataclass(frozen=True)
class FeasibleSubdivisionResult:
    """Bernstein lower bound over a box intersected with an affine slab."""
    lower_bound: Fraction
    certified: bool
    leaves: tuple
    pruned_boxes: int
    target: Fraction


def _affine_range(coefficients, box, constant=Fraction(0)):
    """Exact range enclosure of c0 + dot(c, x) over an axis-aligned box."""
    lo = hi = q(constant)
    for coefficient, (a, b) in zip(coefficients, box):
        c = q(coefficient)
        lo += c * (a if c >= 0 else b)
        hi += c * (b if c >= 0 else a)
    return lo, hi


def subdivided_bernstein_slab_bound(
        poly, box, coefficients, slab_lower, slab_upper,
        target=Fraction(0), max_depth=8,
        coefficient_error=Fraction(0), checkpoint_path=None,
        max_nodes=100000):
    """Bound p below on an affine-slab intersection, with resumable frontier.

    Checkpoint depths and boxes are validated before resuming. A hard node cap
    bounds runtime; on exhaustion the remaining frontier is checkpointed and
    TimeoutError is raised rather than silently returning a partial proof.
    """
    import hashlib
    import json
    from pathlib import Path

    normalized = tuple((q(a), q(b)) for a, b in box)
    if type(max_depth) is not int or not 0 <= max_depth <= 128:
        raise ValueError("max_depth must be an integer in [0, 128]")
    if type(max_nodes) is not int or max_nodes < 1:
        raise ValueError("max_nodes must be a positive integer")
    coeff = tuple(q(c) for c in coefficients)
    lower, upper, target = q(slab_lower), q(slab_upper), q(target)
    error = q(coefficient_error)
    if len(coeff) != len(normalized) or not normalized:
        raise ValueError("one affine coefficient is required per box axis")
    if any(a >= b for a, b in normalized):
        raise ValueError("box must have positive-width intervals")
    if lower > upper or error < 0:
        raise ValueError("invalid slab or coefficient error")
    p = _poly(poly, len(normalized))

    def frac(v):
        return str(q(v))

    config = {
        "poly": [[list(a), frac(c)] for a, c in sorted(p.items())],
        "box": [[frac(a), frac(b)] for a, b in normalized],
        "coefficients": [frac(c) for c in coeff],
        "slab": [frac(lower), frac(upper)], "target": frac(target),
        "max_depth": max_depth, "coefficient_error": frac(error),
        "algorithm_version": 2,
    }
    fingerprint = hashlib.sha256(json.dumps(
        config, sort_keys=True, separators=(",", ":")
    ).encode()).hexdigest()

    def pack_cell(cell):
        return [[frac(a), frac(b)] for a, b in cell]

    def unpack_cell(cell):
        return tuple((q(a), q(b)) for a, b in cell)

    leaves = []
    pruned = 0
    frontier = [(normalized, 0)]
    if checkpoint_path and Path(checkpoint_path).exists():
        saved = json.loads(Path(checkpoint_path).read_text())
        if saved.get("fingerprint") != fingerprint:
            raise ValueError("Bernstein checkpoint does not match this exact problem")
        if not isinstance(saved.get("frontier"), list) or not isinstance(saved.get("leaves"), list):
            raise ValueError("Bernstein checkpoint has invalid frontier or leaves")
        frontier = []
        for item in saved["frontier"]:
            depth = item.get("depth")
            cell = unpack_cell(item["box"])
            if type(depth) is not int or not 0 <= depth <= max_depth:
                raise ValueError("Bernstein checkpoint contains an invalid frontier depth")
            if len(cell) != len(normalized) or any(
                a < lo or b > hi or a >= b
                for (a, b), (lo, hi) in zip(cell, normalized)
            ):
                raise ValueError("Bernstein checkpoint contains a cell outside the registered box")
            frontier.append((cell, depth))
        leaves = []
        for item in saved["leaves"]:
            depth = item.get("depth")
            cell = unpack_cell(item["box"])
            if type(depth) is not int or not 0 <= depth <= max_depth:
                raise ValueError("Bernstein checkpoint contains an invalid leaf depth")
            if len(cell) != len(normalized) or any(
                a < lo or b > hi or a >= b
                for (a, b), (lo, hi) in zip(cell, normalized)
            ):
                raise ValueError("Bernstein checkpoint contains a leaf outside the registered box")
            leaves.append(LeafCertificate(cell, q(item["lower_bound"]), depth))
        pruned = int(saved["pruned_boxes"])
        if pruned < 0:
            raise ValueError("Bernstein checkpoint has a negative pruned-box count")
    def save():
        if not checkpoint_path:
            return
        payload = {
            "fingerprint": fingerprint,
            "frontier": [{"box": pack_cell(cell), "depth": depth}
                         for cell, depth in frontier],
            "leaves": [{"box": pack_cell(x.box), "lower_bound": frac(x.lower_bound),
                        "depth": x.depth} for x in leaves],
            "pruned_boxes": pruned,
        }
        target_path = Path(checkpoint_path)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = target_path.with_name(target_path.name + ".tmp")
        temporary.write_text(json.dumps(payload, sort_keys=True) + "\n")
        temporary.replace(target_path)

    visited = 0
    while frontier and visited < max_nodes:
        cell, depth = frontier.pop()
        visited += 1
        affine_min, affine_max = _affine_range(coeff, cell)
        if affine_max < lower or affine_min > upper:
            pruned += 1
        else:
            bound = bernstein_lower_bound(p, cell, error)
            if bound >= target or depth == max_depth:
                leaves.append(LeafCertificate(cell, bound, depth))
            else:
                left, right = _bisect(cell)
                frontier.append((right, depth + 1))
                frontier.append((left, depth + 1))
        save()
    if frontier:
        save()
        raise TimeoutError(
            f"Bernstein slab subdivision exceeded max_nodes={max_nodes}; "
            "checkpoint preserves the remaining frontier"
        )
    if not leaves:
        raise ValueError("the supplied box has empty intersection with the slab")
    result_lower = min(leaf.lower_bound for leaf in leaves)
    return FeasibleSubdivisionResult(
        result_lower, all(leaf.lower_bound >= target for leaf in leaves),
        tuple(leaves), pruned, target
    )
