from __future__ import annotations
import base64
import copy
import hashlib
import json
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "python"))
from crt_transfer import check_transfer  # noqa: E402


# Deterministic TEST-ONLY seeds. Never reuse these keys outside conformance tests.
_REVIEWER_SEED = bytes(range(32))
_AUTHORITY_SEED = bytes(range(32, 64))


def _public_hex(seed):
    return (
        Ed25519PrivateKey.from_private_bytes(seed)
        .public_key()
        .public_bytes(Encoding.Raw, PublicFormat.Raw)
        .hex()
    )


def _resign_candidate(candidate):
    """Recompute all dependent hashes/signatures after a semantic mutation."""
    cert = candidate["certificate"]
    decision = candidate["decision"]
    auth = candidate["authorization_event"]
    cert["certificate_hash"] = canonical_hash(
        {k: v for k, v in cert.items() if k != "certificate_hash"}
    )
    target_hash = canonical_hash(candidate["target"])
    decision["source_certificate_hash"] = cert["certificate_hash"]
    decision["target_revision_hash"] = target_hash
    auth["input_hash"] = canonical_hash({
        "source_certificate_hash": cert["certificate_hash"],
        "target_revision_hash": target_hash,
        "policy_hash": decision["policy_hash"],
        "debit_units": decision["debit_units"],
    })
    auth_payload = {k: v for k, v in auth.items() if k not in ("event_hash", "signature_b64")}
    auth["event_hash"] = canonical_hash(auth_payload)
    decision["authorization_event_hash"] = auth["event_hash"]
    decision_payload = {
        k: v for k, v in decision.items()
        if k not in ("decision_hash", "signature_b64")
    }
    decision["decision_hash"] = canonical_hash(decision_payload)
    reviewer = Ed25519PrivateKey.from_private_bytes(_REVIEWER_SEED)
    authority = Ed25519PrivateKey.from_private_bytes(_AUTHORITY_SEED)
    decision["signature_b64"] = base64.b64encode(
        reviewer.sign(decision["decision_hash"].encode("ascii"))
    ).decode("ascii")
    auth["signature_b64"] = base64.b64encode(
        authority.sign(auth["event_hash"].encode("ascii"))
    ).decode("ascii")
    candidate["trusted_public_keys"] = {
        decision["principal_id"]: _public_hex(_REVIEWER_SEED)
    }
    candidate["trusted_authority_public_keys"] = {
        auth["authority_id"]: _public_hex(_AUTHORITY_SEED)
    }


def canonical_hash(value):
    raw = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

def _mutate(value, mutation):
    target = value
    path = mutation["path"]
    for key in path[:-1]:
        target = target[key]
    if mutation["op"] == "set":
        target[path[-1]] = mutation["value"]
    elif mutation["op"] == "remove":
        del target[path[-1]]
    else:
        raise AssertionError(f"unknown mutation operation: {mutation['op']}")

def test_shared_crt_transfer_conformance_catalogue():
    base = json.loads((ROOT / "vectors" / "crt-valid.json").read_text())
    catalogue = json.loads((ROOT / "vectors" / "crt-transfer-catalogue.json").read_text())
    assert catalogue["schema_version"] == "cal-crt-conformance/1"
    assert check_transfer(base)["eligibility"] == "ELIGIBLE_FOR_LEDGER_COMMIT"
    for case in catalogue["cases"]:
        candidate = copy.deepcopy(base)
        for mutation in case["mutations"]:
            _mutate(candidate, mutation)
        if case.get("resign"):
            _resign_candidate(candidate)
        observed = check_transfer(candidate)
        assert observed["eligibility"] == "ABSTAIN", case["id"]
        assert observed["reason"] == case["expected_reason"], case["id"]
