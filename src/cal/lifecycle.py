"""Explicit task lifecycle and adapter capability contracts for CAL-002."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from .contracts import _validate_json_value


class TaskState(str, Enum):
    CREATED = "CREATED"
    VALIDATED = "VALIDATED"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


TERMINAL_STATES = frozenset(
    {TaskState.SUCCEEDED, TaskState.FAILED, TaskState.CANCELLED}
)


@dataclass(frozen=True, slots=True)
class AdapterCapabilities:
    """Declared adapter behavior; declarations do not prove runtime enforcement."""

    adapter_id: str
    operation: str
    idempotent: bool = False
    supports_timeout: bool = False
    supports_cancellation: bool = False
    retryable_error_codes: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if not self.adapter_id.strip() or not self.operation.strip():
            raise ValueError("adapter_id and operation must not be empty")
        if any(not code.strip() for code in self.retryable_error_codes):
            raise ValueError("retryable error codes must not be empty strings")
        if self.retryable_error_codes and not self.idempotent:
            raise ValueError("retryable adapters must declare idempotency")


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    max_attempts: int = 1

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")


@dataclass(frozen=True, slots=True)
class LifecycleEvent:
    sequence: int
    task_id: str
    from_state: TaskState | None
    to_state: TaskState
    reason: str
    attempt: int
    details: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.sequence < 0 or self.attempt < 0:
            raise ValueError("sequence and attempt must be non-negative")
        _validate_json_value(self.details, "event.details")


class InvalidTransition(ValueError):
    """Raised when a lifecycle transition is not permitted."""


class TaskLifecycle:
    """In-memory state machine; durable event storage is deliberately out of scope."""

    def __init__(self, task_id: str, operation: str):
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValueError("task_id must be a non-empty string")
        if not isinstance(operation, str) or not operation.strip():
            raise ValueError("operation must be a non-empty string")
        self.task_id = task_id
        self.operation = operation
        self.state = TaskState.CREATED
        self.attempt = 0
        self._events: list[LifecycleEvent] = [
            LifecycleEvent(
                sequence=0,
                task_id=task_id,
                from_state=None,
                to_state=TaskState.CREATED,
                reason="Task lifecycle created.",
                attempt=0,
                details={"operation": operation},
            )
        ]

    @property
    def events(self) -> tuple[LifecycleEvent, ...]:
        return tuple(self._events)

    @property
    def is_terminal(self) -> bool:
        return self.state in TERMINAL_STATES

    def _transition(
        self,
        target: TaskState,
        reason: str,
        *,
        details: dict[str, Any] | None = None,
        allow_terminal_source: bool = False,
    ) -> None:
        if self.is_terminal and not allow_terminal_source:
            raise InvalidTransition(f"task is terminal in state {self.state.value}")
        event = LifecycleEvent(
            sequence=len(self._events),
            task_id=self.task_id,
            from_state=self.state,
            to_state=target,
            reason=reason,
            attempt=self.attempt,
            details=details or {},
        )
        self._events.append(event)
        self.state = target

    def validate(self, reason: str = "Task validation passed.") -> None:
        if self.state is not TaskState.CREATED:
            raise InvalidTransition("only CREATED tasks can be validated")
        self._transition(TaskState.VALIDATED, reason)

    def enqueue(self, reason: str = "Task queued for execution.") -> None:
        if self.state is not TaskState.VALIDATED:
            raise InvalidTransition("only VALIDATED tasks can be queued")
        self._transition(TaskState.QUEUED, reason)

    def start(self, reason: str = "Execution attempt started.") -> None:
        if self.state is not TaskState.QUEUED:
            raise InvalidTransition("only QUEUED tasks can start")
        self.attempt += 1
        self._transition(TaskState.RUNNING, reason)

    def succeed(
        self,
        reason: str = "Execution completed successfully.",
        *,
        output_hash: str | None = None,
    ) -> None:
        if self.state is not TaskState.RUNNING:
            raise InvalidTransition("only RUNNING tasks can succeed")
        self._transition(
            TaskState.SUCCEEDED,
            reason,
            details={"output_hash": output_hash} if output_hash else {},
        )

    def fail(
        self,
        error_code: str,
        reason: str,
        *,
        adapter: AdapterCapabilities,
        retry_policy: RetryPolicy,
    ) -> bool:
        """Record failure; retry only for the adapter bound to this task and its policy."""
        if self.state is not TaskState.RUNNING:
            raise InvalidTransition("only RUNNING tasks can fail")
        if not isinstance(error_code, str) or not error_code.strip():
            raise ValueError("error_code must not be empty")
        if adapter.operation != self.operation:
            raise InvalidTransition("adapter operation does not match task operation")
        retry = (
            adapter.idempotent
            and error_code in adapter.retryable_error_codes
            and self.attempt < retry_policy.max_attempts
        )
        self._transition(
            TaskState.FAILED,
            reason,
            details={
                "adapter_id": adapter.adapter_id,
                "operation": adapter.operation,
                "error_code": error_code,
                "retry_scheduled": retry,
            },
        )
        if retry:
            self._transition(
                TaskState.QUEUED,
                "Retry authorized by adapter declaration and retry policy.",
                details={"after_attempt": self.attempt, "adapter_id": adapter.adapter_id},
                allow_terminal_source=True,
            )
        return retry

    def cancel(self, reason: str = "Cancellation acknowledged.") -> None:
        if self.state not in {
            TaskState.CREATED,
            TaskState.VALIDATED,
            TaskState.QUEUED,
        }:
            raise InvalidTransition(
                "only tasks not yet running can be cancelled by the lifecycle controller"
            )
        self._transition(TaskState.CANCELLED, reason)

    def record_adapter_timeout(self, adapter: AdapterCapabilities) -> None:
        """Record a timeout reported by a matching adapter that declares timeout support."""
        if not adapter.supports_timeout:
            raise InvalidTransition("adapter does not declare timeout support")
        if adapter.operation != self.operation:
            raise InvalidTransition("adapter operation does not match task operation")
        if self.state is not TaskState.RUNNING:
            raise InvalidTransition("timeout can only be recorded for a RUNNING task")
        self._transition(
            TaskState.FAILED,
            "Adapter reported execution timeout.",
            details={
                "adapter_id": adapter.adapter_id,
                "operation": adapter.operation,
                "error_code": "EXECUTION_TIMEOUT",
                "retry_scheduled": False,
            },
        )
