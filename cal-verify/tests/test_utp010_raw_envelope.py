import base64
import json

import pytest

from utp010_raw_envelope import (
    CANONICALIZATION_PROFILE,
    PROTOCOL_VERSION,
    SCHEMA_VERSION,
    EnvelopeError,
    parse_raw_envelope,
)


def payload():
    return {
        "protocol_version": PROTOCOL_VERSION,
        "schema_version": SCHEMA_VERSION,
        "canonicalization_profile": CANONICALIZATION_PROFILE,
        "issuer": "test-issuer",
        "audience": "test-project",
        "project_id": "project-1",
        "revision_id": "revision-1",
        "model_digest": "1" * 64,
        "input_digest": "2" * 64,
        "dependency_digests": ["3" * 64, "4" * 64],
        "claim_id": "cal.structural-check",
        "verdict": "PASS",
        "signer_id": "signer-1",
        "key_id": "key-1",
        "nonce": "nonce-1",
    }


def envelope_bytes(p=None):
    p = payload() if p is None else p
    doc = {
        "payload": p,
        "signature": {
            "algorithm": "Ed25519",
            "key_id": p["key_id"],
            "value": base64.b64encode(bytes(64)).decode("ascii"),
        },
    }
    return json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode()


def test_valid_raw_envelope_yields_canonical_payload_but_not_verification():
    parsed = parse_raw_envelope(envelope_bytes())
    assert parsed.payload["project_id"] == "project-1"
    assert parsed.canonical_payload.startswith(b'{"audience":"test-project"')
    assert len(parsed.signature) == 64
    # Parser output is not a signature-verification result.


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        (b'{"payload":{},"payload":{},"signature":{}}', "parse.duplicate_key"),
        (b"\xef\xbb\xbf{}", "parse.bom_forbidden"),
        (b"\xff", "parse.invalid_utf8"),
        (b'{"payload":{"x":1.5},"signature":{}}', "parse.float_not_allowed"),
        (b'{"payload":{"x":NaN},"signature":{}}', "parse.nonstandard_number"),
    ],
)
def test_rejects_ambiguous_or_noncanonical_json(raw, reason):
    with pytest.raises(EnvelopeError) as exc:
        parse_raw_envelope(raw)
    assert exc.value.reason_code == reason


def test_rejects_nested_duplicate_keys():
    raw = b'{"payload":{"x":1,"x":2},"signature":{}}'
    with pytest.raises(EnvelopeError, match="parse.duplicate_key"):
        parse_raw_envelope(raw)


def test_rejects_unknown_payload_fields():
    p = payload()
    p["unexpected"] = "must-not-be-ignored"
    with pytest.raises(EnvelopeError, match="parse.payload_fields"):
        parse_raw_envelope(envelope_bytes(p))


def test_rejects_unsorted_dependency_closure():
    p = payload()
    p["dependency_digests"].reverse()
    with pytest.raises(EnvelopeError, match="parse.dependencies_not_canonical"):
        parse_raw_envelope(envelope_bytes(p))


def test_rejects_signature_key_id_mismatch():
    raw = envelope_bytes().replace(b'"key_id":"key-1","value"', b'"key_id":"other","value"')
    with pytest.raises(EnvelopeError, match="parse.signature_key_mismatch"):
        parse_raw_envelope(raw)


def test_rejects_non_ed25519_algorithm():
    raw = envelope_bytes().replace(b'"Ed25519"', b'"RSA-PSS"')
    with pytest.raises(EnvelopeError, match="parse.signature_algorithm_unsupported"):
        parse_raw_envelope(raw)


def test_rejects_wrong_signature_length():
    raw = envelope_bytes().replace(
        base64.b64encode(bytes(64)), base64.b64encode(bytes(63))
    )
    with pytest.raises(EnvelopeError, match="parse.signature_length"):
        parse_raw_envelope(raw)


def test_rejects_unpaired_unicode_surrogate():
    raw = envelope_bytes().replace(b'"test-issuer"', b'"\\ud800"')
    with pytest.raises(EnvelopeError, match="parse.invalid_unicode_scalar"):
        parse_raw_envelope(raw)
