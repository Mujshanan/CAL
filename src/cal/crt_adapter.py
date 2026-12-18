"""Pinned Rust CRT sidecar adapter into CAL's authoritative evidence ledger.

The sidecar is treated as an executable dependency, not as a final authority.
Its exact binary digest must come from a trusted deployment pin. The adapter
checks the response bindings again and records only an eligibility/commit event;
it never emits a CAL PASS or release authorization.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import selectors
import signal
import stat
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from .contracts import content_hash
from .ledger import EvidenceLedger, LedgerEvent, LedgerVerification


class CRTTransferRejected(RuntimeError):
    """The CRT sidecar or durable ledger boundary rejected a transfer."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class CRTTransferCommit:
    event: LedgerEvent
    verifier_sha256: str
    ledger_verification: LedgerVerification

    @property
    def ledger_closed(self) -> bool:
        return self.ledger_verification.valid


def _without(value: Mapping[str, Any], *keys: str) -> dict[str, Any]:
    return {key: item for key, item in value.items() if key not in keys}


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
    )


def _kill_sidecar_process(process: subprocess.Popen[bytes]) -> None:
    if os.name == "posix":
        try:
            # Kill the process group even if the direct child already exited;
            # descendants may still hold the output pipe open.
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    elif process.poll() is None:
        process.kill()
    process.wait()


