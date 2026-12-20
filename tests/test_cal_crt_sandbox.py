from __future__ import annotations

import subprocess

import pytest

from cal import CRTSandboxRejected
from cal import crt_sandbox


def _inspect_payload():
    return [{
        "HostConfig": {
            "NetworkMode": "none",
            "ReadonlyRootfs": True,
            "UsernsMode": "private",
            "IDMappings": {
                "UidMap": ["0:100000:65536"],
                "GidMap": ["0:100000:65536"],
            },
            "PidMode": "private",
            "IpcMode": "private",
            "CapDrop": ["ALL"],
            "SecurityOpt": ["no-new-privileges"],
            "PidsLimit": 32,
            "Memory": 256 * 1024 * 1024,
            "NanoCpus": 1_000_000_000,
            "Tmpfs": {"/tmp": "rw,noexec,nosuid,nodev,size=16m"},
            "Binds": [],
            "Ulimits": [
                {"Name": "nofile", "Soft": 64, "Hard": 64},
                {"Name": "fsize", "Soft": 16777216, "Hard": 16777216},
            ],
        },
        "EffectiveCaps": [],
        "BoundingCaps": [],
        "Config": {"User": "65532:65532"},
        "Mounts": [],
    }]


def test_podman_policy_args_include_required_isolation():
    args = crt_sandbox._policy_args()
    for required in (
        "--pull=never", "--network=none", "--read-only",
        "--user=65532:65532", "--userns=auto", "--pid=private",
        "--ipc=private", "--cap-drop=all",
        "--security-opt=no-new-privileges", "--pids-limit=32",
        "--memory=256m", "--cpus=1",
        "--ulimit=nofile=64:64", "--ulimit=fsize=16777216:16777216",
        "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=16m",
    ):
        assert required in args


def test_effective_container_policy_is_checked(monkeypatch):
    monkeypatch.setattr(
        crt_sandbox, "_podman_json",
        lambda *args, **kwargs: _inspect_payload(),
    )
    crt_sandbox._inspect_container("podman", "a" * 64)


@pytest.mark.parametrize("mutate", [
    lambda h: h.update(NetworkMode="bridge"),
    lambda h: h.update(ReadonlyRootfs=False),
    lambda h: h.update(PidsLimit=256),
    lambda h: h.update(CapDrop=[]),
    lambda h: h.update(Memory=0),
    lambda h: h.update(NanoCpus=0),
    lambda h: h.update(IDMappings={"UidMap": [], "GidMap": []}),
    lambda h: h.update(Binds=["/:/host"]),
    lambda h: h.update(SecurityOpt=["no-new-privileges", "seccomp=unconfined"]),
    lambda h: h.update(Tmpfs={}),
])
def test_effective_policy_mismatch_fails_closed(monkeypatch, mutate):
    payload = _inspect_payload()
    mutate(payload[0]["HostConfig"])
    monkeypatch.setattr(
        crt_sandbox, "_podman_json",
        lambda *args, **kwargs: payload,
    )
    with pytest.raises(CRTSandboxRejected, match="SANDBOX_EFFECTIVE_POLICY_MISMATCH"):
        crt_sandbox._inspect_container("podman", "a" * 64)


def test_rootless_preflight_rejects_rootful_runtime(monkeypatch):
    monkeypatch.setattr(
        crt_sandbox, "_podman_json",
        lambda *args, **kwargs: {"host": {"security": {"rootless": False}, "cgroupVersion": "v2", "cgroupControllers": ["cpu", "memory", "pids"]}},
    )
    with pytest.raises(CRTSandboxRejected, match="PODMAN_ROOTLESS_REQUIRED"):
        crt_sandbox._assert_rootless("podman")


def test_image_digest_pin_is_exact(monkeypatch):
    monkeypatch.setattr(
        crt_sandbox.subprocess, "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args[0], 0, stdout=b"sha256:" + b"a" * 64, stderr=b"",
        ),
    )
    crt_sandbox._assert_image_digest(
        "podman", "registry.example/cal@sha256:" + "a" * 64, "a" * 64,
    )
    with pytest.raises(CRTSandboxRejected, match="SANDBOX_IMAGE_PIN_INVALID"):
        crt_sandbox._assert_image_digest(
            "podman", "registry.example/cal:latest", "a" * 64,
        )

def test_effective_policy_rejects_unapproved_mount(monkeypatch):
    payload = _inspect_payload()
    payload[0]["Mounts"] = [
        {"Type": "bind", "Source": "/home/runner", "Destination": "/workspace"}
    ]
    monkeypatch.setattr(
        crt_sandbox, "_podman_json",
        lambda *args, **kwargs: payload,
    )
    with pytest.raises(CRTSandboxRejected, match="SANDBOX_EFFECTIVE_POLICY_MISMATCH"):
        crt_sandbox._inspect_container("podman", "a" * 64)

def test_rootless_preflight_requires_effective_resource_controllers(monkeypatch):
    monkeypatch.setattr(
        crt_sandbox, "_podman_json",
        lambda *args, **kwargs: {
            "host": {
                "security": {"rootless": True},
                "cgroupVersion": "v2",
                "cgroupControllers": ["cpu", "memory", "pids"],
            }
        },
    )
    crt_sandbox._assert_rootless("podman")

    monkeypatch.setattr(
        crt_sandbox, "_podman_json",
        lambda *args, **kwargs: {
            "host": {
                "security": {"rootless": True},
                "cgroupVersion": "v1",
                "cgroupControllers": ["cpu", "memory", "pids"],
            }
        },
    )
    with pytest.raises(
        CRTSandboxRejected, match="PODMAN_RESOURCE_CONTROLLERS_UNAVAILABLE"
    ):
        crt_sandbox._assert_rootless("podman")

def test_runtime_sandbox_limits_accept_zero_capabilities_and_exact_rlimits(monkeypatch):
    status = b"CapEff:\\t0000000000000000\\nCapBnd:\\t0000000000000000\\n"
    limits = (
        b"Limit                     Soft Limit           Hard Limit           Units\\n"
        b"Max file size             16777216             16777216             bytes\\n"
        b"Max open files            64                   64                   files\\n"
    )
    outputs = iter([status, limits])
    monkeypatch.setattr(
        crt_sandbox, "_create_and_run",
        lambda *args, **kwargs: next(outputs),
    )
    crt_sandbox._assert_runtime_sandbox_limits("podman", "localhost/image@sha256:" + "a" * 64)


@pytest.mark.parametrize(
    "status,limits,expected",
    [
        (
            b"CapEff:\\t0000000000000001\\nCapBnd:\\t0000000000000001\\n",
            b"",
            "SANDBOX_EFFECTIVE_CAPABILITIES_NOT_DROPPED",
        ),
        (
            b"CapEff:\\t0000000000000000\\nCapBnd:\\t0000000000000000\\n",
            b"Max open files 1024 1024 files\\n",
            "SANDBOX_NOFILE_LIMIT_MISMATCH",
        ),
    ],
)
def test_runtime_sandbox_limits_fail_closed(monkeypatch, status, limits, expected):
    outputs = iter([status, limits])
    monkeypatch.setattr(
        crt_sandbox, "_create_and_run",
        lambda *args, **kwargs: next(outputs),
    )
    with pytest.raises(CRTSandboxRejected, match=expected):
        crt_sandbox._assert_runtime_sandbox_limits("podman", "localhost/image@sha256:" + "a" * 64)

