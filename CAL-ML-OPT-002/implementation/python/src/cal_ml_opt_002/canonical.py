"""CAL-CJSON-1: restricted deterministic JSON canonicalization."""

from __future__ import annotations

import hashlib
import json
import unicodedata
from typing import Any


class CanonicalizationError(ValueError):
    """Raised when a value is outside the CAL-CJSON-1 data model."""


def _encode(value: Any) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        if value < -(1 << 63) or value > (1 << 64) - 1:
            raise CanonicalizationError("integer is outside the signed-64/unsigned-64 interoperable range")
        return str(value)
    if isinstance(value, float):
        raise CanonicalizationError(
            "CAL-CJSON-1 rejects binary floating-point values; use a "
            "schema-governed decimal string with explicit units"
        )
    if isinstance(value, str):
        normalized = unicodedata.normalize("NFC", value)
        return json.dumps(normalized, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(_encode(item) for item in value) + "]"
    if isinstance(value, dict):
        normalized_items: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise CanonicalizationError("object keys must be strings")
            normalized_key = unicodedata.normalize("NFC", key)
            if normalized_key in normalized_items:
                raise CanonicalizationError(
                    "object contains keys that collide after Unicode NFC normalization"
                )
            normalized_items[normalized_key] = item
        return "{" + ",".join(
            _encode(key) + ":" + _encode(normalized_items[key])
            for key in sorted(normalized_items)
        ) + "}"
    raise CanonicalizationError(f"unsupported value type: {type(value).__name__}")


def canonical_json_bytes(value: Any) -> bytes:
    """Return CAL-CJSON-1 canonical UTF-8 bytes."""
    try:
        return _encode(value).encode("utf-8")
    except UnicodeEncodeError as exc:
        raise CanonicalizationError("value cannot be encoded as UTF-8") from exc


def sha256_digest(value: Any) -> str:
    """Hash a value using CAL-CJSON-1 followed by SHA-256."""
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()
