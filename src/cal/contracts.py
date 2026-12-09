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
        if not self.task_id.strip():
            raise ValueError("task_id must not be empty")
        if not self.operation.strip():
            raise ValueError("operation must not be empty")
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


@dataclass(frozen=True, slots=True)
class VerificationResult:
    verdict: Verdict
    verifier_id: str
    reason: str
    evidence: collections.abc.Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.verifier_id.strip():
            raise ValueError("verifier_id must not be empty")
        if not self.reason.strip():
            raise ValueError("verification reason must not be empty")
        _validate_json_value(dict(self.evidence), "evidence")


@dataclass(frozen=True, slots=True)
class RunRecord:
    task_id: str
    input_hash: str
    execution: ExecutionResult
    verification: VerificationResult
    output_hash: str | None
