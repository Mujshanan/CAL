from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

from cal import (
    CRTTransferRejected,
    EvidenceLedger,
    verify_and_commit_crt_transfer,
)
from cal.ledger import CRTReplayRejected
from cal.crt_adapter import _run_pinned_sidecar

ROOT = Path(__file__).parents[1]
VECTOR = ROOT / "cal-verify" / "vectors" / "crt-valid.json"


def _sidecar():
    configured = os.environ.get("CAL_CRT_VERIFIER_BINARY")
    if not configured:
        pytest.skip("CAL_CRT_VERIFIER_BINARY is not configured")
    path = Path(configured)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return path, digest


def _vector():
    return json.loads(VECTOR.read_text(encoding="utf-8"))


def test_pinned_rust_sidecar_commits_once_to_authoritative_cal_ledger(tmp_path):
    binary, digest = _sidecar()
    vector = _vector()
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        result = verify_and_commit_crt_transfer(
            vector,
            verifier_binary=binary,
            expected_binary_sha256=digest,
            ledger=ledger,
            allow_host_execution=True,
        )
        assert result.event.event_type == "cal.crt.transfer.committed"
        assert result.event.payload["source_certificate_hash"] == vector["certificate"]["certificate_hash"]
        assert result.event.payload["decision_hash"] == vector["decision"]["decision_hash"]
        assert result.ledger_closed
        assert len(ledger.replay()) == 1

        with pytest.raises(CRTReplayRejected):
            verify_and_commit_crt_transfer(
                vector,
                verifier_binary=binary,
                expected_binary_sha256=digest,
                ledger=ledger,
            allow_host_execution=True,
            )
        assert len(ledger.replay()) == 1
        assert ledger.verify().valid


def test_rust_sidecar_abstention_never_appends_to_cal_ledger(tmp_path):
    binary, digest = _sidecar()
    vector = _vector()
    vector["authorization_event"]["signature_b64"] = "A" * 88
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        with pytest.raises(CRTTransferRejected, match="AUTHORIZATION_EVENT_INVALID_OR_OUT_OF_SCOPE"):
            verify_and_commit_crt_transfer(
                vector,
                verifier_binary=binary,
                expected_binary_sha256=digest,
                ledger=ledger,
            allow_host_execution=True,
            )
        assert ledger.replay() == ()
        assert ledger.verify().valid


def test_sidecar_binary_trust_pin_mismatch_fails_before_execution(tmp_path):
    binary, _ = _sidecar()
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        with pytest.raises(CRTTransferRejected, match="VERIFIER_BINARY_TRUST_PIN_MISMATCH"):
            verify_and_commit_crt_transfer(
                _vector(),
                verifier_binary=binary,
                expected_binary_sha256="0" * 64,
                ledger=ledger,
            allow_host_execution=True,
            )
        assert ledger.replay() == ()


def test_adapter_rejects_forged_decision_binding_even_if_sidecar_result_is_eligible(tmp_path, monkeypatch):
    from cal import crt_adapter

    binary, digest = _sidecar()
    vector = _vector()
    vector["decision"]["target_revision_hash"] = "f" * 64
    monkeypatch.setattr(
        crt_adapter,
        "_run_pinned_sidecar",
        lambda *args, **kwargs: (
            {
                "eligibility": "ELIGIBLE_FOR_LEDGER_COMMIT",
                "reason": "ELIGIBLE",
                "remaining_slack_units": 75,
                "decision_hash": vector["decision"]["decision_hash"],
            },
            digest,
        ),
    )
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        with pytest.raises(CRTTransferRejected, match="DECISION_HASH_MISMATCH_AT_ADAPTER"):
            verify_and_commit_crt_transfer(
                vector,
                verifier_binary=binary,
                expected_binary_sha256=digest,
                ledger=ledger,
            allow_host_execution=True,
            )
        assert ledger.replay() == ()



def _write_executable(path: Path, body: str) -> tuple[Path, str]:
    path.write_text(body, encoding="utf-8")
    path.chmod(0o700)
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def test_sidecar_stdout_is_bounded_during_execution(tmp_path):
    binary, digest = _write_executable(
        tmp_path / "flood.py",
        "#!/usr/bin/python3\nimport sys\nsys.stdout.write('x' * 70000)\n",
    )
    with pytest.raises(CRTTransferRejected, match="VERIFIER_SIDECAR_OUTPUT_TOO_LARGE"):
        _run_pinned_sidecar(
            {"probe": True},
            verifier_binary=binary,
            expected_binary_sha256=digest,
            timeout_seconds=5,
        )


def test_sidecar_timeout_kills_process(tmp_path):
    binary, digest = _write_executable(
        tmp_path / "hang.py",
        "#!/usr/bin/python3\nimport time\ntime.sleep(5)\n",
    )
    with pytest.raises(CRTTransferRejected, match="VERIFIER_SIDECAR_TIMEOUT"):
        _run_pinned_sidecar(
            {"probe": True},
            verifier_binary=binary,
            expected_binary_sha256=digest,
            timeout_seconds=0.1,
        )



