from __future__ import annotations

import pytest

from cal.contracts import Verdict, content_hash
from cal.engineering_evidence import (
    EngineeringAdapterIdentity,
    EngineeringArtifactRef,
    EngineeringEvidencePackage,
    EngineeringRunBinding,
    EngineeringVerificationCheck,
    resolve_engineering_verdict,
)


def make_package(
    checks: tuple[EngineeringVerificationCheck, ...] | None = None,
) -> EngineeringEvidencePackage:
    binding = EngineeringRunBinding(
        project_id="project-01",
        revision_id="revision-07",
        run_id="run-003",
        model_fingerprint="ifc-model-rev-07",
        input_hash=content_hash({"nodes": 3, "members": 3}),
        configuration_hash=content_hash({"analysis": "linear-static"}),
    )
    adapter = EngineeringAdapterIdentity(
        adapter_id="openseespy-analysis",
        adapter_version="1.0.0",
        operation="linear_static",
        deterministic=True,
    )
    if checks is None:
        checks = (
            EngineeringVerificationCheck(
                check_id="equilibrium",
                verifier_id="direct-stiffness-reference",
                verdict=Verdict.PASS,
                binding_hash=binding.binding_hash,
                reason="Independent equilibrium residual within declared tolerance.",
                evidence={"relative_residual": 1.0e-12},
            ),
            EngineeringVerificationCheck(
                check_id="displacement-parity",
                verifier_id="direct-stiffness-reference",
                verdict=Verdict.PASS,
                binding_hash=binding.binding_hash,
                reason="Reference and production displacement vectors agree.",
                evidence={"relative_error": 2.0e-12},
            ),
        )
    return EngineeringEvidencePackage(
        domain="structural.fem",
        adapter=adapter,
        binding=binding,
        artifacts=(
            EngineeringArtifactRef(
                role="model",
                sha256=content_hash({"model": "fixture"}),
                size_bytes=128,
                media_type="application/json",
            ),
            EngineeringArtifactRef(
                role="result",
                sha256=content_hash({"result": "fixture"}),
                size_bytes=256,
                media_type="application/json",
            ),
        ),
        checks=checks,
    )


REQUIRED = ("equilibrium", "displacement-parity")


def test_independent_complete_checks_pass() -> None:
    assert resolve_engineering_verdict(make_package(), mandatory_check_ids=REQUIRED) is Verdict.PASS


def test_missing_mandatory_check_abstains() -> None:
    package = make_package(checks=())
    assert resolve_engineering_verdict(package, mandatory_check_ids=REQUIRED) is Verdict.ABSTAIN


def test_adapter_cannot_self_certify() -> None:
    package = make_package()
    binding_hash = package.binding.binding_hash
    self_check = EngineeringVerificationCheck(
        check_id="equilibrium",
        verifier_id=package.adapter.adapter_id,
        verdict=Verdict.PASS,
        binding_hash=binding_hash,
        reason="Self-issued result.",
    )
    checks = (self_check, package.checks[1])
    package = make_package(checks=checks)
    assert resolve_engineering_verdict(package, mandatory_check_ids=REQUIRED) is Verdict.ABSTAIN


def test_stale_revision_check_abstains() -> None:
    package = make_package()
    stale = EngineeringVerificationCheck(
        check_id="equilibrium",
        verifier_id="direct-stiffness-reference",
        verdict=Verdict.PASS,
        binding_hash="0" * 64,
        reason="Evidence belongs to an earlier revision.",
    )
    package = make_package(checks=(stale, package.checks[1]))
    assert resolve_engineering_verdict(package, mandatory_check_ids=REQUIRED) is Verdict.ABSTAIN


def test_fail_dominates_pass() -> None:
    package = make_package()
    failed = EngineeringVerificationCheck(
        check_id="equilibrium",
        verifier_id="direct-stiffness-reference",
        verdict=Verdict.FAIL,
        binding_hash=package.binding.binding_hash,
        reason="Equilibrium residual exceeds policy tolerance.",
    )
    package = make_package(checks=(failed, package.checks[1]))
    assert resolve_engineering_verdict(package, mandatory_check_ids=REQUIRED) is Verdict.FAIL


def test_abstain_dominates_fail() -> None:
    package = make_package()
    failed = EngineeringVerificationCheck(
        check_id="equilibrium",
        verifier_id="direct-stiffness-reference",
        verdict=Verdict.FAIL,
        binding_hash=package.binding.binding_hash,
        reason="Failed check.",
    )
    unknown = EngineeringVerificationCheck(
        check_id="displacement-parity",
        verifier_id="direct-stiffness-reference",
        verdict=Verdict.ABSTAIN,
        binding_hash=package.binding.binding_hash,
        reason="Independent reference unavailable.",
    )
    package = make_package(checks=(failed, unknown))
    assert resolve_engineering_verdict(package, mandatory_check_ids=REQUIRED) is Verdict.ABSTAIN


def test_duplicate_artifact_roles_rejected() -> None:
    package = make_package()
    with pytest.raises(ValueError, match="artifact roles"):
        EngineeringEvidencePackage(
            domain=package.domain,
            adapter=package.adapter,
            binding=package.binding,
            artifacts=(package.artifacts[0], package.artifacts[0]),
            checks=package.checks,
        )


def test_duplicate_check_ids_rejected() -> None:
    package = make_package()
    with pytest.raises(ValueError, match="check_id"):
        make_package(checks=(package.checks[0], package.checks[0]))


def test_non_sha256_binding_rejected() -> None:
    with pytest.raises(ValueError, match="input_hash"):
        EngineeringRunBinding(
            project_id="p",
            revision_id="r",
            run_id="run",
            model_fingerprint="model",
            input_hash="not-a-digest",
            configuration_hash="0" * 64,
        )


def test_non_finite_evidence_rejected() -> None:
    package = make_package()
    with pytest.raises((TypeError, ValueError)):
        EngineeringVerificationCheck(
            check_id="bad-number",
            verifier_id="independent-verifier",
            verdict=Verdict.PASS,
            binding_hash=package.binding.binding_hash,
            reason="Non-finite evidence must not enter CAL.",
            evidence={"residual": float("nan")},
        )
