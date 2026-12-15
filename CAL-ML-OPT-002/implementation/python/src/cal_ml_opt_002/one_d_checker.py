"""Independent exact checker for the 1D equilibrated-flux certificate."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from .lifecycle import Decision
from .one_d_contract import PROBLEM_ID
from .rational import parse_q


@dataclass(frozen=True)
class OneDCheckResult:
    decision: Decision
    recomputed_estimator_squared: str | None
    reason: str


def _integrate_local_majorant(
    x0: Fraction,
    x1: Fraction,
    coefficient: Fraction,
    slope_uh: Fraction,
    flux_offset: Fraction,
) -> Fraction:
    h = x1 - x0
    d = flux_offset - coefficient * slope_uh
    return (
        d * d * h
        - d * (x1 * x1 - x0 * x0)
        + (x1**3 - x0**3) / 3
    ) / coefficient


def check_certificate(certificate: dict) -> OneDCheckResult:
    """Check a Prager-Synge upper bound without re-solving the FEM system."""
    required = {
        "schema_version", "problem_id", "domain", "rhs_constant",
        "mesh_nodes", "element_coefficients", "uh_nodal_values",
        "equilibrated_flux", "estimator",
    }
    if not isinstance(certificate, dict) or not required <= set(certificate):
        return OneDCheckResult(Decision.ABSTAIN, None, "certificate is incomplete")
    if certificate.get("schema_version") != "0.1.0":
        return OneDCheckResult(Decision.ABSTAIN, None, "unsupported certificate schema version")
    if certificate.get("problem_id") != PROBLEM_ID:
        return OneDCheckResult(Decision.FAIL, None, "problem identity mismatch")
    if certificate.get("domain") != ["0", "1"] or certificate.get("rhs_constant") != "1":
        return OneDCheckResult(Decision.FAIL, None, "problem domain or forcing mismatch")

    try:
        nodes = tuple(parse_q(x) for x in certificate["mesh_nodes"])
        coeffs = tuple(parse_q(x) for x in certificate["element_coefficients"])
        values = tuple(parse_q(x) for x in certificate["uh_nodal_values"])
        flux = certificate["equilibrated_flux"]
        estimator = certificate["estimator"]
        if not isinstance(flux, dict) or not isinstance(estimator, dict):
            return OneDCheckResult(Decision.ABSTAIN, None, "flux or estimator record is malformed")
        if flux.get("representation") != "affine":
            return OneDCheckResult(Decision.ABSTAIN, None, "unsupported flux representation")
        offset = parse_q(flux.get("offset"))
        flux_slope = parse_q(flux.get("slope"))
        claimed = parse_q(estimator.get("squared_energy_error_upper_bound"))
        tolerance = parse_q(estimator.get("acceptance_tolerance_squared"))
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return OneDCheckResult(Decision.ABSTAIN, None, "certificate contains missing or malformed rational data")

    if len(nodes) < 2 or nodes[0] != 0 or nodes[-1] != 1:
        return OneDCheckResult(Decision.FAIL, None, "mesh does not cover [0,1]")
    if any(nodes[i + 1] <= nodes[i] for i in range(len(nodes) - 1)):
        return OneDCheckResult(Decision.FAIL, None, "mesh nodes are not strictly increasing")
    if len(coeffs) != len(nodes) - 1 or len(values) != len(nodes):
        return OneDCheckResult(Decision.FAIL, None, "mesh, coefficient, and solution dimensions disagree")
    if any(a <= 0 for a in coeffs):
        return OneDCheckResult(Decision.FAIL, None, "diffusion coefficient is not strictly positive")
    if values[0] != 0 or values[-1] != 0:
        return OneDCheckResult(Decision.FAIL, None, "homogeneous Dirichlet data are violated")
    if flux_slope != -1:
        return OneDCheckResult(Decision.FAIL, None, "flux is not equilibrated with the declared unit forcing")
    if estimator.get("units") != "problem-consistent energy-squared units":
        return OneDCheckResult(Decision.ABSTAIN, None, "unsupported estimator units")
    if estimator.get("kind") != "prager-synge-1d":
        return OneDCheckResult(Decision.ABSTAIN, None, "unsupported estimator kind")
    if claimed < 0 or tolerance < 0:
        return OneDCheckResult(Decision.FAIL, None, "claimed squared bound or tolerance is negative")

    total = Fraction(0)
    for i, coefficient in enumerate(coeffs):
        h = nodes[i + 1] - nodes[i]
        uh_slope = (values[i + 1] - values[i]) / h
        total += _integrate_local_majorant(
            nodes[i], nodes[i + 1], coefficient, uh_slope, offset
        )

    if total != claimed:
        return OneDCheckResult(
            Decision.FAIL, str(total),
            "claimed estimator does not match independently recomputed exact integral",
        )
    if total > tolerance:
        return OneDCheckResult(
            Decision.ABSTAIN, str(total),
            "verified upper bound exceeds the declared acceptance tolerance; accuracy is not established",
        )
    return OneDCheckResult(
        Decision.PASS, str(total),
        "equilibrated-flux identity verified; energy-error squared is bounded by the reported majorant",
    )
