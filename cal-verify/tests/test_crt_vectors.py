import base64
import hashlib
import json
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


FIXTURE = Path(__file__).parents[1] / "vectors" / "crt-valid.json"


def canonical_hash(value):
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def test_python_authored_crt_vector_hashes_and_signature_are_valid():
    vector = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert vector["schema_version"] == "cal-crt/2"

    source = vector["source"]
    target = vector["target"]
    certificate = vector["certificate"]
    decision = vector["decision"]
    authorization = vector["authorization_event"]

    assert canonical_hash(source) == vector["expected"]["source_revision_hash"]
    assert canonical_hash(target) == vector["expected"]["target_revision_hash"]

    cert_payload = {k: v for k, v in certificate.items() if k != "certificate_hash"}
    assert canonical_hash(cert_payload) == certificate["certificate_hash"]

    decision_payload = {k: v for k, v in decision.items()
                         if k not in {"decision_hash", "signature_b64"}}
    assert canonical_hash(decision_payload) == decision["decision_hash"]

    auth_payload = {k: v for k, v in authorization.items()
                    if k not in {"event_hash", "signature_b64"}}
    assert canonical_hash(auth_payload) == authorization["event_hash"]

    auth_input = canonical_hash({
        "source_certificate_hash": certificate["certificate_hash"],
        "target_revision_hash": vector["expected"]["target_revision_hash"],
        "policy_hash": decision["policy_hash"],
        "debit_units": decision["debit_units"],
    })
    assert auth_input == authorization["input_hash"]

    authority_public_key = bytes.fromhex(
        vector["trusted_authority_public_keys"]["cal-authz-01"]
    )
    authority_signature = base64.b64decode(
        authorization["signature_b64"], validate=True
    )
    Ed25519PublicKey.from_public_bytes(authority_public_key).verify(
        authority_signature, authorization["event_hash"].encode("ascii")
    )

    public_key = bytes.fromhex(vector["trusted_public_keys"]["reviewer-B"])
    signature = base64.b64decode(decision["signature_b64"], validate=True)
    Ed25519PublicKey.from_public_bytes(public_key).verify(
        signature, decision["decision_hash"].encode("ascii")
    )

    assert certificate["verdict"] == "PASS"
    assert certificate["issuer_id"] != decision["principal_id"]
    assert target["parent_state_hash"] == vector["expected"]["source_revision_hash"]
    assert target["requirements_hash"] == source["requirements_hash"]
    assert 0 < decision["debit_units"] <= certificate["remaining_slack_units"]
    assert certificate["remaining_slack_units"] - decision["debit_units"] == (
        vector["expected"]["remaining_slack_units"]
    )


def test_forged_authority_signature_negative_vector_is_rejected():
    negative = json.loads(
        (Path(__file__).parents[1] / "vectors" / "crt-forged-authority.json")
        .read_text(encoding="utf-8")
    )
    base = json.loads((Path(__file__).parents[1] / "vectors" / negative["base_vector"])
                      .read_text(encoding="utf-8"))
    assert negative["schema_version"] == "cal-crt-negative/1"
    authorization = base["authorization_event"]
    unsigned = {
        key: value for key, value in authorization.items()
        if key not in {"event_hash", "signature_b64"}
    }
    assert canonical_hash(unsigned) == authorization["event_hash"]

    public_key = bytes.fromhex(
        base["trusted_authority_public_keys"][authorization["authority_id"]]
    )
    forged_signature = base64.b64decode(
        negative["mutation"]["replacement"], validate=True
    )
    with pytest.raises(InvalidSignature):
        Ed25519PublicKey.from_public_bytes(public_key).verify(
            forged_signature, authorization["event_hash"].encode("ascii")
        )


def test_tampered_crt_decision_is_detected_by_frozen_vector():
    vector = json.loads(FIXTURE.read_text(encoding="utf-8"))
    decision = dict(vector["decision"])
    decision["debit_units"] = 1
    payload = {k: v for k, v in decision.items()
               if k not in {"decision_hash", "signature_b64"}}
    assert canonical_hash(payload) != decision["decision_hash"]
