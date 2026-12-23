import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
from cal_verify import input_digest, verify  # noqa: E402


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
    assert verify(item)["reason"] == "NO_SUPPORTED_GERSHGORIN_SPD_CERTIFICATE"


def test_out_of_range_policy_abstains():
    item = json.loads((ROOT / "vectors/vectors.json").read_text())["cases"][0]["input"]
    item["policy"]["max_backward_error"] = 2.0
    assert verify(item)["verdict"] == "ABSTAIN"


def test_uncertified_spectral_comparisons_abstain():
    vectors = json.loads((ROOT / "vectors/vectors.json").read_text())
    expected = json.loads((ROOT / "vectors/expected.json").read_text())["expected"]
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
