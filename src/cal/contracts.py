"""Stable, dependency-free contracts for the CAL execution core."""
from __future__ import annotations

import collections.abc
import json
import math
from dataclasses import dataclass, field
from enum import Enum
from hashlib import sha256
from typing import Any


class ExecutionStatus(str, Enum):
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class Verdict(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    ABSTAIN = "ABSTAIN"


def _validate_json_value(value: Any, path: str = "value") -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{path} must be finite")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_json_value(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"{path} keys must be strings")
            _validate_json_value(item, f"{path}.{key}")
        return
    raise TypeError(f"{path} contains unsupported type: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    """Deterministic Python JSON encoding for prototype identity (not RFC 8785 JCS)."""
    _validate_json_value(value)
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def content_hash(value: Any) -> str:
    return sha256(canonical_json(value).encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class TaskSpec:
    task_id: str
    operation: str
    inputs: collections.abc.Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.task_id, str) or not self.task_id.strip():
            raise ValueError("task_id must be a non-empty string")
        if not isinstance(self.operation, str) or not self.operation.strip():
            raise ValueError("operation must be a non-empty string")
        if not isinstance(self.inputs, collections.abc.Mapping):
            raise TypeError("inputs must be a mapping")
        copied = json.loads(canonical_json(dict(self.inputs)))
        object.__setattr__(self, "inputs", copied)

    @property
    def input_hash(self) -> str:
        return content_hash(dict(self.inputs))


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    status: ExecutionStatus
    output: collections.abc.Mapping[str, Any] | None = None
    error_code: str | None = None
    error_message: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.status, ExecutionStatus):
            raise TypeError("status must be an ExecutionStatus")
        if self.output is not None:
            if not isinstance(self.output, collections.abc.Mapping):
                raise TypeError("output must be a mapping or None")
            copied = json.loads(canonical_json(dict(self.output)))
            object.__setattr__(self, "output", copied)
        for field_name in ("error_code", "error_message"):
            value = getattr(self, field_name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{field_name} must be a non-empty string or None")


@dataclass(frozen=True, slots=True)
class VerificationResult:
    verdict: Verdict
    verifier_id: str
    reason: str
    evidence: collections.abc.Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.verdict, Verdict):
            raise TypeError("verdict must be a Verdict")
        if not isinstance(self.verifier_id, str) or not self.verifier_id.strip():
            raise ValueError("verifier_id must be a non-empty string")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("reason must be a non-empty string")
        if not isinstance(self.evidence, collections.abc.Mapping):
            raise TypeError("evidence must be a mapping")
        copied = json.loads(canonical_json(dict(self.evidence)))
        object.__setattr__(self, "evidence", copied)


@dataclass(frozen=True, slots=True)
class RunRecord:
    task_id: str
    input_hash: str
    execution: ExecutionResult
    verification: VerificationResult
    output_hash: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.task_id, str) or not self.task_id.strip():
            raise ValueError("task_id must be a non-empty string")
        for field_name, value in (("input_hash", self.input_hash), ("output_hash", self.output_hash)):
            if value is None and field_name == "output_hash":
                continue
            if not isinstance(value, str) or len(value) != 64 or any(
                character not in "0123456789abcdef" for character in value
            ):
                raise ValueError(f"{field_name} must be a lowercase SHA-256 digest")
        if not isinstance(self.execution, ExecutionResult):
            raise TypeError("execution must be an ExecutionResult")
        if not isinstance(self.verification, VerificationResult):
            raise TypeError("verification must be a VerificationResult")
