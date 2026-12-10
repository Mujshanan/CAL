"""Run an offline signed-evidence demonstration for CAL Exp011."""
from __future__ import annotations

import json

from cal import (
    CandidateManifest,
    Ed25519Signer,
    EvidenceReference,
    Verdict,
    content_hash,
    create_signed_candidate_evidence,
    verify_signed_candidate_evidence,
)


def run_demo() -> dict[str, object]:
    candidate = CandidateManifest(
        {"source:solver.py": "a" * 64, "data:input.json": "b" * 64},
        dependency_closure_complete=True,
        scope="exp011-bounded-demo-v1",
    )
    reference = EvidenceReference(
        candidate.candidate_id, tuple(sorted(candidate.components)), True
    )
    result_payload = {
        "checks": {"equilibrium": True, "residual_within_tolerance": True},
        "result": {"max_residual": 0.0},
    }
    signer = Ed25519Signer.generate()
    signed = create_signed_candidate_evidence(
        candidate,
        reference,
        verifier_id="exp011-independent-verifier",
        verifier_version="1.0.0",
        policy_id="exp011-demo-policy",
        policy_version="1",
        verdict=Verdict.PASS,
        evidence_digest=content_hash(result_payload),
        signer=signer,
    )
    trusted = {signer.key_id: signer.public_key_bytes}
    valid = verify_signed_candidate_evidence(signed, trusted)
    tampered = signed.to_dict()
    tampered["payload"]["verdict"] = Verdict.FAIL.value
    tampered_check = verify_signed_candidate_evidence(tampered, trusted)
    return {
        "candidate_id": candidate.candidate_id,
        "key_id": signer.key_id,
        "signature_valid": valid.valid,
        "tampered_signature_rejected": not tampered_check.valid,
        "tamper_errors": list(tampered_check.errors),
        "scope": candidate.scope,
        "warning": (
            "Signature verifies issuer and payload integrity only; it does not prove "
            "dependency completeness, verifier independence, or engineering correctness."
        ),
    }


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2, sort_keys=True))
