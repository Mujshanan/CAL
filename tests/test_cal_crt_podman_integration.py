from __future__ import annotations

import os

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
    # The verifier protocol returns only its decision envelope. Sandbox
    # identity, capabilities, limits, mounts and network policy are checked
    # independently by run_rootless_podman_verifier before dispatch.
    assert result == {
        "verdict": "ABSTAIN",
        "reason": "INVALID_OR_INCOMPLETE_EVIDENCE",
        "evidence": {},
    }
