from __future__ import annotations

import json

import pytest

from cal.quantity_gate import (
    QuantityAdmissibilityRequest,
    QuantityWitness,
    evaluate_quantity_gate,
)
from examples.structural_surrogate_pipeline import (
    GHRSScaleHorizonState,
    JsonlEvidenceLog,
    PipelineStepSpec,
    RegimeCoordinates,
    run_gated_surrogate_pipeline,
    two_member_truss_reference,
    make_two_member_truss_surrogate,
    verify_jsonl_evidence_log,
)


def witness(quantity="u", error=0.01, bound=0.02):
    return QuantityWitness(
        quantity=quantity,
        predicted_value=1.0,
        abs_error=error,
        allowable_bound=bound,
        unit="m",
        evidence_id="independent:test",
    )


def spec(step_id="s1", *, contact_valid=True, ceiling=False):
    return PipelineStepSpec(
        step_id=step_id,
        payload={"span": 2.0, "rise": 1.0, "EA": 1000.0, "load": 10.0},
        required_quantities=("u",),
        allowable_bounds={"u": 0.02},
        units={"u": "m"},
        regime=RegimeCoordinates(),
        regime_ceiling_exceeded=ceiling,
        contact_valid=contact_valid,
    )


def test_quantity_gate_pass_fail_and_abstain():
    request = QuantityAdmissibilityRequest("s", ("u",), (witness(),))
    assert evaluate_quantity_gate(request).verdict == "PASS"
    assert evaluate_quantity_gate(QuantityAdmissibilityRequest(
        "s", ("u",), (witness(error=0.03),)
    )).verdict == "FAIL_BOUNDS"
    assert evaluate_quantity_gate(QuantityAdmissibilityRequest(
        "s", ("u",), ()
    )).verdict == "ABSTAIN"


def test_quantity_gate_rejects_nonfinite_and_zero_bound():
    assert evaluate_quantity_gate(QuantityAdmissibilityRequest(
        "s", ("u",), (witness(error=float("nan")),)
    )).verdict == "ABSTAIN"
    assert evaluate_quantity_gate(QuantityAdmissibilityRequest(
        "s", ("u",), (witness(bound=0.0),)
    )).verdict == "ABSTAIN"


def test_certificate_pass_does_not_call_reference():
    calls = {"reference": 0}

    def surrogate(_):
        return {"values": {"u": 1.0}, "witnesses": [witness()]}

    def reference(_):
        calls["reference"] += 1
        return {"values": {"u": 2.0}}

    results, log = run_gated_surrogate_pipeline(
        [spec()], surrogate, reference, evidence_mode="certificate"
    )
    assert results[0]["verdict"] == "PASS"
    assert results[0]["solver_used"] == "surrogate"
    assert calls["reference"] == 0
    assert log[0]["reference_call_count"] == 0


def test_fail_bounds_falls_back_once():
    calls = {"reference": 0}

    def surrogate(_):
        return {"values": {"u": 1.0}, "witnesses": [witness(error=0.03)]}

    def reference(_):
        calls["reference"] += 1
        return {"values": {"u": 0.95}}

    results, log = run_gated_surrogate_pipeline([spec()], surrogate, reference)
    assert results[0]["verdict"] == "FAIL_BOUNDS"
    assert results[0]["values"]["u"] == 0.95
    assert calls["reference"] == 1
    assert log[0]["reference_call_count"] == 1


def test_abstain_does_not_consume_horizon_and_falls_back():
    state = GHRSScaleHorizonState(slack=0.7, cumulative_drift=0.2)

    def surrogate(_):
        return {"values": {"u": 1.0}, "witnesses": []}

    results, log = run_gated_surrogate_pipeline(
        [spec()], surrogate, lambda _: {"values": {"u": 3.0}}, initial_state=state
    )
    assert results[0]["verdict"] == "ABSTAIN"
    assert log[0]["slack_after"] == 0.7
    assert log[0]["cumulative_drift_after"] == 0.2


def test_reset_records_both_horizon_ids():
    def surrogate(_):
        return {"values": {"u": 1.0}, "witnesses": [witness()]}

    results, log = run_gated_surrogate_pipeline(
        [spec(ceiling=True)], surrogate, lambda _: {"values": {"u": 4.0}}
    )
    assert results[0]["verdict"] == "GHRS_RESET"
    assert results[0]["horizon_id_before"] == 0
    assert results[0]["horizon_id_after"] == 1
    assert log[0]["slack_after"] == 1.0
    assert log[0]["cumulative_drift_after"] == 0.0
    assert results[0]["reset_status"] == "reanchored"
    assert results[0]["anchor_step_id"] == "s1"
    assert results[0]["anchor_digest"]


def test_reference_oracle_reuses_reference_result_on_fallback():
    calls = {"reference": 0}

    def surrogate(_):
        return {"values": {"u": 1.0}}

    def reference(_):
        calls["reference"] += 1
        return {"values": {"u": 2.0}}

    results, log = run_gated_surrogate_pipeline(
        [spec()], surrogate, reference, evidence_mode="reference_oracle",
        initial_state=GHRSScaleHorizonState(slack_min=0.0, drift_max=100.0)
    )
    assert results[0]["verdict"] == "FAIL_BOUNDS"
    assert results[0]["solver_used"] == "reference"
    assert results[0]["values"]["u"] == 2.0
    assert calls["reference"] == 1
    assert log[0]["reference_call_count"] == 1


