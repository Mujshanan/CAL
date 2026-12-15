"""Content-addressed bundles and supervised subprocess execution for CAL-009.

Filesystem permissions are best-effort controls, not immutable storage or a security
boundary against the staging-directory owner, privileged users, or a compromised OS.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Mapping, Sequence

from .contracts import content_hash

_BUNDLE_SCHEMA = 1


@dataclass(frozen=True, slots=True)
class BundleFile:
    path: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True, slots=True)
class StagedBundle:
    bundle_hash: str
    path: Path
    files: tuple[BundleFile, ...]
    binding_hash: str | None = None

    @property
    def manifest(self) -> dict[str, Any]:
        return {
            "schema_version": _BUNDLE_SCHEMA,
            "bundle_hash": self.bundle_hash,
            "binding_hash": self.binding_hash,
            "files": [
                {"path": item.path, "sha256": item.sha256, "size_bytes": item.size_bytes}
                for item in self.files
            ],
        }

    def verify(self, *, require_read_only: bool = True) -> tuple[str, ...]:
        errors: list[str] = []
        if self.path.is_symlink() or not self.path.is_dir():
            return ("staged bundle root is missing, not a directory, or a symlink",)
        expected = {item.path: item for item in self.files}
        actual: set[str] = set()
        for candidate in self.path.rglob("*"):
            relative = candidate.relative_to(self.path).as_posix()
            if candidate.is_symlink():
                errors.append(f"symlink found in staged bundle: {relative}")
                continue
            if candidate.is_file():
                actual.add(relative)
                item = expected.get(relative)
                if item is None:
                    errors.append(f"unexpected staged file: {relative}")
                    continue
                raw = candidate.read_bytes()
                if len(raw) != item.size_bytes or hashlib.sha256(raw).hexdigest() != item.sha256:
                    errors.append(f"staged file digest mismatch: {relative}")
                if require_read_only and candidate.stat().st_mode & 0o222:
                    errors.append(f"staged file is writable: {relative}")
            elif not candidate.is_dir():
                errors.append(f"unsupported staged filesystem entry: {relative}")
            elif require_read_only and candidate.stat().st_mode & 0o222:
                errors.append(f"staged directory is writable: {relative}")
        if actual != set(expected):
            errors.append("staged bundle file set does not match manifest")
        if require_read_only and self.path.stat().st_mode & 0o222:
            errors.append("staged bundle root is writable")
        calculated = content_hash({
            "schema_version": _BUNDLE_SCHEMA,
            "binding_hash": self.binding_hash,
            "files": [
                {"path": item.path, "sha256": item.sha256, "size_bytes": item.size_bytes}
                for item in self.files
            ],
        })
        if calculated != self.bundle_hash:
            errors.append("bundle manifest hash is invalid")
        return tuple(errors)


class ExecutionBundle:
    """Deterministic content-addressed bundle builder and read-only staging manager."""

    @staticmethod
    def _normalise_path(value: str) -> str:
        if not isinstance(value, str) or not value or "\\" in value:
            raise ValueError("bundle paths must be non-empty POSIX relative paths")
        path = PurePosixPath(value)
        if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
            raise ValueError(f"unsafe bundle path: {value!r}")
        normalised = path.as_posix()
        if normalised in ("", "."):
            raise ValueError("bundle path must identify a file")
        return normalised

    @classmethod
    def create(cls, files: Mapping[str, bytes], *, binding_hash: str | None = None) -> tuple[str, tuple[BundleFile, ...]]:
        if not files:
            raise ValueError("execution bundle must contain at least one file")
        entries: list[BundleFile] = []
        seen: set[str] = set()
        for name, data in files.items():
            relative = cls._normalise_path(name)
            if relative in seen:
                raise ValueError(f"duplicate bundle path: {relative}")
            if not isinstance(data, bytes):
                raise TypeError(f"bundle content for {relative} must be bytes")
            seen.add(relative)
            entries.append(BundleFile(relative, hashlib.sha256(data).hexdigest(), len(data)))
        entries.sort(key=lambda item: item.path)
        bundle_hash = content_hash({
            "schema_version": _BUNDLE_SCHEMA,
            "binding_hash": binding_hash,
            "files": [
                {"path": item.path, "sha256": item.sha256, "size_bytes": item.size_bytes}
                for item in entries
            ],
        })
        return bundle_hash, tuple(entries)

    @classmethod
    def stage(cls, files: Mapping[str, bytes], root: str | Path, *, binding_hash: str | None = None) -> StagedBundle:
        bundle_hash, entries = cls.create(files, binding_hash=binding_hash)
        requested_root = Path(root)
        requested_root.mkdir(parents=True, exist_ok=True)
        if requested_root.is_symlink() or not requested_root.is_dir():
            raise ValueError("staging root must be a regular directory")
        destination_root = requested_root.resolve()
        if destination_root.is_symlink() or not destination_root.is_dir():
            raise ValueError("staging root must be a regular directory")
        destination = destination_root / bundle_hash
        bundle = StagedBundle(bundle_hash, destination, entries, binding_hash)
        if destination.exists():
            errors = bundle.verify()
            if errors:
                raise ValueError("existing content-addressed bundle failed verification: " + "; ".join(errors))
            return bundle

        temporary = Path(tempfile.mkdtemp(prefix=".cal-stage-", dir=destination_root))
        try:
            for name, data in files.items():
                target = temporary.joinpath(*cls._normalise_path(name).split("/"))
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                target.chmod(0o444)
            directories = [p for p in temporary.rglob("*") if p.is_dir()]
            for directory in sorted(directories, key=lambda p: len(p.parts), reverse=True):
                directory.chmod(0o555)
            temporary.chmod(0o555)
            staged = StagedBundle(bundle_hash, temporary, entries, binding_hash)
            errors = staged.verify()
            if errors:
                raise ValueError("newly staged bundle failed verification: " + "; ".join(errors))
            try:
                os.replace(temporary, destination)
            except OSError:
                if destination.exists():
                    existing = StagedBundle(bundle_hash, destination, entries, binding_hash)
                    errors = existing.verify()
                    if errors:
                        raise ValueError("concurrent staged bundle failed verification: " + "; ".join(errors))
                    shutil.rmtree(temporary, ignore_errors=True)
                    return existing
                raise
            return StagedBundle(bundle_hash, destination, entries, binding_hash)
        except Exception:
            try:
                temporary.chmod(0o755)
                for item in temporary.rglob("*"):
                    if item.is_dir():
                        item.chmod(0o755)
                shutil.rmtree(temporary, ignore_errors=True)
            except OSError:
                pass
            raise


@dataclass(frozen=True, slots=True)
class ExecutionReceipt:
    task_id: str
    run_id: str
    bundle_hash: str
    executable_sha256: str
    argv_hash: str
    process_id: int
    return_code: int | None
    timed_out: bool
    termination_action: str
    duration_seconds: float
    stdout_sha256: str
    stderr_sha256: str
    stdout: str
    stderr: str
    bundle_verified_after: bool
    stdout_truncated: bool
    stderr_truncated: bool

    @property
    def status(self) -> str:
        if self.timed_out:
            return "TIMED_OUT"
        return "SUCCEEDED" if self.return_code == 0 else "FAILED"

    def to_payload(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "run_id": self.run_id,
            "bundle_hash": self.bundle_hash,
            "executable_sha256": self.executable_sha256,
            "argv_hash": self.argv_hash,
            "process_id": self.process_id,
            "return_code": self.return_code,
            "timed_out": self.timed_out,
            "termination_action": self.termination_action,
            "duration_seconds": self.duration_seconds,
            "stdout_sha256": self.stdout_sha256,
            "stderr_sha256": self.stderr_sha256,
            "status": self.status,
            "bundle_verified_after": self.bundle_verified_after,
            "stdout_truncated": self.stdout_truncated,
            "stderr_truncated": self.stderr_truncated,
        }


class _BoundedPipeReader(threading.Thread):
    """Drain a child pipe fully while retaining only a bounded prefix."""

    def __init__(self, stream: Any, limit: int):
        super().__init__(daemon=True)
        self.stream = stream
        self.limit = limit
        self.data = bytearray()
        self.truncated = False
        self.digest = hashlib.sha256()

    def run(self) -> None:
        while True:
            read = getattr(self.stream, "read1", self.stream.read)
            chunk = read(65536)
            if not chunk:
                break
            self.digest.update(chunk)
            remaining = max(0, self.limit - len(self.data))
            if remaining:
                self.data.extend(chunk[:remaining])
            if len(chunk) > remaining:
                self.truncated = True


class SupervisedProcessRunner:
    """Launch an explicit command as a child process and capture a bound receipt."""

    def __init__(self, *, ledger: Any | None = None, output_limit_bytes: int = 1_000_000):
        if output_limit_bytes < 0:
            raise ValueError("output_limit_bytes must be non-negative")
        self.ledger = ledger
        self.output_limit_bytes = output_limit_bytes

    @staticmethod
    def _terminate(process: subprocess.Popen[bytes]) -> str:
        if process.poll() is not None:
            return "already_exited"
        if os.name == "posix":
            try:
                os.killpg(process.pid, signal.SIGKILL)
                return "process_group_killed"
            except ProcessLookupError:
                return "already_exited"
        process.kill()
        return "process_killed"

    def run(
        self,
        bundle: StagedBundle,
        command: Sequence[str],
        *,
        task_id: str,
        run_id: str,
        timeout_seconds: float = 60.0,
        env: Mapping[str, str] | None = None,
        evidence_context: Mapping[str, Any] | None = None,
    ) -> ExecutionReceipt:
        if not task_id.strip() or not run_id.strip():
            raise ValueError("task_id and run_id must not be empty")
        if not command or any(not isinstance(part, str) or not part for part in command):
            raise ValueError("command must be a non-empty sequence of non-empty strings")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        errors = bundle.verify()
        if errors:
            raise ValueError("bundle rejected before launch: " + "; ".join(errors))

        executable = shutil.which(command[0]) if not Path(command[0]).is_absolute() else command[0]
        if executable is None:
            raise FileNotFoundError(f"execution command not found: {command[0]}")
        executable_path = Path(executable).resolve(strict=True)
        if executable_path.is_symlink() or not executable_path.is_file():
            raise ValueError("execution command must resolve to a regular executable file")
        executable_hash = hashlib.sha256(executable_path.read_bytes()).hexdigest()
        argv = [str(executable_path), *command[1:]]
        argv_hash = content_hash(argv)
        safe_env = {"PATH": os.defpath, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8"}
        if os.name == "nt" and "SystemRoot" in os.environ:
            safe_env["SystemRoot"] = os.environ["SystemRoot"]
        if env is not None:
            for key, value in env.items():
                if not isinstance(key, str) or not isinstance(value, str) or not key or "=" in key:
                    raise ValueError("environment overrides must be string key/value pairs")
                safe_env[key] = value

        if self.ledger is not None:
            self.ledger.append(
                event_type="cal.bundle.staged",
                aggregate_id=task_id,
                payload={"task_id": task_id, "run_id": run_id, **dict(evidence_context or {}), **bundle.manifest},
            )

        started = time.monotonic()
        kwargs: dict[str, Any] = {}
        if os.name == "posix":
            kwargs["start_new_session"] = True
        elif os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        process = subprocess.Popen(
            argv, cwd=bundle.path, env=safe_env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=False, **kwargs,
        )
        if self.ledger is not None:
            try:
                self.ledger.append(
                    event_type="cal.process.started",
                    aggregate_id=task_id,
                    payload={
                        "task_id": task_id, "run_id": run_id,
                        **dict(evidence_context or {}),
                        "bundle_hash": bundle.bundle_hash,
                        "executable_sha256": executable_hash,
                        "argv_hash": argv_hash, "process_id": process.pid,
                    },
                )
            except Exception:
                self._terminate(process)
                process.communicate()
                raise

        stdout_reader = _BoundedPipeReader(process.stdout, self.output_limit_bytes)
        stderr_reader = _BoundedPipeReader(process.stderr, self.output_limit_bytes)
        stdout_reader.start()
        stderr_reader.start()
        timed_out = False
        termination_action = "none"
        try:
            process.wait(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            termination_action = self._terminate(process)
            process.wait()
        stdout_reader.join()
        stderr_reader.join()
        duration = time.monotonic() - started
        post_errors = bundle.verify()
        stdout_hash = stdout_reader.digest.hexdigest()
        stderr_hash = stderr_reader.digest.hexdigest()
        receipt = ExecutionReceipt(
            task_id=task_id, run_id=run_id, bundle_hash=bundle.bundle_hash,
            executable_sha256=executable_hash, argv_hash=argv_hash,
            process_id=process.pid, return_code=process.returncode,
            timed_out=timed_out, termination_action=termination_action,
            duration_seconds=duration, stdout_sha256=stdout_hash,
            stderr_sha256=stderr_hash,
            stdout=bytes(stdout_reader.data).decode("utf-8", errors="replace"),
            stderr=bytes(stderr_reader.data).decode("utf-8", errors="replace"),
            bundle_verified_after=not post_errors,
            stdout_truncated=stdout_reader.truncated,
            stderr_truncated=stderr_reader.truncated,
        )
        if self.ledger is not None:
            payload = receipt.to_payload()
            payload.update(dict(evidence_context or {}))
            payload["bundle_verification_errors"] = list(post_errors)
            self.ledger.append(
                event_type="cal.process.completed",
                aggregate_id=task_id,
                payload=payload,
            )
        return receipt