def test_sidecar_timeout_kills_descendant_holding_output_pipe(tmp_path):
    binary, digest = _write_executable(
        tmp_path / "orphan.py",
        "#!/usr/bin/python3\n"
        "import subprocess\n"
        "subprocess.Popen(['/usr/bin/python3', '-c', 'import time; time.sleep(30)'])\n",
    )
    with pytest.raises(CRTTransferRejected, match="VERIFIER_SIDECAR_TIMEOUT"):
        _run_pinned_sidecar(
            {"probe": True},
            verifier_binary=binary,
            expected_binary_sha256=digest,
            timeout_seconds=0.2,
        )



def test_sidecar_rejects_symlink_executable_path(tmp_path):
    target, digest = _write_executable(
        tmp_path / "real.py",
        "#!/usr/bin/python3\\nprint('{}')\\n",
    )
    link = tmp_path / "linked.py"
    link.symlink_to(target)
    with pytest.raises(CRTTransferRejected, match="VERIFIER_BINARY_NOT_REGULAR_FILE"):
        _run_pinned_sidecar(
            {"probe": True},
            verifier_binary=link,
            expected_binary_sha256=digest,
            timeout_seconds=2,
        )


def test_sidecar_executes_pinned_inode_when_path_is_replaced(tmp_path):
    import shutil
    import subprocess

    compiler = shutil.which("cc")
    if compiler is None:
        pytest.skip("C compiler unavailable for native fd-exec fixture")

    binary = tmp_path / "replace"
    replacement = tmp_path / "replacement"
    source = tmp_path / "replace.c"
    source.write_text(
        "#include <stdio.h>\n"
        f"int main(void) {{ if (rename({json.dumps(str(replacement))}, {json.dumps(str(binary))}) != 0) return 2; puts(\"{{}}\"); return 0; }}\n",
        encoding="utf-8",
    )
    replacement.write_bytes(b"replacement executable")
    subprocess.run([compiler, str(source), "-o", str(binary)], check=True)
    original = binary
    digest = hashlib.sha256(original.read_bytes()).hexdigest()
    result, observed_digest = _run_pinned_sidecar(
        {"probe": True},
        verifier_binary=original,
        expected_binary_sha256=digest,
        timeout_seconds=3,
    )
    assert result == {}
    assert observed_digest == digest
    assert hashlib.sha256(binary.read_bytes()).hexdigest() != digest


def test_adapter_refuses_unsandboxed_execution_by_default(tmp_path):
    binary, digest = _sidecar()
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        with pytest.raises(CRTTransferRejected, match="SANDBOX_REQUIRED_FOR_CRT_SIDECAR"):
            verify_and_commit_crt_transfer(
                _vector(),
                verifier_binary=binary,
                expected_binary_sha256=digest,
                ledger=ledger,
            )
        assert ledger.replay() == ()

def test_adapter_routes_to_podman_when_image_pin_is_configured(tmp_path, monkeypatch):
    from cal import crt_adapter

    vector = _vector()
    executable_pin = "a" * 64
    image_pin = "b" * 64
    called = {}

    def fake_sandbox(request, **kwargs):
        called["request"] = request
        called.update(kwargs)
        return (
            {
                "eligibility": "ELIGIBLE_FOR_LEDGER_COMMIT",
                "reason": "ELIGIBLE",
                "remaining_slack_units": 75,
                "decision_hash": vector["decision"]["decision_hash"],
            },
            executable_pin,
        )

    monkeypatch.setattr(
        "cal.crt_sandbox.run_rootless_podman_verifier",
        fake_sandbox,
    )
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        committed = verify_and_commit_crt_transfer(
            vector,
            verifier_binary=None,
            expected_binary_sha256=executable_pin,
            expected_image_sha256=image_pin,
            sandbox_image_ref="registry.example/cal-verifier@sha256:" + image_pin,
            ledger=ledger,
        )
        assert committed.event.event_type == "cal.crt.transfer.committed"
        assert called["image_ref"].endswith(image_pin)
        assert called["expected_image_sha256"] == image_pin
        assert called["expected_binary_sha256"] == executable_pin
        assert ledger.verify().valid

def test_sandbox_failure_never_falls_back_to_host_execution(tmp_path, monkeypatch):
    from cal.crt_sandbox import CRTSandboxRejected

    def unavailable(*args, **kwargs):
        raise CRTSandboxRejected("PODMAN_UNAVAILABLE")

    monkeypatch.setattr("cal.crt_sandbox.run_rootless_podman_verifier", unavailable)
    image_pin = "b" * 64
    with EvidenceLedger(tmp_path / "evidence.sqlite") as ledger:
        with pytest.raises(CRTTransferRejected, match="PODMAN_UNAVAILABLE"):
            verify_and_commit_crt_transfer(
                _vector(),
                verifier_binary="/should/not/be/executed",
                expected_binary_sha256="a" * 64,
                expected_image_sha256=image_pin,
                sandbox_image_ref="registry.example/cal-verifier@sha256:" + image_pin,
                ledger=ledger,
                allow_host_execution=True,
            )
        assert ledger.replay() == ()
        assert ledger.verify().valid
