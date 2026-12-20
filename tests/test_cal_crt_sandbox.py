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
