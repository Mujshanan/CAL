from __future__ import annotations

from copy import deepcopy

import pytest

from cal import (CandidateManifest, Ed25519Signer, EvidenceReference, Verdict,
                 create_signed_candidate_evidence, verify_signed_candidate_evidence)


def make_case():
    candidate = CandidateManifest({"source:solver.py": "a"*64, "data:input.json": "b"*64},
                                  dependency_closure_complete=True, scope="test-scope-v1")
    reference = EvidenceReference(candidate.candidate_id, tuple(sorted(candidate.components)), True)
    signer = Ed25519Signer.generate()
    envelope = create_signed_candidate_evidence(
        candidate, reference, verifier_id="independent-check", verifier_version="1.0",
        policy_id="acceptance", policy_version="2", verdict=Verdict.PASS,
        evidence_digest="c"*64, signer=signer, issued_at="2026-12-10T10:00:00Z")
    return candidate, reference, signer, envelope


def test_signed_candidate_evidence_verifies_offline():
    _, _, signer, envelope = make_case()
    result = verify_signed_candidate_evidence(envelope, {signer.key_id: signer.public_key_bytes})
    assert result.valid and result.candidate_id == envelope.payload["candidate"]["candidate_id"]


def test_payload_tampering_invalidates_signature():
    _, _, signer, envelope = make_case()
    changed = deepcopy(envelope.to_dict())
    changed["payload"]["verdict"] = "FAIL"
    result = verify_signed_candidate_evidence(changed, {signer.key_id: signer.public_key_bytes})
    assert not result.valid and any("signature" in e for e in result.errors)


def test_candidate_component_tampering_is_detected():
    _, _, signer, envelope = make_case()
    changed = deepcopy(envelope.to_dict())
    changed["payload"]["candidate"]["components"]["source:solver.py"] = "d"*64
    result = verify_signed_candidate_evidence(changed, {signer.key_id: signer.public_key_bytes})
    assert not result.valid and any("identity does not recompute" in e for e in result.errors)


def test_untrusted_key_is_rejected():
    _, _, _, envelope = make_case()
    result = verify_signed_candidate_evidence(envelope, {})
    assert not result.valid and "signing key is not trusted" in result.errors


def test_signing_rejects_reference_for_another_candidate():
    candidate, reference, signer, _ = make_case()
    other = CandidateManifest({"source:solver.py": "d"*64, "data:input.json": "b"*64},
                              dependency_closure_complete=True, scope=candidate.scope)
    with pytest.raises(ValueError, match="does not identify"):
        create_signed_candidate_evidence(
            other, reference, verifier_id="v", verifier_version="1", policy_id="p",
            policy_version="1", verdict=Verdict.ABSTAIN, evidence_digest="f"*64, signer=signer)


def test_signing_rejects_incomplete_reference_coverage():
    candidate, _, signer, _ = make_case()
    incomplete = EvidenceReference(candidate.candidate_id, ("source:solver.py",), True)
    with pytest.raises(ValueError, match="complete candidate inventory"):
        create_signed_candidate_evidence(
            candidate, incomplete, verifier_id="v", verifier_version="1", policy_id="p",
            policy_version="1", verdict=Verdict.PASS, evidence_digest="f"*64, signer=signer)


def test_signed_evidence_schema_rejects_modified_reference_coverage():
    _, _, signer, envelope = make_case()
    changed = deepcopy(envelope.to_dict())
    changed["payload"]["evidence_reference"]["dependency_keys"] = ["source:solver.py"]
    result = verify_signed_candidate_evidence(changed, {signer.key_id: signer.public_key_bytes})
    assert not result.valid and any("does not cover" in e for e in result.errors)
