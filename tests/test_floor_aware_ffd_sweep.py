from __future__ import annotations

from examples.floor_aware_ffd_sweep import (
    FfdCandidate, ScreeningPrediction, build_shortlist, geometry_gate,
    run_hybrid_ffd_sweep,
)


def pred(mass, util, me=0.2, ue=0.01):
    qs = ("drift", "moment", "axial", "derivative")
    return ScreeningPrediction(mass, me, {q: util for q in qs},
                               {q: ue for q in qs})


def cand(cid, shape, mass, util, jac=0.2, p=None, ceiling=False):
    return FfdCandidate(cid, shape, mass, jac, True, True, True,
                        p if p is not None else pred(180 + mass * 28, util),
                        ceiling)


def test_geometry_gate_rejects_fold_and_abstains_on_missing_witness():
    assert geometry_gate(cand("fold", 0.2, 1, 0.6, jac=-0.1))[0] == "REJECT"
    missing = FfdCandidate("missing", 0.2, 1, 0.2, True, True, False, None)
    assert geometry_gate(missing)[0] == "ABSTAIN"


def test_missing_prediction_is_retained_for_exact_fallback():
    c = cand("unscorable", 0.3, 1, 0.6, p=None)
    c = FfdCandidate(c.candidate_id, c.shape, c.mass_index, c.min_jacobian,
                     c.story_datums_monotonic, c.interface_continuous,
                     c.required_geometry_inputs_present, None)
    assert [x.candidate_id for x in build_shortlist([c])] == ["unscorable"]


def test_near_boundary_candidate_is_retained():
    low = cand("low", 0.1, 0.5, 0.55)
    near = cand("near", 0.8, 0.8, 0.88)
    assert "near" in {x.candidate_id for x in build_shortlist([low, near])}


def test_exact_reference_and_cal_gate_drive_verified_front():
    result = run_hybrid_ffd_sweep([
        cand("A", 0.15, 0.4, 0.60),
        cand("B", 0.35, 0.8, 0.65),
        cand("C", 0.75, 1.0, 0.95),
        cand("D", 0.95, 1.2, 0.70),
        cand("folded", 0.5, 0.7, 0.5, jac=-0.1),
    ])
    assert "folded" in result.geometry_rejected
    assert result.verified_pareto
    assert result.exhaustive_reference_calls == 4
    assert result.reference_calls <= result.exhaustive_reference_calls


def test_derivative_sensitive_breach_blocks_verified_pareto():
    c = cand("derivative-sensitive", 1.0, 0.2, 0.5)
    result = run_hybrid_ffd_sweep([c])
    assert "derivative-sensitive" in result.structural_failures
    assert result.verified_pareto == []


def test_ghrs_reset_is_not_treated_as_pass():
    result = run_hybrid_ffd_sweep([cand("reset", 0.2, 0.4, 0.6, ceiling=True)])
    assert result.cal_verdicts["reset"] == "GHRS_RESET"
    assert "reset" in result.ghrs_resets
    assert result.verified_pareto == []
