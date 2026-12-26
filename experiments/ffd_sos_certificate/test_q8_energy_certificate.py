from fractions import Fraction as F

from q8_exact_quadrature import exact_element_stiffness, enclose_q15
from q8_volume_cubic import Q8TaperedBeamFE
import q8_energy_certificate as certificate
from q8_energy_certificate import (
    build_q8_energy_lower_polynomial, trial_field_at_coordinates,
)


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


def test_element_checkpoint_resume_matches_uninterrupted_assembly(tmp_path):
    model = Q8TaperedBeamFE(nx=5, ny=1, m=4, amplitude=0.30)
    zero_row = tuple(F(0) for _ in model.free)
    exponents = ((0, 0, 0),)
    coefficients = (zero_row,)
    checkpoint = tmp_path / "q8-energy-checkpoint.json"

    partial = build_q8_energy_lower_polynomial(
        exponents, coefficients, nx=5, ny=1, m=4, amplitude=F(3, 10),
        element_limit=1, checkpoint_path=checkpoint,
    )
    assert partial["quadrature_points_used"] == 9
    assert not partial["global_complete_assembly"]
    assert checkpoint.exists()

    resumed = build_q8_energy_lower_polynomial(
        exponents, coefficients, nx=5, ny=1, m=4, amplitude=F(3, 10),
        checkpoint_path=checkpoint,
    )
    uninterrupted = build_q8_energy_lower_polynomial(
        exponents, coefficients, nx=5, ny=1, m=4, amplitude=F(3, 10),
    )
    assert resumed["global_complete_assembly"]
    assert resumed["quadrature_points_used"] == 45
    assert resumed["energy_midpoint_polynomial"] == uninterrupted["energy_midpoint_polynomial"]
    assert resumed["energy_uniform_coefficient_error"] == uninterrupted["energy_uniform_coefficient_error"]
    assert resumed["lower_polynomial"] == uninterrupted["lower_polynomial"]
    assert resumed["theta_min"] == uninterrupted["theta_min"]
    assert resumed["theta_max"] == uninterrupted["theta_max"]


def test_checkpoint_rejects_different_trial_field(tmp_path):
    model = Q8TaperedBeamFE(nx=5, ny=1, m=4, amplitude=0.30)
    zero_row = tuple(F(0) for _ in model.free)
    checkpoint = tmp_path / "q8-energy-checkpoint.json"
    build_q8_energy_lower_polynomial(
        ((0, 0, 0),), (zero_row,), nx=5, ny=1, m=4,
        element_limit=1, checkpoint_path=checkpoint,
    )
    changed_row = tuple(F(1) for _ in model.free)
    try:
        build_q8_energy_lower_polynomial(
            ((0, 0, 0),), (changed_row,), nx=5, ny=1, m=4,
            checkpoint_path=checkpoint,
        )
    except ValueError as exc:
        assert "does not match" in str(exc)
    else:
        raise AssertionError("checkpoint must reject a changed trial field")

def test_rational_trial_field_evaluation_is_exact_at_feasible_coordinates():
    exponents = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 2))
    coefficients = (
        (F(1), F(2)),
        (F(3), F(-1)),
        (F(5), F(4)),
        (F(7), F(2)),
    )
    point = (F(1, 2), F(-1, 3), F(1, 4))
    value = trial_field_at_coordinates(exponents, coefficients, point)
    assert value == (
        F(1) + F(3, 2) - F(5, 3) + F(7, 16),
        F(2) - F(1, 2) - F(4, 3) + F(1, 8),
    )


def test_checkpoint_rejects_changed_assembly_algorithm_version(tmp_path, monkeypatch):
    model = Q8TaperedBeamFE(nx=5, ny=1, m=4, amplitude=0.30)
    zero_row = tuple(F(0) for _ in model.free)
    checkpoint = tmp_path / "q8-energy-checkpoint.json"
    build_q8_energy_lower_polynomial(
        ((0, 0, 0),), (zero_row,), nx=5, ny=1, m=4, amplitude=F(3, 10),
        element_limit=1, checkpoint_path=checkpoint,
    )
    monkeypatch.setattr(
        certificate, "_ASSEMBLY_ALGORITHM_VERSION",
        certificate._ASSEMBLY_ALGORITHM_VERSION + 1,
    )
    try:
        build_q8_energy_lower_polynomial(
            ((0, 0, 0),), (zero_row,), nx=5, ny=1, m=4,
            amplitude=F(3, 10), checkpoint_path=checkpoint,
        )
    except ValueError as exc:
        assert "does not match" in str(exc)
    else:
        raise AssertionError("checkpoint must reject a changed assembly algorithm")

def test_canonical_frozen_field_fingerprint_ignores_volatile_diagnostics():
    source = {
        "parameters": 4,
        "independent_variables": 3,
        "mesh": [5, 2],
        "amplitude": 0.3,
        "runtime_seconds": 1.0,
        "exchange_and_incumbent_polish": {
            "global_exponents": [[0, 0, 0], [1, 0, 0]],
            "global_coefficients_decimal_rational": [
                ["1/2", "0"], ["0", "3/7"]
            ],
            "fit_relative_residual": 0.01,
            "optimizer_iterations": 12,
        },
    }
    baseline = certificate.canonical_frozen_field_fingerprint(source)
    changed_diagnostics = {
        **source,
        "runtime_seconds": 999.0,
        "exchange_and_incumbent_polish": {
            **source["exchange_and_incumbent_polish"],
            "fit_relative_residual": 0.9,
            "optimizer_iterations": 999,
        },
    }
    assert certificate.canonical_frozen_field_fingerprint(
        changed_diagnostics
    ) == baseline

    changed_math = {
        **source,
        "exchange_and_incumbent_polish": {
            **source["exchange_and_incumbent_polish"],
            "global_coefficients_decimal_rational": [
                ["1/2", "0"], ["0", "4/7"]
            ],
        },
    }
    assert certificate.canonical_frozen_field_fingerprint(
        changed_math
    ) != baseline


def test_certified_upper_bound_dominates_midpoint_stiffness_solve():
    import numpy as np

    model = Q8TaperedBeamFE(nx=5, ny=1, m=4, amplitude=0.30)
    controls = (F(0),) * 4
    trial = (F(0),) * len(model.free)
    result = certificate.certified_q8_compliance_upper(
        model, trial, controls, decimal_places=24, inverse_decimals=12
    )
    interval = certificate.q8_stiffness_interval(model, controls, 24)
    midpoint = np.array([
        [float((lo + hi) / 2) for lo, hi in row] for row in interval
    ])
    load = np.asarray(model.load, dtype=float)
    midpoint_compliance = float(load @ np.linalg.solve(midpoint, load))

    # The midpoint solve is a diagnostic; the rational interval result is the
    # actual upper bound. Allow a small floating-point comparison tolerance.
    assert float(result["compliance_upper"]) >= midpoint_compliance * (1 - 1e-9)
    assert result["residual_energy_upper"] == (
        result["residual_energy_base_upper"]
        + result["residual_energy_neumann_correction"]
    )
    assert result["residual_energy_neumann_correction"] >= 0
    assert result["inverse_residual_norm_upper"] < 1

