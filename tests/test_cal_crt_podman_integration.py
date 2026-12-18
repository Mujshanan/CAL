from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path

import pytest

from cal.crt_sandbox import run_rootless_podman_verifier


@pytest.mark.skipif(
    os.environ.get("CAL_CRT_PODMAN_INTEGRATION") != "1",
    reason="real rootless-Podman integration gate is enabled only in its dedicated CI job",
)
def test_real_rootless_podman_enforces_crt_execution_boundary(tmp_path):
    image_ref = os.environ["CAL_CRT_TEST_IMAGE_REF"]
    image_digest = os.environ["CAL_CRT_TEST_IMAGE_SHA256"]
    binary_digest = os.environ["CAL_CRT_TEST_BINARY_SHA256"]
    marker = tmp_path / "host-secret-marker"
    marker.write_text("must-not-be-mounted", encoding="utf-8")

    result, observed_digest = run_rootless_podman_verifier(
        {"host_marker": str(marker)},
        image_ref=image_ref,
        expected_image_sha256=image_digest,
        expected_binary_sha256=binary_digest,
        timeout_seconds=5,
    )

    assert observed_digest == binary_digest
    assert result["uid"] == 65532
    assert result["gid"] == 65532
    assert result["cap_eff"] == "0000000000000000"
    assert result["root_readonly"] is True
    assert result["tmp_noexec"] is True
    assert result["tmp_nosuid"] is True
    assert result["tmp_nodev"] is True
    assert result["network_blocked"] is True
    assert result["interfaces"] == ["lo"]
    assert result["host_marker_readable"] is False
