from __future__ import annotations

from examples.floor_aware_ffd_sweep import (
    FfdCandidate, ScreeningPrediction, build_shortlist, geometry_gate,
    run_hybrid_ffd_sweep,
)


def predicted_from_geometry(shape, mass):
    # Independent synthetic predictor fixture with a small known bias.
    values = {
        "drift": 0.48 - 0.13 * shape + 0.025 * mass + 0.002,
        "moment": 0.57 + 0.08 * shape + 0.035 * mass + 0.002,
        "axial": 0.52 + 0.045 * (1.0 - shape) + 0.025 * mass + 0.002,
        "derivative": 0.61 + 0.42 * shape * shape + 0.02 * mass + 0.002,
    }
    return ScreeningPrediction(
        mass_t=180.0 + 28.0 * mass + 7.0 * shape * shape + 0.1,
        mass_abs_error=0.2,
        utilization=values,
        utilization_abs_error={q: 0.01 for q in values},
    )


def cand(cid, shape, mass, jac=0.2, p="auto", ceiling=False):
    prediction = predicted_from_geometry(shape, mass) if p == "auto" else p
    return FfdCandidate(cid, shape, mass, jac, True, True, True, prediction, ceiling)


def test_geometry_gate_rejects_fold_and_abstains_on_missing_witness():
    assert geometry_gate(cand("fold", 0.2, 1, jac=-0.1))[0] == "REJECT"
    missing = FfdCandidate("missing", 0.2, 1, 0.2, True, True, False, None)
    assert geometry_gate(missing)[0] == "ABSTAIN"


def test_missing_prediction_is_retained_for_exact_fallback():
    c = cand("unscorable", 0.3, 1, p=None)
    assert [x.candidate_id for x in build_shortlist([c])] == ["unscorable"]


def test_near_boundary_candidate_is_retained():
    qs = ("drift", "moment", "axial", "derivative")
    near_prediction = ScreeningPrediction(
        205.0, 0.5, {q: 0.88 for q in qs}, {q: 0.01 for q in qs}
    )
    low = cand("low", 0.1, 0.5)
    near = cand("near", 0.8, 0.8, p=near_prediction)
    assert "near" in {x.candidate_id for x in build_shortlist([low, near])}


def test_exact_reference_and_cal_gate_drive_verified_front():
    result = run_hybrid_ffd_sweep([
        cand("A", 0.15, 0.4),
        cand("B", 0.35, 0.8),
        cand("C", 0.75, 1.0),
        cand("D", 0.95, 1.2),
        cand("folded", 0.5, 0.7, jac=-0.1),
    ])
    assert "folded" in result.geometry_rejected
    assert result.geometry_reject_reasons["folded"] == "non_positive_jacobian"
    assert result.shortlist_preserves_exact_front is True
    assert result.reference_calls == len(result.exact_evaluated_ids)
    assert result.verified_pareto
    assert result.exhaustive_reference_calls == 4
    assert result.reference_calls <= result.exhaustive_reference_calls


def test_derivative_sensitive_breach_blocks_verified_pareto():
    c = cand("derivative-sensitive", 1.0, 0.2)
    result = run_hybrid_ffd_sweep([c])
    assert "derivative-sensitive" in result.structural_failures
    assert result.verified_pareto == []


def test_bad_screen_margin_is_rejected():
    import pytest
    with pytest.raises(ValueError):
        run_hybrid_ffd_sweep([], screen_margin=1.5)


def test_ghrs_reset_is_not_treated_as_pass():
    result = run_hybrid_ffd_sweep([cand("reset", 0.2, 0.4, ceiling=True)])
    assert result.cal_verdicts["reset"] == "GHRS_RESET"
    assert "reset" in result.ghrs_resets
    assert result.verified_pareto == []
