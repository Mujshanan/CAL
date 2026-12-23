import json
import math
import sys
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
from cal_verify import _u64, _parse_csr, input_digest, matrix_digest, verify  # noqa: E402


def test_frozen_python_vectors_match_expected():
    vectors = json.loads((ROOT / "vectors/vectors.json").read_text())
    expected = json.loads((ROOT / "vectors/expected.json").read_text())["expected"]
    assert len({case["id"] for case in vectors["cases"]}) == len(vectors["cases"])
    assert {case["id"] for case in vectors["cases"]} == set(expected)
    for item in vectors["cases"]:
        result = verify(item["input"])
        assert {"verdict": result["verdict"], "reason": result["reason"]} == expected[item["id"]]


def test_provenance_digest_changes_when_refinement_evidence_changes():
    item = json.loads((ROOT / "vectors/vectors.json").read_text())["cases"][0]["input"]
    before = input_digest(item)
    changed = json.loads(json.dumps(item))
    changed["refinement_log"][0]["residual_inf"] += 0.25
    assert input_digest(changed) != before


def test_unknown_schema_abstains():
    result = verify({"schema_version": "cal-verify/999"})
    assert result["verdict"] == "ABSTAIN"


def test_missing_provenance_abstains():
    item = json.loads((ROOT / "vectors/vectors.json").read_text())["cases"][0]["input"]
    item.pop("provenance")
    assert verify(item)["verdict"] == "ABSTAIN"


def test_unknown_contract_fields_abstain():
    item = json.loads((ROOT / "vectors/vectors.json").read_text())["cases"][0]["input"]
    item["unexpected"] = True
    assert verify(item)["verdict"] == "ABSTAIN"


def test_unsupported_conditioning_domain_abstains():
    vectors = json.loads((ROOT / "vectors/vectors.json").read_text())
    item = next(x["input"] for x in vectors["cases"] if x["id"] == "unsupported-spd-certificate-abstain")
    assert verify(item)["verdict"] == "ABSTAIN"
    assert verify(item)["reason"] == "GERSHGORIN_OUTWARD_ENCLOSURE_UNAVAILABLE"


def test_out_of_range_policy_abstains():
    item = json.loads((ROOT / "cal-verify/vectors/vectors.json").read_text())["cases"][0]["input"]
    item["policy"]["max_backward_error"] = 2.0
    assert verify(item)["verdict"] == "ABSTAIN"


def test_uncertified_spectral_comparisons_abstain():
    vectors = json.loads((ROOT / "vectors/vectors.json").read_text())
    selected = {
        "condition-bound-fail",
        "certificate-lower-bound-overclaim-fail",
        "certificate-upper-bound-underclaim-fail",
        "condition-number-underclaim-fail",
    }
    for item in vectors["cases"]:
        if item["id"] in selected:
            result = verify(item["input"])
            assert result["verdict"] == "ABSTAIN"
            assert result["reason"] == "NUMERICAL_PREDICATE_NOT_CERTIFIED"


def test_gershgorin_certificate_abstains_without_outward_enclosures():
    vectors = json.loads((ROOT / "vectors/vectors.json").read_text())
    item = next(x["input"] for x in vectors["cases"] if x["id"] == "spd-2x2-pass")
    result = verify(item)
    assert result["verdict"] == "ABSTAIN"
    assert result["reason"] == "GERSHGORIN_OUTWARD_ENCLOSURE_UNAVAILABLE"


def test_approximate_symmetry_counterexample_fails_closed():
    vectors = json.loads((ROOT / "vectors/vectors.json").read_text())
    item = next(x["input"] for x in vectors["cases"] if x["id"] == "approx-symmetry-indefinite-part-false-pass")
    result = verify(item)
    assert result["verdict"] == "FAIL"
    assert result["reason"] == "MATRIX_NOT_SYMMETRIC"


def test_unsigned_integer_overflow_abstains():
    vectors = json.loads((ROOT / "vectors/vectors.json").read_text())
    item = next(x for x in vectors["cases"] if x["id"] == "u64-refinement-index-overflow-abstain")
    result = verify(item["input"])
    assert result["verdict"] == "ABSTAIN"
    assert result["reason"] == "INVALID_OR_INCOMPLETE_EVIDENCE"


