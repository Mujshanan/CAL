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
