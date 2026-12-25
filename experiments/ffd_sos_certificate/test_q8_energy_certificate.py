from fractions import Fraction as F

from q8_exact_quadrature import exact_element_stiffness, enclose_q15
from q8_volume_cubic import Q8TaperedBeamFE
from q8_energy_certificate import build_q8_energy_lower_polynomial


def _evaluate(poly, y):
    total = F(0)
    for alpha, coefficient in poly.items():
        monomial = F(1)
        for value, power in zip(y, alpha):
            monomial *= value**power
        total += coefficient*monomial
    return total


def test_single_element_interval_chebyshev_energy_lower_polynomial():
    model = Q8TaperedBeamFE(nx=5, ny=2, m=4, amplitude=0.30)
    nodes = model.elements[0]
    local_free = [
        model.free_index.get(int(dof))
        for node in nodes for dof in (2*node, 2*node+1)
    ]
    local_index = next(i for i, index in enumerate(local_free)
                       if index is not None)
    global_index = local_free[local_index]
    row = [F(0) for _ in range(len(model.free))]
    row[global_index] = F(1)

    result = build_q8_energy_lower_polynomial(
        ((0, 0, 0),), (row,), nx=5, ny=2, m=4,
        amplitude=F(3, 10), reciprocal_order=5,
        element_limit=1,
    )
    assert result["quadrature_points_used"] == 9
    assert result["maximum_total_degree"] <= 12
    assert result["energy_uniform_coefficient_error"] >= 0

    y = (F(0), F(0), F(0))
    lower = _evaluate(result["lower_polynomial"], y)
    z = model.independent_coordinates(y)
    ke = exact_element_stiffness(
        5, 2, 4, F(3, 10), z, 0, 0
    )
    exact_energy = ke[local_index][local_index]
    _lo, energy_hi = enclose_q15(exact_energy, 30)
    # Load is at the opposite end, so 2 f^T v is exactly zero.
    assert lower <= -energy_hi
