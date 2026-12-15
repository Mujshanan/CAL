import json
from pathlib import Path

import pytest

from cal_ml_opt_002.canonical import (
    CanonicalizationError,
    canonical_json_bytes,
    sha256_digest,
)

GOLDEN_VECTORS = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "canonical_golden_vectors.json"
)


@pytest.mark.parametrize("vector", json.loads(GOLDEN_VECTORS.read_text(encoding="utf-8")), ids=lambda x: x["name"])
def test_shared_python_rust_golden_vectors(vector):
    assert canonical_json_bytes(vector["value"]).decode("utf-8") == vector["canonical"]
    assert sha256_digest(vector["value"]) == vector["sha256"]


def test_unicode_nfc_is_canonical():
    assert canonical_json_bytes({"label": "é"}) == canonical_json_bytes({"label": "é"})


def test_normalized_key_collision_is_rejected():
    with pytest.raises(CanonicalizationError):
        canonical_json_bytes({"é": 1, "é": 2})


def test_floats_and_non_string_keys_are_rejected():
    with pytest.raises(CanonicalizationError):
        canonical_json_bytes({"x": 0.1})
    with pytest.raises(CanonicalizationError):
        canonical_json_bytes({1: "not allowed"})



def test_integer_outside_rust_interoperable_range_is_rejected():
    with pytest.raises(CanonicalizationError):
        canonical_json_bytes({"n": 18446744073709551616})
    with pytest.raises(CanonicalizationError):
        canonical_json_bytes({"n": -9223372036854775809})