def _run_pinned_sidecar(
    vector: Mapping[str, Any],
    *,
    verifier_binary: str | Path | None,
    expected_binary_sha256: str,
    timeout_seconds: float,
) -> tuple[dict[str, Any], str]:
    if not isinstance(timeout_seconds, (int, float)) or isinstance(timeout_seconds, bool) or not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise CRTTransferRejected("INVALID_VERIFIER_TIMEOUT")
    encoded = json.dumps(
        dict(vector),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    request_bytes = encoded.encode("utf-8")
    if len(request_bytes) > 1_000_000:
        raise CRTTransferRejected("CRT_REQUEST_TOO_LARGE")

    # Linux /proc/self/fd execution binds exec to the already-open inode.
    # Fail closed elsewhere rather than falling back to a path-based TOCTOU.
    if sys.platform != "linux" or not Path("/proc/self/fd").is_dir():
        raise CRTTransferRejected("FD_PINNED_EXEC_UNSUPPORTED")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        executable_fd = os.open(Path(verifier_binary), flags)
    except OSError as exc:
        raise CRTTransferRejected("VERIFIER_BINARY_NOT_REGULAR_FILE") from exc

    process: subprocess.Popen[bytes] | None = None
    try:
        before_stat = os.fstat(executable_fd)
        if not stat.S_ISREG(before_stat.st_mode):
            raise CRTTransferRejected("VERIFIER_BINARY_NOT_REGULAR_FILE")
        if not (before_stat.st_mode & 0o111):
            raise CRTTransferRejected("VERIFIER_BINARY_NOT_EXECUTABLE")

        def digest_fd(fd: int) -> str:
            digest = hashlib.sha256()
            offset = 0
            while True:
                chunk = os.pread(fd, 1024 * 1024, offset)
                if not chunk:
                    break
                digest.update(chunk)
                offset += len(chunk)
            return digest.hexdigest()

        actual_digest = digest_fd(executable_fd)
        if not _is_sha256(expected_binary_sha256) or actual_digest != expected_binary_sha256:
            raise CRTTransferRejected("VERIFIER_BINARY_TRUST_PIN_MISMATCH")
        pinned_exec_path = f"/proc/self/fd/{executable_fd}"
        stdout = bytearray()
        with tempfile.TemporaryDirectory(prefix="cal-crt-sidecar-") as workdir:
            with tempfile.TemporaryFile(mode="w+b") as request_file:
                request_file.write(request_bytes)
                request_file.seek(0)
                process = subprocess.Popen(
                    [pinned_exec_path],
                    stdin=request_file,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    cwd=workdir,
                    env={"LANG": "C", "LC_ALL": "C"},
                    close_fds=True,
                    pass_fds=(executable_fd,),
                    shell=False,
                    start_new_session=True,
                )
                assert process.stdout is not None
                deadline = time.monotonic() + timeout_seconds
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    while selector.get_map():
                        remaining = deadline - time.monotonic()
                        if remaining <= 0 or not selector.select(remaining):
                            _kill_sidecar_process(process)
                            raise CRTTransferRejected("VERIFIER_SIDECAR_TIMEOUT")
                        chunk = os.read(
                            process.stdout.fileno(),
                            min(8192, 65_537 - len(stdout)),
                        )
                        if not chunk:
                            selector.unregister(process.stdout)
                            break
                        stdout.extend(chunk)
                        if len(stdout) > 65_536:
                            _kill_sidecar_process(process)
                            raise CRTTransferRejected("VERIFIER_SIDECAR_OUTPUT_TOO_LARGE")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    _kill_sidecar_process(process)
                    raise CRTTransferRejected("VERIFIER_SIDECAR_TIMEOUT")
                try:
                    return_code = process.wait(timeout=remaining)
                except subprocess.TimeoutExpired as exc:
                    _kill_sidecar_process(process)
                    raise CRTTransferRejected("VERIFIER_SIDECAR_TIMEOUT") from exc

        after_stat = os.fstat(executable_fd)
        if (
            (before_stat.st_dev, before_stat.st_ino, before_stat.st_size, before_stat.st_mtime_ns)
            != (after_stat.st_dev, after_stat.st_ino, after_stat.st_size, after_stat.st_mtime_ns)
            or digest_fd(executable_fd) != actual_digest
        ):
            raise CRTTransferRejected("VERIFIER_BINARY_CHANGED_DURING_EXECUTION")
        if return_code != 0:
            raise CRTTransferRejected("VERIFIER_SIDECAR_NONZERO_EXIT")
        try:
            result = json.loads(stdout.decode("utf-8", errors="strict"))
        except (TypeError, ValueError) as exc:
            raise CRTTransferRejected("VERIFIER_SIDECAR_OUTPUT_INVALID_JSON") from exc
        if not isinstance(result, dict):
            raise CRTTransferRejected("VERIFIER_SIDECAR_OUTPUT_NOT_OBJECT")
        return result, actual_digest
    except CRTTransferRejected:
        raise
    except (OSError, UnicodeError, ValueError) as exc:
        raise CRTTransferRejected("VERIFIER_SIDECAR_EXECUTION_FAILED") from exc
    finally:
        if process is not None and process.poll() is None:
            _kill_sidecar_process(process)
        os.close(executable_fd)

def verify_and_commit_crt_transfer(
    vector: Mapping[str, Any],
    *,
    verifier_binary: str | Path | None,
    expected_binary_sha256: str,
    ledger: EvidenceLedger,
    timeout_seconds: float = 10.0,
    sandbox_image_ref: str | None = None,
    expected_image_sha256: str | None = None,
    allow_host_execution: bool = False,
) -> CRTTransferCommit:
    """Run the pinned verifier and atomically append an eligible transfer.

    Set sandbox_image_ref and expected_image_sha256 for rootless Podman execution.
    Direct host execution is retained for development/CI compatibility only.
    Both executable and image pins must come from trusted deployment config,
    never from the request, sidecar output, or an untrusted agent.
    """
    if not isinstance(vector, Mapping) or vector.get("schema_version") != "cal-crt/2":
        raise CRTTransferRejected("INVALID_CRT_REQUEST_SCHEMA")
    for field in ("source", "target", "certificate", "decision"):
        if not isinstance(vector.get(field), Mapping):
            raise CRTTransferRejected("INVALID_CRT_REQUEST_SCHEMA")

    if sandbox_image_ref is not None:
        if not _is_sha256(expected_image_sha256):
            raise CRTTransferRejected("SANDBOX_IMAGE_TRUST_PIN_INVALID")
        from .crt_sandbox import CRTSandboxRejected, run_rootless_podman_verifier

        try:
            result, verifier_digest = run_rootless_podman_verifier(
                vector,
                image_ref=sandbox_image_ref,
                expected_image_sha256=expected_image_sha256,
                expected_binary_sha256=expected_binary_sha256,
                timeout_seconds=timeout_seconds,
            )
        except CRTSandboxRejected as exc:
            raise CRTTransferRejected(str(exc)) from exc
    else:
        # Direct host execution requires an explicit development-only opt-in.
        if not allow_host_execution:
            raise CRTTransferRejected("SANDBOX_REQUIRED_FOR_CRT_SIDECAR")
        if verifier_binary is None:
            raise CRTTransferRejected("VERIFIER_BINARY_REQUIRED")
        result, verifier_digest = _run_pinned_sidecar(
            vector,
            verifier_binary=verifier_binary,
            expected_binary_sha256=expected_binary_sha256,
            timeout_seconds=timeout_seconds,
        )
    if result.get("eligibility") != "ELIGIBLE_FOR_LEDGER_COMMIT":
        raise CRTTransferRejected(str(result.get("reason", "TRANSFER_NOT_ELIGIBLE")))
    if set(result) != {
        "eligibility", "reason", "remaining_slack_units", "decision_hash"
    } or result.get("reason") != "ELIGIBLE":
        raise CRTTransferRejected("VERIFIER_RESULT_SCHEMA_INVALID")

    source = vector["source"]
    target = vector["target"]
    certificate = vector["certificate"]
    decision = vector["decision"]
    certificate_hash = certificate.get("certificate_hash")
    decision_hash = decision.get("decision_hash")
    source_revision_hash = content_hash(dict(source))
    target_revision_hash = content_hash(dict(target))

    if not _is_sha256(certificate_hash) or content_hash(
        _without(certificate, "certificate_hash")
    ) != certificate_hash:
        raise CRTTransferRejected("CERTIFICATE_HASH_MISMATCH_AT_ADAPTER")
    if not _is_sha256(decision_hash) or content_hash(
        _without(decision, "decision_hash", "signature_b64")
    ) != decision_hash:
        raise CRTTransferRejected("DECISION_HASH_MISMATCH_AT_ADAPTER")
    if result.get("decision_hash") != decision_hash:
        raise CRTTransferRejected("VERIFIER_DECISION_BINDING_MISMATCH")
    if decision.get("source_certificate_hash") != certificate_hash:
        raise CRTTransferRejected("DECISION_CERTIFICATE_BINDING_MISMATCH")
    if decision.get("source_revision_hash") != source_revision_hash:
        raise CRTTransferRejected("DECISION_SOURCE_REVISION_BINDING_MISMATCH")
    if decision.get("target_revision_hash") != target_revision_hash:
        raise CRTTransferRejected("DECISION_TARGET_REVISION_BINDING_MISMATCH")

    debit = decision.get("debit_units")
    available = certificate.get("remaining_slack_units")
    remaining = result.get("remaining_slack_units")
    if (
        isinstance(debit, bool) or not isinstance(debit, int) or debit <= 0
        or isinstance(available, bool) or not isinstance(available, int)
        or isinstance(remaining, bool) or not isinstance(remaining, int)
        or available < debit or remaining != available - debit
    ):
        raise CRTTransferRejected("VERIFIER_SLACK_BINDING_MISMATCH")

    payload = {
        "source_certificate_hash": certificate_hash,
        "decision_hash": decision_hash,
        "source_revision_hash": source_revision_hash,
        "target_revision_hash": target_revision_hash,
        "debit_units": debit,
        "remaining_slack_units": remaining,
        "verifier_binary_sha256": verifier_digest,
        "verifier_result": result,
    }
    event = ledger._append_crt_transfer_once(
        certificate_hash=certificate_hash,
        decision_hash=decision_hash,
        payload=payload,
    )
    closure = ledger.verify()
    return CRTTransferCommit(
        event=event,
        verifier_sha256=verifier_digest,
        ledger_verification=closure,
    )
