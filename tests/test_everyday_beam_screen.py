from __future__ import annotations

from examples.everyday_beam_screen import (
    BeamCase,
    ScreeningEvidence,
    evaluate_candidate,
    exact_beam_utilization,
)


def case(**overrides):
    values = dict(
        span_m=6.0,
        udl_kn_per_m=18.0,
        m_cap_knm=220.0,
        v_cap_kn=140.0,
        defl_lim_mm=24.0,
        ei_knm2=45_000.0,
    )
    values.update(overrides)
    return BeamCase(**values)


def evidence(pred=0.50, err=0.05):
    return ScreeningEvidence(
        predicted_utilization={"M": pred, "V": pred, "deflection": pred},
        absolute_error_bound={"M": err, "V": err, "deflection": err},
        model_id="linear-screen-v1",
        validation_id="heldout-regime-2026-01",
    )


def test_screen_ok_requires_prediction_plus_validated_error_below_limit():
    result = evaluate_candidate(case(), screening_evidence=evidence())
    assert result["verdict"] == "SCREEN_OK"
    assert result["exact_check_required_before_final_design"] is True


def test_borderline_screen_routes_to_exact_calculation():
    result = evaluate_candidate(case(), screening_evidence=evidence(pred=0.78, err=0.05))
    assert result["source"] == "closed_form_exact_for_stated_beam_case"
    assert result["verdict"] == "PASS"


def test_missing_screening_evidence_routes_to_exact_calculation():
    result = evaluate_candidate(case())
    assert result["source"] == "closed_form_exact_for_stated_beam_case"


def test_final_candidate_always_runs_exact_calculation():
    result = evaluate_candidate(case(), screening_evidence=evidence(), final_candidate=True)
    assert result["source"] == "closed_form_exact_for_stated_beam_case"


def test_exact_failure_checks_force_and_serviceability_together():
    result = evaluate_candidate(case(udl_kn_per_m=100.0))
    assert result["verdict"] == "FAIL_BOUNDS"
    assert set(result["utilization"]) == {"M", "V", "deflection"}


def test_invalid_or_nonfinite_input_abstains():
    assert evaluate_candidate(case(span_m=0.0))["verdict"] == "ABSTAIN"
    assert evaluate_candidate(case(udl_kn_per_m=float("nan")))["verdict"] == "ABSTAIN"


def test_invalid_screening_evidence_cannot_authorize_screen_ok():
    bad = ScreeningEvidence(
        predicted_utilization={"M": 0.1, "V": 0.1, "deflection": 0.1},
        absolute_error_bound={"M": 0.0, "V": float("nan"), "deflection": 0.0},
        model_id="linear-screen-v1",
        validation_id="heldout-regime-2026-01",
    )
    result = evaluate_candidate(case(), screening_evidence=bad)
    assert result["source"] == "closed_form_exact_for_stated_beam_case"


def test_closed_form_reference_values_are_consistent():
    values = exact_beam_utilization(case())
    assert round(values["M"] * 220.0, 3) == 81.0
    assert round(values["V"] * 140.0, 3) == 54.0


def test_malformed_runtime_types_fail_closed_to_abstain_or_exact():
    assert evaluate_candidate(case(span_m="six"))["verdict"] == "ABSTAIN"
    malformed = ScreeningEvidence(
        predicted_utilization={"M": "bad", "V": 0.1, "deflection": 0.1},
        absolute_error_bound={"M": 0.0, "V": 0.0, "deflection": 0.0},
        model_id="linear-screen-v1",
        validation_id="heldout-regime-2026-01",
    )
    result = evaluate_candidate(case(), screening_evidence=malformed)
    assert result["source"] == "closed_form_exact_for_stated_beam_case"