def test_hash_chained_jsonl_detects_tampering(tmp_path):
    path = tmp_path / "evidence.jsonl"
    logger = JsonlEvidenceLog(path)
    logger.append({"step_id": "a", "verdict": "PASS"})
    logger.append({"step_id": "b", "verdict": "FAIL_BOUNDS"})
    assert verify_jsonl_evidence_log(path)

    rows = [json.loads(line) for line in path.read_text().splitlines()]
    rows[0]["verdict"] = "ABSTAIN"
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n")
    with pytest.raises(ValueError):
        verify_jsonl_evidence_log(path)


def test_two_member_truss_reference_is_finite_and_positive():
    result = two_member_truss_reference(
        {"span": 2.0, "rise": 1.0, "EA": 1_000_000.0, "load": 10_000.0}
    )
    assert set(result["values"]) == {"u", "N", "R"}
    assert all(value > 0.0 for value in result["values"].values())


def test_witness_cannot_expand_step_allowable_bound():
    calls = {"reference": 0}

    def surrogate(_):
        return {
            "values": {"u": 1.0},
            "witnesses": [witness(error=0.01, bound=0.2)],
        }

    def reference(_):
        calls["reference"] += 1
        return {"values": {"u": 9.0}}

    results, log = run_gated_surrogate_pipeline([spec()], surrogate, reference)
    assert results[0]["verdict"] == "ABSTAIN"
    assert results[0]["values"]["u"] == 9.0
    assert calls["reference"] == 1
    assert log[0]["abstain_reason"] == "step_contract_or_witness_binding_mismatch"


def test_invalid_contact_skips_surrogate_and_uses_reference():
    calls = {"surrogate": 0, "reference": 0}

    def surrogate(_):
        calls["surrogate"] += 1
        return {"values": {"u": 1.0}, "witnesses": [witness()]}

    def reference(_):
        calls["reference"] += 1
        return {"values": {"u": 0.5}}

    results, _ = run_gated_surrogate_pipeline(
        [spec(contact_valid=False)], surrogate, reference
    )
    assert results[0]["verdict"] == "ABSTAIN"
    assert calls == {"surrogate": 0, "reference": 1}


def test_reference_failure_is_not_reported_as_success():
    def surrogate(_):
        return {"values": {"u": 1.0}, "witnesses": []}

    def reference(_):
        raise RuntimeError("reference unavailable")

    results, log = run_gated_surrogate_pipeline([spec()], surrogate, reference)
    assert results[0]["verdict"] == "ABSTAIN"
    assert results[0]["solver_used"] == "none"
    assert results[0]["fallback_status"] == "failed"
    assert "reference unavailable" in log[0]["fallback_error"]
    assert log[0]["reference_call_count"] == 1


def test_surrogate_exception_abstains_and_falls_back():
    def surrogate(_):
        raise RuntimeError("surrogate crashed")

    results, log = run_gated_surrogate_pipeline(
        [spec()], surrogate, lambda _: {"values": {"u": 0.75}}
    )
    assert results[0]["verdict"] == "ABSTAIN"
    assert results[0]["values"]["u"] == 0.75
    assert log[0]["surrogate_error"] == "RuntimeError: surrogate crashed"


def test_oracle_reference_failure_is_not_retried():
    calls = {"reference": 0}

    def reference(_):
        calls["reference"] += 1
        raise RuntimeError("oracle unavailable")

    results, log = run_gated_surrogate_pipeline(
        [spec()], lambda _: {"values": {"u": 1.0}}, reference,
        evidence_mode="reference_oracle"
    )
    assert results[0]["verdict"] == "ABSTAIN"
    assert results[0]["fallback_status"] == "failed"
    assert calls["reference"] == 1
    assert log[0]["reference_call_count"] == 1


def test_two_member_truss_pipeline_checks_displacement_force_and_reactions():
    step = PipelineStepSpec(
        step_id="truss-001",
        payload={"span": 2.0, "rise": 1.0, "EA": 1_000_000.0, "load": 10_000.0},
        required_quantities=("u", "N", "R"),
        allowable_bounds={"u": 1e-3, "N": 100.0, "R": 20.0},
        units={"u": "m", "N": "N", "R": "N"},
    )
    reference_calls = {"count": 0}

    def reference(specification):
        reference_calls["count"] += 1
        return two_member_truss_reference(specification.payload)

    results, log = run_gated_surrogate_pipeline(
        [step],
        make_two_member_truss_surrogate({"u": 0.001, "N": 0.01, "R": 0.002}),
        reference,
        evidence_mode="reference_oracle",
        initial_state=GHRSScaleHorizonState(slack_min=0.0, drift_max=100.0),
    )
    assert results[0]["verdict"] == "PASS"
    assert set(results[0]["values"]) == {"u", "N", "R"}
    assert reference_calls["count"] == 1
    assert log[0]["normalized_errors"].keys() == {"u", "N", "R"}


def test_failed_reset_does_not_advance_horizon_or_clear_resources():
    initial = GHRSScaleHorizonState(slack=0.6, cumulative_drift=0.1)

    def surrogate(_):
        return {"values": {"u": 1.0}, "witnesses": [witness()]}

    def reference(_):
        raise RuntimeError("cannot establish reference anchor")

    results, log = run_gated_surrogate_pipeline(
        [spec(ceiling=True)], surrogate, reference, initial_state=initial
    )
    assert results[0]["verdict"] == "GHRS_RESET"
    assert results[0]["fallback_status"] == "failed"
    assert results[0]["reset_status"] == "failed"
    assert results[0]["horizon_id_before"] == 0
    assert results[0]["horizon_id_after"] == 0
    assert log[0]["slack_after"] == 0.6
    assert log[0]["cumulative_drift_after"] == 0.1
    assert log[0]["anchor_digest_after"] is None
