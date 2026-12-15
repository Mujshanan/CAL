from cal import (
    CALEngine,
    ExecutionStatus,
    RegistryExecutor,
    TaskSpec,
    Verdict,
    VerificationResult,
)


class AcceptingVerifier:
    verifier_id = "test.independent"

    def verify(self, task, output):
        assert task.operation == "sum"
        return VerificationResult(
            verdict=Verdict.PASS,
            verifier_id=self.verifier_id,
            reason="Independent test oracle confirmed the expected sum.",
            evidence={"expected": 5, "observed": output["value"]},
        )


def test_registered_operation_and_independent_verification():
    engine = CALEngine(RegistryExecutor({"sum": lambda x: {"value": x["a"] + x["b"]}}))
    record = engine.run(TaskSpec("t-001", "sum", {"a": 2, "b": 3}), AcceptingVerifier())
    assert record.execution.status is ExecutionStatus.SUCCEEDED
    assert record.verification.verdict is Verdict.PASS
    assert record.output_hash


def test_execution_success_without_verifier_abstains():
    engine = CALEngine(RegistryExecutor({"sum": lambda x: {"value": x["a"] + x["b"]}}))
    record = engine.run(TaskSpec("t-002", "sum", {"a": 2, "b": 3}), None)
    assert record.execution.status is ExecutionStatus.SUCCEEDED
    assert record.verification.verdict is Verdict.ABSTAIN


def test_unknown_operation_does_not_execute_and_abstains():
    engine = CALEngine(RegistryExecutor({}))
    record = engine.run(TaskSpec("t-003", "unregistered", {}), AcceptingVerifier())
    assert record.execution.status is ExecutionStatus.FAILED
    assert record.verification.verdict is Verdict.ABSTAIN
    assert record.output_hash is None


def test_handler_exception_is_not_misreported_as_infeasible():
    def broken(_):
        raise RuntimeError("solver unavailable")

    engine = CALEngine(RegistryExecutor({"broken": broken}))
    record = engine.run(TaskSpec("t-004", "broken", {}), AcceptingVerifier())
    assert record.execution.status is ExecutionStatus.FAILED
    assert record.execution.error_code == "OPERATION_FAILED"
    assert record.verification.verdict is Verdict.ABSTAIN


def test_non_finite_inputs_rejected():
    import pytest

    with pytest.raises(ValueError):
        TaskSpec("t-005", "sum", {"bad": float("nan")})


def test_task_input_is_detached_from_caller_mutation():
    original = {"nested": {"x": 1}}
    task = TaskSpec("t-006", "noop", original)
    original["nested"]["x"] = 9
    assert task.inputs["nested"]["x"] == 1


def test_result_contracts_reject_untyped_status_and_verdict():
    import pytest
    from cal import ExecutionResult, VerificationResult

    with pytest.raises(TypeError, match="ExecutionStatus"):
        ExecutionResult(status="SUCCEEDED")
    with pytest.raises(TypeError, match="Verdict"):
        VerificationResult(verdict="PASS", verifier_id="v", reason="checked")


def test_result_evidence_and_output_are_detached_from_caller_mutation():
    from cal import ExecutionResult, ExecutionStatus, VerificationResult

    output = {"nested": {"value": 1}}
    result = ExecutionResult(status=ExecutionStatus.SUCCEEDED, output=output)
    output["nested"]["value"] = 99
    assert result.output["nested"]["value"] == 1

    evidence = {"nested": {"value": 2}}
    verification = VerificationResult(
        verdict=Verdict.PASS, verifier_id="v", reason="checked", evidence=evidence
    )
    evidence["nested"]["value"] = 99
    assert verification.evidence["nested"]["value"] == 2


def test_result_contracts_reject_non_json_payloads():
    import pytest
    from cal import ExecutionResult, ExecutionStatus

    with pytest.raises(ValueError, match="finite"):
        ExecutionResult(status=ExecutionStatus.SUCCEEDED, output={"x": float("nan")})
