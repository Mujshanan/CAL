import pytest

from cal.lifecycle import (
    AdapterCapabilities,
    InvalidTransition,
    RetryPolicy,
    TaskLifecycle,
    TaskState,
)


def ready_task(task_id="life-1"):
    task = TaskLifecycle(task_id, "solve")
    task.validate()
    task.enqueue()
    return task


def test_lifecycle_records_ordered_events_and_success():
    task = ready_task()
    task.start()
    task.succeed(output_hash="abc123")
    assert task.state is TaskState.SUCCEEDED
    assert [event.sequence for event in task.events] == list(range(5))
    assert task.events[-1].details["output_hash"] == "abc123"


def test_invalid_transition_is_rejected():
    task = TaskLifecycle("life-2", "solve")
    with pytest.raises(InvalidTransition):
        task.start()


def test_terminal_state_cannot_be_reopened():
    task = ready_task()
    task.start()
    task.succeed()
    with pytest.raises(InvalidTransition):
        task.cancel()


def test_retry_requires_idempotency_and_declared_retryable_error():
    task = ready_task()
    task.start()
    adapter = AdapterCapabilities(
        adapter_id="solver.adapter",
        operation="solve",
        idempotent=True,
        retryable_error_codes=frozenset({"TRANSIENT_IO"}),
    )
    retry = task.fail(
        "TRANSIENT_IO",
        "temporary service interruption",
        adapter=adapter,
        retry_policy=RetryPolicy(max_attempts=2),
    )
    assert retry is True
    assert task.state is TaskState.QUEUED
    task.start()
    assert task.attempt == 2


def test_non_idempotent_adapter_cannot_be_configured_for_retry():
    with pytest.raises(ValueError):
        AdapterCapabilities(
            adapter_id="unsafe.adapter",
            operation="mutate",
            retryable_error_codes=frozenset({"TEMP"}),
        )


def test_retry_limit_is_enforced():
    task = ready_task()
    task.start()
    adapter = AdapterCapabilities(
        adapter_id="solver.adapter",
        operation="solve",
        idempotent=True,
        retryable_error_codes=frozenset({"TEMP"}),
    )
    assert task.fail(
        "TEMP", "first failure", adapter=adapter, retry_policy=RetryPolicy(1)
    ) is False
    assert task.state is TaskState.FAILED


def test_unlisted_error_is_not_retried():
    task = ready_task()
    task.start()
    adapter = AdapterCapabilities(
        adapter_id="solver.adapter",
        operation="solve",
        idempotent=True,
        retryable_error_codes=frozenset({"TEMP"}),
    )
    assert task.fail(
        "INVALID_MODEL", "invalid input", adapter=adapter, retry_policy=RetryPolicy(3)
    ) is False


def test_adapter_operation_must_match_task_before_retry():
    task = ready_task()
    task.start()
    wrong_adapter = AdapterCapabilities(
        adapter_id="wrong.adapter",
        operation="delete",
        idempotent=True,
        retryable_error_codes=frozenset({"TEMP"}),
    )
    with pytest.raises(InvalidTransition):
        task.fail(
            "TEMP", "adapter mismatch", adapter=wrong_adapter, retry_policy=RetryPolicy(2)
        )


def test_queued_task_can_be_cancelled():
    task = ready_task()
    task.cancel("Cancelled before dispatch.")
    assert task.state is TaskState.CANCELLED
    assert task.is_terminal


def test_running_task_cancellation_is_not_claimed_by_controller():
    task = ready_task()
    task.start()
    with pytest.raises(InvalidTransition):
        task.cancel()


def test_timeout_must_be_reported_by_capable_matching_adapter():
    task = ready_task()
    task.start()
    incapable = AdapterCapabilities("basic", "solve")
    with pytest.raises(InvalidTransition):
        task.record_adapter_timeout(incapable)
    wrong_operation = AdapterCapabilities("bounded", "delete", supports_timeout=True)
    with pytest.raises(InvalidTransition):
        task.record_adapter_timeout(wrong_operation)
    capable = AdapterCapabilities("bounded", "solve", supports_timeout=True)
    task.record_adapter_timeout(capable)
    assert task.state is TaskState.FAILED
    assert task.events[-1].details["error_code"] == "EXECUTION_TIMEOUT"


def test_event_details_reject_non_finite_values():
    task = ready_task()
    with pytest.raises(ValueError):
        task._transition(TaskState.RUNNING, "bad", details={"duration": float("nan")})
