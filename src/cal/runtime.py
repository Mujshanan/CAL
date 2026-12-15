"""Best-effort measured process and callable identity for CAL-008.

This is an in-process measurement, not a hardware/OS root of trust. Local paths are
retained only for remeasurement and are excluded from durable evidence.
"""
from __future__ import annotations

import hashlib
import inspect
import marshal
import os
import platform
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .contracts import content_hash


@dataclass(frozen=True, slots=True)
class RuntimeFileMeasurement:
    role: str
    path: str
    sha256: str
    code_sha256: str | None


@dataclass(frozen=True, slots=True)
class RuntimeVerification:
    valid: bool
    bundle_hash: str
    errors: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RuntimeAttestation:
    artifact_attestation_hash: str
    runtime_facts: Mapping[str, Any]
    files: tuple[RuntimeFileMeasurement, ...]
    bundle_hash: str

    @staticmethod
    def _file_measurement(role: str, target: Any) -> RuntimeFileMeasurement:
        function = target
        if not inspect.isclass(function) and hasattr(target, "verify"):
            function = target.verify
        if inspect.isclass(function):
            module_name = getattr(function, "__module__", None)
            code = None
        else:
            if not inspect.isfunction(function) and not inspect.ismethod(function):
                function = getattr(target, "__call__", None)
            if function is None:
                raise ValueError(f"{role} runtime target has no inspectable callable")
            module_name = getattr(function, "__module__", None)
            code = getattr(function, "__code__", None)
        module = sys.modules.get(module_name) if module_name else None
        source_path = getattr(module, "__file__", None) or inspect.getsourcefile(function)
        if not source_path:
            raise ValueError(f"{role} runtime module has no measurable source file")
        path = Path(source_path).resolve()
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"{role} runtime source must be a regular file")
        raw = path.read_bytes()
        code_hash = (
            hashlib.sha256(marshal.dumps(code)).hexdigest()
            if code is not None else None
        )
        return RuntimeFileMeasurement(
            role=role,
            path=str(path),
            sha256=hashlib.sha256(raw).hexdigest(),
            code_sha256=code_hash,
        )

    @classmethod
    def capture(
        cls,
        *,
        artifact_attestation_hash: str,
        executor: Any,
        operation: str,
        verifier: Any | None,
    ) -> RuntimeAttestation:
        if not artifact_attestation_hash.strip():
            raise ValueError("artifact_attestation_hash must not be empty")
        handler = getattr(executor, "handlers", {}).get(operation)
        runtime_files = [cls._file_measurement("executor", type(executor))]
        if handler is not None:
            runtime_files.append(cls._file_measurement("handler", handler))
        if verifier is not None:
            runtime_files.append(cls._file_measurement("verifier", verifier))
        executable = Path(sys.executable).resolve()
        if executable.is_symlink() or not executable.is_file():
            raise ValueError("Python executable must be a measurable regular file")
        executable_hash = hashlib.sha256(executable.read_bytes()).hexdigest()
        facts = {
            "python_executable_sha256": executable_hash,
            "python_version": sys.version,
            "python_implementation": sys.implementation.name,
            "python_cache_tag": sys.implementation.cache_tag,
            "platform_system": platform.system(),
            "platform_release": platform.release(),
            "platform_machine": platform.machine(),
            "process_id": os.getpid(),
            "executor_type": f"{type(executor).__module__}.{type(executor).__qualname__}",
            "operation": operation,
            "handler_registered": handler is not None,
            "verifier_type": (
                f"{type(verifier).__module__}.{type(verifier).__qualname__}"
                if verifier is not None else None
            ),
        }
        payload = {
            "artifact_attestation_hash": artifact_attestation_hash,
            "runtime_facts": facts,
            "files": [
                {
                    "role": item.role,
                    "sha256": item.sha256,
                    "code_sha256": item.code_sha256,
                }
                for item in runtime_files
            ],
        }
        return cls(
            artifact_attestation_hash=artifact_attestation_hash,
            runtime_facts=facts,
            files=tuple(runtime_files),
            bundle_hash=content_hash(payload),
        )

    @property
    def file_hashes(self) -> dict[str, str]:
        return {item.role: item.sha256 for item in self.files}

    def verify(
        self,
        *,
        artifact_attestation_hash: str,
        executor: Any,
        operation: str,
        verifier: Any | None,
    ) -> RuntimeVerification:
        errors: list[str] = []
        if artifact_attestation_hash != self.artifact_attestation_hash:
            errors.append("runtime attestation is bound to a different artifact set")
        try:
            current = self.capture(
                artifact_attestation_hash=artifact_attestation_hash,
                executor=executor,
                operation=operation,
                verifier=verifier,
            )
        except (OSError, ValueError, TypeError) as exc:
            return RuntimeVerification(False, self.bundle_hash, (str(exc),))
        if current.bundle_hash != self.bundle_hash:
            errors.append("measured runtime or callable identity changed")
        return RuntimeVerification(not errors, self.bundle_hash, tuple(errors))