def _production_case_with_matrix(matrix):
    vectors = json.loads((ROOT / "vectors/vectors.json").read_text())
    case = next(
        item["input"]
        for item in vectors["cases"]
        if item["id"] == "spd-2x2-pass"
    )
    case = json.loads(json.dumps(case))
    case["matrix"] = matrix
    case["conditioning_certificate"]["matrix_sha256"] = matrix_digest(matrix)
    case["provenance"]["input_sha256"] = input_digest(case)
    return case


def test_production_parser_accepts_canonical_symmetric_csr():
    matrix = {
        "n": 2,
        "indptr": [0, 2, 4],
        "indices": [0, 1, 0, 1],
        "data": [2.0, 0.5, 0.5, 3.0],
    }
    n, indptr, indices, data = _parse_csr(matrix)
    assert (n, indptr, indices, data) == (
        2,
        [0, 2, 4],
        [0, 1, 0, 1],
        [2.0, 0.5, 0.5, 3.0],
    )
    result = verify(_production_case_with_matrix(matrix))
    assert result["verdict"] == "ABSTAIN"
    assert result["reason"] == "NUMERICAL_PREDICATE_NOT_CERTIFIED"


def test_production_verifier_rejects_omitted_mirrored_sparse_entry():
    matrix = {
        "n": 2,
        "indptr": [0, 2, 3],
        "indices": [0, 1, 1],
        "data": [2.0, 0.5, 3.0],
    }
    result = verify(_production_case_with_matrix(matrix))
    assert result["verdict"] == "FAIL"
    assert result["reason"] == "MATRIX_NOT_SYMMETRIC"


def test_production_verifier_rejects_one_ulp_mirror_mismatch():
    matrix = {
        "n": 2,
        "indptr": [0, 2, 4],
        "indices": [0, 1, 0, 1],
        "data": [2.0, 0.5, math.nextafter(0.5, math.inf), 3.0],
    }
    result = verify(_production_case_with_matrix(matrix))
    assert result["verdict"] == "FAIL"
    assert result["reason"] == "MATRIX_NOT_SYMMETRIC"


def test_production_parser_rejects_duplicate_or_unsorted_csr_columns():
    invalid_matrices = [
        {
            "n": 2,
            "indptr": [0, 2, 2],
            "indices": [0, 0],
            "data": [1.0, 2.0],
        },
        {
            "n": 2,
            "indptr": [0, 2, 2],
            "indices": [1, 0],
            "data": [1.0, 2.0],
        },
    ]
    for matrix in invalid_matrices:
        try:
            _parse_csr(matrix)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid CSR column ordering was accepted")


def test_production_parser_rejects_nonfinite_matrix_values():
    matrix = {
        "n": 1,
        "indptr": [0, 1],
        "indices": [0],
        "data": [float("nan")],
    }
    try:
        _parse_csr(matrix)
    except ValueError:
        pass
    else:
        raise AssertionError("non-finite matrix value was accepted")


def test_matrix_digest_preserves_signed_zero_with_cross_language_golden_values():
    positive_zero = {
        "n": 1, "indptr": [0, 1], "indices": [0], "data": [0.0]
    }
    negative_zero = {
        "n": 1, "indptr": [0, 1], "indices": [0], "data": [-0.0]
    }
    assert matrix_digest(positive_zero) == "8b6c6a6e89adddeb1537c068dd979d8aaeef8f593686c218be39d45f1699c357"
    assert matrix_digest(negative_zero) == "86fe9d7124eec9df7bfb3ca22eda3c6c1ccfd88ddedb5241389088130c9c8399"
    assert matrix_digest(positive_zero) != matrix_digest(negative_zero)
    assert _u64(0) == bytes(8)
    assert _u64(2**64 - 1) == bytes([0xFF]) * 8
    try:
        _u64(2**64)
    except (OverflowError, struct.error):
        pass
    else:
        raise AssertionError("u64 overflow was accepted")
