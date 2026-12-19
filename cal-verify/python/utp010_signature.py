"""Ed25519 verification over UTP-010 canonical payload bytes.

The public key is supplied by the caller's trusted-key context. This function
does not establish that the key context itself is authentic or current.
"""
from __future__ import annotations

import base64
import binascii

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from utp010_raw_envelope import ParsedEnvelope


def verify_ed25519(parsed: ParsedEnvelope, public_key_b64: str) -> bool:
    try:
        public_key = base64.b64decode(public_key_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("trust.key_encoding") from exc
    if len(public_key) != 32:
        raise ValueError("trust.key_length")
    try:
        verifier = Ed25519PublicKey.from_public_bytes(public_key)
        verifier.verify(parsed.signature, parsed.canonical_payload)
    except InvalidSignature:
        return False
    except ValueError as exc:
        raise ValueError("trust.key_invalid") from exc
    return True
