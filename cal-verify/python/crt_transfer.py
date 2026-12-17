"""Python reference for the CAL-CRT-001 one-hop transfer guard."""
from __future__ import annotations
import base64
import hashlib
import json
from typing import Any
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

def canonical_hash(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

def _without(value: dict[str, Any], *keys: str) -> dict[str, Any]:
    return {key: item for key, item in value.items() if key not in keys}

def _sha256(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(ch in "0123456789abcdef" for ch in value)

def _abstain(reason: str) -> dict[str, Any]:
    return {"eligibility": "ABSTAIN", "reason": reason}

def check_transfer(vector: dict[str, Any]) -> dict[str, Any]:
    """Check transfer eligibility. This does not append a durable ledger event."""
    try:
        source, target = vector["source"], vector["target"]
        cert, decision, auth = vector["certificate"], vector["decision"], vector["authorization_event"]
        if canonical_hash(_without(cert, "certificate_hash")) != cert["certificate_hash"]:
            return _abstain("CERTIFICATE_HASH_MISMATCH")
        if canonical_hash(_without(decision, "decision_hash", "signature_b64")) != decision["decision_hash"]:
            return _abstain("DECISION_HASH_MISMATCH")
        reviewer_key = bytes.fromhex(vector["trusted_public_keys"][decision["principal_id"]])
        reviewer_sig = base64.b64decode(decision["signature_b64"], validate=True)
        Ed25519PublicKey.from_public_bytes(reviewer_key).verify(reviewer_sig, decision["decision_hash"].encode("ascii"))
    except (KeyError, TypeError, ValueError, InvalidSignature, UnicodeError):
        return _abstain("UNTRUSTED_OR_INVALID_REVIEWER_SIGNATURE")
    try:
        auth_payload = _without(auth, "event_hash", "signature_b64")
        authority_key = bytes.fromhex(vector["trusted_authority_public_keys"][auth["authority_id"]])
        authority_sig = base64.b64decode(auth["signature_b64"], validate=True)
        Ed25519PublicKey.from_public_bytes(authority_key).verify(authority_sig, auth["event_hash"].encode("ascii"))
        target_hash = canonical_hash(target)
        auth_input = canonical_hash({
            "source_certificate_hash": cert["certificate_hash"],
            "target_revision_hash": target_hash,
            "policy_hash": decision["policy_hash"],
            "debit_units": decision["debit_units"],
        })
        auth_valid = (
            canonical_hash(auth_payload) == auth["event_hash"]
            and auth["event_hash"] == decision["authorization_event_hash"]
            and auth["authorized"] is True
            and auth["principal_id"] == decision["principal_id"]
            and auth["operation"] == "certificate_transfer"
            and auth["action"] == "TRANSFER"
            and auth["scope"] == "certificate:transfer"
            and auth["task_id"] == target["revision_id"]
            and auth["manifest_hash"] == decision["policy_hash"]
            and auth["input_hash"] == auth_input
            and auth["authority_id"] != decision["principal_id"]
        )
        if not auth_valid:
            return _abstain("AUTHORIZATION_EVENT_INVALID_OR_OUT_OF_SCOPE")
    except (KeyError, TypeError, ValueError, InvalidSignature, UnicodeError):
        return _abstain("AUTHORIZATION_EVENT_INVALID_OR_OUT_OF_SCOPE")

    identities = [
        cert["revision_hash"], cert["requirements_hash"], cert["contract_hash"], cert["evidence_hash"],
        decision["source_certificate_hash"], decision["source_revision_hash"],
        decision["target_revision_hash"], decision["policy_hash"], decision["authorization_event_hash"],
    ]
    if not all(_sha256(value) for value in identities):
        return _abstain("MALFORMED_SHA256_IDENTITY")
    if cert["verdict"] != "PASS":
        return _abstain("SOURCE_CERTIFICATE_NOT_PASS")
    if cert["issuer_id"] == decision["principal_id"]:
        return _abstain("CERTIFICATE_ISSUER_SELF_APPROVAL")
    if cert["project_id"] != source["project_id"] or target["project_id"] != source["project_id"]:
        return _abstain("PROJECT_IDENTITY_MISMATCH")
    source_hash = canonical_hash(source)
    if cert["revision_hash"] != source_hash:
        return _abstain("SOURCE_CERTIFICATE_REVISION_MISMATCH")
    if target["parent_state_hash"] != source_hash:
        return _abstain("TARGET_NOT_IMMEDIATE_CHILD")
    if source_hash == target_hash:
        return _abstain("IDENTICAL_SOURCE_AND_TARGET")
    if cert["requirements_hash"] != source["requirements_hash"] or target["requirements_hash"] != source["requirements_hash"]:
        return _abstain("REQUIREMENTS_CHANGED_RECERTIFICATION_REQUIRED")
    if (
        decision["source_certificate_hash"] != cert["certificate_hash"]
        or decision["source_revision_hash"] != source_hash
        or decision["target_revision_hash"] != target_hash
    ):
        return _abstain("DECISION_REVISION_BINDING_MISMATCH")
    if decision["action"] != "TRANSFER":
        return _abstain("TRANSFER_NOT_AUTHORIZED_BY_DECISION")
    debit = decision["debit_units"]
    if isinstance(debit, bool) or not isinstance(debit, int) or debit <= 0:
        return _abstain("POSITIVE_SLACK_DEBIT_REQUIRED")
    if debit > cert["remaining_slack_units"]:
        return _abstain("SLACK_DEBIT_EXCEEDS_AVAILABLE")
    return {
        "eligibility": "ELIGIBLE_FOR_LEDGER_COMMIT",
        "reason": "ELIGIBLE",
        "remaining_slack_units": cert["remaining_slack_units"] - debit,
        "decision_hash": decision["decision_hash"],
    }
