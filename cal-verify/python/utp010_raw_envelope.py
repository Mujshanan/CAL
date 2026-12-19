"""Strict raw-envelope parsing and canonicalization for UTP-010.

This module does not verify signatures, resolve trust, bind an expected revision,
or reserve nonces. Its output is untrusted parsed material until later stages
complete. The profile intentionally permits only integer JSON numbers.
"""
from __future__ import annotations

import base64
import binascii
import json
import re
from dataclasses import dataclass
from typing import Any

MAX_ENVELOPE_BYTES = 64 * 1024
CANONICALIZATION_PROFILE = "cal-json-v1"
PROTOCOL_VERSION = "cal-attestation/1"
SCHEMA_VERSION = "cal-attestation-envelope/1"

PAYLOAD_FIELDS = {
    "protocol_version",
    "schema_version",
    "canonicalization_profile",
    "issuer",
    "audience",
    "project_id",
    "revision_id",
    "model_digest",
    "input_digest",
    "dependency_digests",
    "claim_id",
    "verdict",
    "signer_id",
    "key_id",
    "nonce",
}
ENVELOPE_FIELDS = {"payload", "signature"}
SIGNATURE_FIELDS = {"algorithm", "key_id", "value"}
_HEX_256 = re.compile(r"^[0-9a-f]{64}$")


class EnvelopeError(ValueError):
    """Stable parser-stage rejection with a machine-readable reason."""

    def __init__(self, reason_code: str):
        super().__init__(reason_code)
        self.reason_code = reason_code


@dataclass(frozen=True)
class ParsedEnvelope:
    payload: dict[str, Any]
    canonical_payload: bytes
    signature: bytes
    key_id: str


def _reject_constant(_: str) -> None:
    raise EnvelopeError("parse.nonstandard_number")


def _reject_float(_: str) -> None:
    raise EnvelopeError("parse.float_not_allowed")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise EnvelopeError("parse.duplicate_key")
        result[key] = value
    return result


def _require_exact_keys(value: Any, expected: set[str], code: str) -> None:
    if not isinstance(value, dict):
        raise EnvelopeError(code)
    if set(value) != expected:
        raise EnvelopeError(code)


def _require_nonempty_string(value: Any, code: str) -> None:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise EnvelopeError(code)


def _validate_unicode_scalars(value: Any) -> None:
    if isinstance(value, str):
        if any(0xD800 <= ord(char) <= 0xDFFF for char in value):
            raise EnvelopeError("parse.invalid_unicode_scalar")
    elif isinstance(value, list):
        for item in value:
            _validate_unicode_scalars(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            _validate_unicode_scalars(key)
            _validate_unicode_scalars(item)


def _validate_payload(payload: Any) -> dict[str, Any]:
    _require_exact_keys(payload, PAYLOAD_FIELDS, "parse.payload_fields")
    string_fields = PAYLOAD_FIELDS - {"dependency_digests"}
    for field in string_fields:
        _require_nonempty_string(payload[field], "parse.payload_field_type")

    if payload["protocol_version"] != PROTOCOL_VERSION:
        raise EnvelopeError("parse.protocol_unsupported")
    if payload["schema_version"] != SCHEMA_VERSION:
        raise EnvelopeError("parse.schema_unsupported")
    if payload["canonicalization_profile"] != CANONICALIZATION_PROFILE:
        raise EnvelopeError("parse.canonicalization_unsupported")
    if payload["verdict"] not in {"PASS", "FAIL", "ABSTAIN"}:
        raise EnvelopeError("parse.verdict_invalid")

    for field in ("model_digest", "input_digest"):
        if not _HEX_256.fullmatch(payload[field]):
            raise EnvelopeError("parse.digest_invalid")

    dependencies = payload["dependency_digests"]
    if not isinstance(dependencies, list) or any(
        not isinstance(item, str) or not _HEX_256.fullmatch(item)
        for item in dependencies
    ):
        raise EnvelopeError("parse.dependencies_invalid")
    if dependencies != sorted(set(dependencies)):
        raise EnvelopeError("parse.dependencies_not_canonical")
    return payload


def parse_raw_envelope(raw: bytes) -> ParsedEnvelope:
    """Parse exact received bytes and produce the cal-json-v1 signed bytes."""
    if not isinstance(raw, bytes):
        raise TypeError("raw envelope must be bytes")
    if not raw or len(raw) > MAX_ENVELOPE_BYTES:
        raise EnvelopeError("parse.size_invalid")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise EnvelopeError("parse.bom_forbidden")
    try:
        decoded = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise EnvelopeError("parse.invalid_utf8") from exc

    try:
        document = json.loads(
            decoded,
            object_pairs_hook=_unique_object,
            parse_float=_reject_float,
            parse_constant=_reject_constant,
        )
    except EnvelopeError:
        raise
    except (json.JSONDecodeError, RecursionError) as exc:
        raise EnvelopeError("parse.malformed_json") from exc

    _validate_unicode_scalars(document)
    _require_exact_keys(document, ENVELOPE_FIELDS, "parse.envelope_fields")
    payload = _validate_payload(document["payload"])
    signature_obj = document["signature"]
    _require_exact_keys(signature_obj, SIGNATURE_FIELDS, "parse.signature_fields")
    if signature_obj["algorithm"] != "Ed25519":
        raise EnvelopeError("parse.signature_algorithm_unsupported")
    _require_nonempty_string(signature_obj["key_id"], "parse.signature_key_id")
    _require_nonempty_string(signature_obj["value"], "parse.signature_value")
    if signature_obj["key_id"] != payload["key_id"]:
        raise EnvelopeError("parse.signature_key_mismatch")
    try:
        signature = base64.b64decode(signature_obj["value"], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise EnvelopeError("parse.signature_encoding") from exc
    if len(signature) != 64:
        raise EnvelopeError("parse.signature_length")

    try:
        canonical = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except UnicodeEncodeError as exc:
        raise EnvelopeError("parse.invalid_unicode_scalar") from exc
    return ParsedEnvelope(
        payload=payload,
        canonical_payload=canonical,
        signature=signature,
        key_id=signature_obj["key_id"],
    )
