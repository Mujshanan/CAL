"""Rootless Podman execution boundary for the CRT verifier.

This launcher is deliberately fail-closed. It is a deployment primitive, not a
claim that the host is secure: production acceptance still requires exercising
it on each supported Linux host and independently reviewing effective policy.
"""
from __future__ import annotations

import json
import math
import os
import selectors
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Mapping


class CRTSandboxRejected(RuntimeError):
    """The requested CRT sandbox could not be established or completed."""


def _digest(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(c in "0123456789abcdef" for c in value)
    )


def _podman_json(podman: str, *args: str, timeout: float = 5.0) -> Any:
    try:
        result = subprocess.run(
            [podman, *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=timeout,
            env=os.environ.copy(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CRTSandboxRejected("PODMAN_PREFLIGHT_FAILED") from exc
    if result.returncode != 0:
        raise CRTSandboxRejected("PODMAN_PREFLIGHT_FAILED")
    try:
        return json.loads(result.stdout.decode("utf-8", errors="strict"))
    except (UnicodeError, ValueError) as exc:
        raise CRTSandboxRejected("PODMAN_PREFLIGHT_OUTPUT_INVALID") from exc


def _assert_rootless(podman: str) -> None:
    info = _podman_json(podman, "info", "--format", "json")
    try:
        host = info["host"]
        rootless = host["security"]["rootless"]
        cgroup_version = host["cgroupVersion"]
        controllers = set(host["cgroupControllers"])
    except (TypeError, KeyError) as exc:
        raise CRTSandboxRejected("PODMAN_ROOTLESS_STATUS_UNAVAILABLE") from exc
    if rootless is not True:
        raise CRTSandboxRejected("PODMAN_ROOTLESS_REQUIRED")
    if cgroup_version != "v2" or not {"cpu", "memory", "pids"} <= controllers:
        raise CRTSandboxRejected("PODMAN_RESOURCE_CONTROLLERS_UNAVAILABLE")


def _assert_image_digest(podman: str, image_ref: str, expected_digest: str) -> None:
    if (
        not _digest(expected_digest)
        or not isinstance(image_ref, str)
        or "@sha256:" not in image_ref
        or not image_ref.endswith("@sha256:" + expected_digest)
    ):
        raise CRTSandboxRejected("SANDBOX_IMAGE_PIN_INVALID")
    try:
        result = subprocess.run(
            [podman, "image", "inspect", "--format", "{{.Digest}}", image_ref],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=5,
            env=os.environ.copy(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CRTSandboxRejected("SANDBOX_IMAGE_INSPECT_FAILED") from exc
    observed = result.stdout.decode("ascii", errors="ignore").strip()
    if result.returncode != 0 or observed != "sha256:" + expected_digest:
        raise CRTSandboxRejected("SANDBOX_IMAGE_DIGEST_MISMATCH")


def _policy_args() -> list[str]:
    return [
        "--pull=never",
        "--network=none",
        "--read-only",
        "--user=65532:65532",
        "--userns=auto",
        "--pid=private",
        "--ipc=private",
        "--cap-drop=all",
        "--security-opt=no-new-privileges",
        "--pids-limit=32",
        "--memory=256m",
        "--cpus=1",
        "--ulimit=nofile=64:64",
        "--ulimit=fsize=16777216:16777216",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=16m",
    ]


def _inspect_container(podman: str, container_id: str) -> None:
    inspected = _podman_json(podman, "inspect", "--type", "container", container_id)
    if not isinstance(inspected, list) or len(inspected) != 1:
        raise CRTSandboxRejected("SANDBOX_EFFECTIVE_POLICY_UNAVAILABLE")
    item = inspected[0]
    try:
        host = item["HostConfig"]
        config = item["Config"]
        mounts = item.get("Mounts", [])
        allowed_runtime_mounts = {
            "/etc/hosts", "/etc/hostname", "/etc/resolv.conf", "/dev/shm", "/tmp"
        }
        runtime_mounts_only = isinstance(mounts, list) and all(
            isinstance(mount, dict)
            and mount.get("Destination") in allowed_runtime_mounts
            for mount in mounts
        )
        security = {str(x).lower() for x in host["SecurityOpt"]}
        tmpfs = host["Tmpfs"]
        id_mappings = host.get("IDMappings")
        uid_map = id_mappings.get("UidMap") if isinstance(id_mappings, dict) else None
        gid_map = id_mappings.get("GidMap") if isinstance(id_mappings, dict) else None
        effective_caps = item.get("EffectiveCaps")
        bounding_caps = item.get("BoundingCaps")
        valid = (
            host["NetworkMode"] == "none"
            and host["ReadonlyRootfs"] is True
            and config["User"] == "65532:65532"
            # Rootless Podman may leave UsernsMode empty; require actual maps.
            and host.get("UsernsMode") in ("", "private")
            and isinstance(uid_map, list) and len(uid_map) > 0
            and isinstance(gid_map, list) and len(gid_map) > 0
            and host["PidMode"] == "private"
            and host["IpcMode"] == "private"
            and isinstance(effective_caps, list) and not effective_caps
            and isinstance(bounding_caps, list) and not bounding_caps
            and any("no-new-privileges" in x for x in security)
            and not any(
                blocked in x
                for x in security
                for blocked in ("seccomp=unconfined", "apparmor=unconfined", "label=disable")
            )
            and host["PidsLimit"] == 32
            and host["Memory"] == 256 * 1024 * 1024
            and host["NanoCpus"] == 1_000_000_000
            and isinstance(tmpfs, dict)
            and "/tmp" in tmpfs
            and all(
                option in str(tmpfs["/tmp"])
                for option in ("rw", "noexec", "nosuid", "nodev", "size=16m")
            )
            and not host.get("Binds")
            and not host.get("Mounts")
            and runtime_mounts_only
        )
    except (KeyError, TypeError, AttributeError) as exc:
        raise CRTSandboxRejected("SANDBOX_EFFECTIVE_POLICY_UNAVAILABLE") from exc
    if not valid:
        checks = {
            "network_none": host.get("NetworkMode") == "none",
            "root_readonly": host.get("ReadonlyRootfs") is True,
            "container_user": config.get("User") == "65532:65532",
            "userns_mode": host.get("UsernsMode") in ("", "private"),
            "uid_mapping": isinstance(uid_map, list) and bool(uid_map),
            "gid_mapping": isinstance(gid_map, list) and bool(gid_map),
            "pid_private": host.get("PidMode") == "private",
            "ipc_private": host.get("IpcMode") == "private",
            "effective_capabilities_empty": isinstance(effective_caps, list) and not effective_caps,
            "bounding_capabilities_empty": isinstance(bounding_caps, list) and not bounding_caps,
            "no_new_privileges": any("no-new-privileges" in x for x in security),
            "pids_limit": host.get("PidsLimit") == 32,
            "memory_limit": host.get("Memory") == 256 * 1024 * 1024,
            "cpu_limit": host.get("NanoCpus") == 1_000_000_000,
            "tmpfs_policy": isinstance(tmpfs, dict) and "/tmp" in tmpfs
                and all(option in str(tmpfs["/tmp"]) for option in
                        ("rw", "noexec", "nosuid", "nodev", "size=16m")),
            "ulimits": {
                (u.get("Name"), u.get("Soft"), u.get("Hard"))
                for u in host.get("Ulimits", []) if isinstance(u, dict)
            } >= {("nofile", 64, 64), ("fsize", 16777216, 16777216)},
            "no_host_binds": not host.get("Binds") and not host.get("Mounts"),
            "runtime_mounts_only": runtime_mounts_only,
        }
        failed = [name for name, ok in checks.items() if not ok]
        raise CRTSandboxRejected("SANDBOX_EFFECTIVE_POLICY_MISMATCH") from RuntimeError(
            "failed effective policy checks: " + ", ".join(failed)
        )



def _assert_runtime_sandbox_limits(podman: str, image_ref: str) -> None:
    """Check effective capabilities and rlimits from inside the sandbox."""
    status = _create_and_run(
        podman, image_ref=image_ref,
        command=["/usr/bin/cat", "/proc/self/status"],
        request=b"", timeout_seconds=5, max_output_bytes=16_384,
    )
    fields = {}
    for line in status.decode("ascii", errors="strict").splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key] = value.strip()
    try:
        cap_eff = int(fields["CapEff"], 16)
        cap_bnd = int(fields["CapBnd"], 16)
    except (KeyError, ValueError) as exc:
        raise CRTSandboxRejected("SANDBOX_EFFECTIVE_CAPABILITIES_UNAVAILABLE") from exc
    if cap_eff != 0 or cap_bnd != 0:
        raise CRTSandboxRejected("SANDBOX_EFFECTIVE_CAPABILITIES_NOT_DROPPED")

    limits = _create_and_run(
        podman, image_ref=image_ref,
        command=["/usr/bin/cat", "/proc/self/limits"],
        request=b"", timeout_seconds=5, max_output_bytes=16_384,
    ).decode("ascii", errors="strict")
    parsed = {}
    for line in limits.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[:3] in (
            ["Max", "open", "files"], ["Max", "file", "size"]
        ):
            parsed[" ".join(parts[:3])] = (parts[3], parts[4])
    if parsed.get("Max open files") != ("64", "64"):
        raise CRTSandboxRejected("SANDBOX_NOFILE_LIMIT_MISMATCH")
    if parsed.get("Max file size") != ("16777216", "16777216"):
        raise CRTSandboxRejected("SANDBOX_FSIZE_LIMIT_MISMATCH")


def _kill_process_group(process: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def _create_and_run(
    podman: str,
    *,
    image_ref: str,
    command: list[str],
    request: bytes,
    timeout_seconds: float,
    max_output_bytes: int,
) -> bytes:
    with tempfile.TemporaryDirectory(prefix="cal-crt-podman-") as temp:
        cidfile = str(Path(temp) / "container.cid")
        create = [
            podman, "create", "--interactive", "--cidfile", cidfile,
            *_policy_args(), "--entrypoint", command[0], image_ref, *command[1:],
        ]
        try:
            created = subprocess.run(
                create,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                check=False,
                timeout=10,
                env=os.environ.copy(),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise CRTSandboxRejected("SANDBOX_CONTAINER_CREATE_FAILED") from exc
        if created.returncode != 0:
            # Keep the public rejection code stable while retaining a bounded
            # diagnostic cause for CI and controlled operator logs.
            diagnostic = (created.stderr or b"")[:2048].decode("utf-8", errors="replace")
            cause = RuntimeError(diagnostic or "Podman create returned non-zero")
            raise CRTSandboxRejected("SANDBOX_CONTAINER_CREATE_FAILED") from cause
        try:
            container_id = Path(cidfile).read_text(encoding="ascii").strip()
        except (OSError, UnicodeError) as exc:
            raise CRTSandboxRejected("SANDBOX_CONTAINER_ID_UNAVAILABLE") from exc
        if not container_id or any(c not in "0123456789abcdefABCDEF" for c in container_id):
            raise CRTSandboxRejected("SANDBOX_CONTAINER_ID_INVALID")

        process: subprocess.Popen[bytes] | None = None
        try:
            _inspect_container(podman, container_id)
            request_file = tempfile.TemporaryFile(mode="w+b")
            try:
                request_file.write(request)
                request_file.seek(0)
                process = subprocess.Popen(
                    [podman, "start", "--attach", "--interactive", container_id],
                    stdin=request_file,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    close_fds=True,
                    start_new_session=True,
                    env=os.environ.copy(),
                )
                assert process.stdout is not None
                output = bytearray()
                deadline = time.monotonic() + timeout_seconds
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    while selector.get_map():
                        remaining = deadline - time.monotonic()
                        if remaining <= 0 or not selector.select(remaining):
                            _kill_process_group(process)
                            raise CRTSandboxRejected("SANDBOX_VERIFIER_TIMEOUT")
                        chunk = os.read(
                            process.stdout.fileno(),
                            min(8192, max_output_bytes + 1 - len(output)),
                        )
                        if not chunk:
                            selector.unregister(process.stdout)
                            break
                        output.extend(chunk)
                        if len(output) > max_output_bytes:
                            _kill_process_group(process)
                            raise CRTSandboxRejected("SANDBOX_VERIFIER_OUTPUT_TOO_LARGE")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    _kill_process_group(process)
                    raise CRTSandboxRejected("SANDBOX_VERIFIER_TIMEOUT")
                try:
                    code = process.wait(timeout=remaining)
                except subprocess.TimeoutExpired as exc:
                    _kill_process_group(process)
                    raise CRTSandboxRejected("SANDBOX_VERIFIER_TIMEOUT") from exc
                if code != 0:
                    raise CRTSandboxRejected("SANDBOX_VERIFIER_NONZERO_EXIT")
                return bytes(output)
            finally:
                request_file.close()
        finally:
            if process is not None and process.poll() is None:
                _kill_process_group(process)
            # Remove even after failure; never leave a stopped verifier around.
            try:
                subprocess.run(
                    [podman, "rm", "--force", container_id],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    timeout=10,
                    env=os.environ.copy(),
                )
            except (OSError, subprocess.TimeoutExpired):
                raise CRTSandboxRejected("SANDBOX_CONTAINER_CLEANUP_FAILED")


def run_rootless_podman_verifier(
    vector: Mapping[str, Any],
    *,
    image_ref: str,
    expected_image_sha256: str,
    expected_binary_sha256: str,
    verifier_path: str = "/usr/local/bin/cal-verify",
    timeout_seconds: float = 10.0,
    max_output_bytes: int = 65_536,
) -> tuple[dict[str, Any], str]:
    """Run the verifier in a rootless, resource-limited Podman container.

    The image must contain /usr/bin/sha256sum. The returned digest is the
    executable digest observed inside the pinned image, not a host path hash.
    """
    if (
        not isinstance(timeout_seconds, (int, float))
        or isinstance(timeout_seconds, bool)
        or not math.isfinite(timeout_seconds)
        or timeout_seconds <= 0
        or not isinstance(max_output_bytes, int)
        or isinstance(max_output_bytes, bool)
        or max_output_bytes <= 0
    ):
        raise CRTSandboxRejected("SANDBOX_LIMIT_INVALID")
    if not isinstance(vector, Mapping):
        raise CRTSandboxRejected("INVALID_CRT_REQUEST_SCHEMA")
    if not _digest(expected_binary_sha256):
        raise CRTSandboxRejected("VERIFIER_BINARY_TRUST_PIN_INVALID")
    if not _digest(expected_image_sha256):
        raise CRTSandboxRejected("SANDBOX_IMAGE_PIN_INVALID")
    try:
        request = json.dumps(
            dict(vector), sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise CRTSandboxRejected("INVALID_CRT_REQUEST_SCHEMA") from exc
    if len(request) > 1_000_000:
        raise CRTSandboxRejected("CRT_REQUEST_TOO_LARGE")
    if (
        not isinstance(verifier_path, str)
        or not verifier_path.startswith("/")
        or ".." in Path(verifier_path).parts
    ):
        raise CRTSandboxRejected("VERIFIER_PATH_INVALID")

    podman = shutil.which("podman")
    if not podman:
        raise CRTSandboxRejected("PODMAN_UNAVAILABLE")
    _assert_rootless(podman)
    _assert_image_digest(podman, image_ref, expected_image_sha256)
    _assert_runtime_sandbox_limits(podman, image_ref)

    # Hash the verifier from inside the exact digest-pinned image. This
    # one-shot command is constrained too; no host path is mounted.
    hash_output = _create_and_run(
        podman,
        image_ref=image_ref,
        command=["/usr/bin/sha256sum", verifier_path],
        request=b"",
        timeout_seconds=5,
        max_output_bytes=1024,
    )
    try:
        fields = hash_output.decode("ascii", errors="strict").strip().split()
        observed_binary_digest = fields[0]
    except (UnicodeError, IndexError) as exc:
        raise CRTSandboxRejected("VERIFIER_IMAGE_DIGEST_UNAVAILABLE") from exc
    if not _digest(expected_binary_sha256) or observed_binary_digest != expected_binary_sha256:
        raise CRTSandboxRejected("VERIFIER_BINARY_TRUST_PIN_MISMATCH")

    output = _create_and_run(
        podman,
        image_ref=image_ref,
        command=[verifier_path],
        request=request,
        timeout_seconds=timeout_seconds,
        max_output_bytes=max_output_bytes,
    )
    try:
        result = json.loads(output.decode("utf-8", errors="strict"))
    except (UnicodeError, ValueError) as exc:
        raise CRTSandboxRejected("VERIFIER_SIDECAR_OUTPUT_INVALID_JSON") from exc
    if not isinstance(result, dict):
        raise CRTSandboxRejected("VERIFIER_SIDECAR_OUTPUT_NOT_OBJECT")
    return result, observed_binary_digest
