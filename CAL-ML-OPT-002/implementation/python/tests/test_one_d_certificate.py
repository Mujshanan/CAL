from fractions import Fraction
from pathlib import Path
import json

from jsonschema import Draft202012Validator

from cal_ml_opt_002.lifecycle import Decision
from cal_ml_opt_002.one_d_checker import check_certificate
from cal_ml_opt_002.one_d_solver import build_certificate


def fixture():
    return build_certificate(
        [Fraction(0), Fraction(1, 4), Fraction(2, 3), Fraction(1)],
        [Fraction(1), Fraction(2), Fraction(3, 2)],
    )


def test_1d_certificate_matches_versioned_schema():
    schema_path = Path(__file__).resolve().parents[3] / "schemas" / "one_d_certificate.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    assert list(Draft202012Validator(schema).iter_errors(fixture())) == []


def test_exact_1d_fem_certificate_passes_independent_checker():
    certificate = fixture()
    result = check_certificate(certificate)
    assert result.decision is Decision.PASS
    assert result.recomputed_estimator_squared == certificate["estimator"]["squared_energy_error_upper_bound"]


def test_prager_synge_majorant_equals_exact_error_for_exact_flux():
    certificate = fixture()
    nodes = [Fraction(x) for x in certificate["mesh_nodes"]]
    coeffs = [Fraction(x) for x in certificate["element_coefficients"]]
    values = [Fraction(x) for x in certificate["uh_nodal_values"]]
    offset = Fraction(certificate["equilibrated_flux"]["offset"])

    exact_error_squared = Fraction(0)
    for i, a in enumerate(coeffs):
        x0, x1 = nodes[i], nodes[i + 1]
        h = x1 - x0
        uh_slope = (values[i + 1] - values[i]) / h
        def integrand(x):
            return (offset - x - a * uh_slope) ** 2 / a
        midpoint = (x0 + x1) / 2
        exact_error_squared += h * (
            integrand(x0) + 4 * integrand(midpoint) + integrand(x1)
        ) / 6

    claimed = Fraction(certificate["estimator"]["squared_energy_error_upper_bound"])
    assert exact_error_squared == claimed


def test_tampered_error_bound_fails():
    certificate = fixture()
    certificate["estimator"]["squared_energy_error_upper_bound"] = "0"
    assert check_certificate(certificate).decision is Decision.FAIL


def test_missing_certificate_field_abstains():
    certificate = fixture()
    del certificate["equilibrated_flux"]
    assert check_certificate(certificate).decision is Decision.ABSTAIN


def test_wrong_forcing_fails():
    certificate = fixture()
    certificate["rhs_constant"] = "2"
    assert check_certificate(certificate).decision is Decision.FAIL


def test_wrong_flux_slope_fails():
    certificate = fixture()
    certificate["equilibrated_flux"]["slope"] = "-2"
    assert check_certificate(certificate).decision is Decision.FAIL


def test_nonpositive_diffusion_fails():
    certificate = fixture()
    certificate["element_coefficients"][1] = "0"
    assert check_certificate(certificate).decision is Decision.FAIL


def test_nonconforming_dirichlet_solution_fails():
    certificate = fixture()
    certificate["uh_nodal_values"][0] = "1"
    assert check_certificate(certificate).decision is Decision.FAIL


def test_solver_uses_exact_rational_data_and_returns_positive_bound():
    certificate = fixture()
    bound = Fraction(certificate["estimator"]["squared_energy_error_upper_bound"])
    assert bound > 0



def test_verified_bound_above_tolerance_abstains():
    coarse = build_certificate([Fraction(0), Fraction(1)], [Fraction(1)])
    result = check_certificate(coarse)
    assert result.decision is Decision.ABSTAIN
    assert result.recomputed_estimator_squared is not None



def test_solver_rejects_binary_floating_point_inputs():
    import pytest
    with pytest.raises(ValueError):
        build_certificate([0.0, 1.0], [1])
