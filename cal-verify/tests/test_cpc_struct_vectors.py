"""Cross-language CPC-STRUCT fixture contract tests (v0.1.0)."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "cpc-struct" / "v0.1.0"


def load(name):
    return json.loads((SUITE / name).read_text(encoding="utf-8"))


def test_fixture_cardinality_and_unique_ids():
    data = load("fixtures.json")
    cases = data["cases"]
    assert data["fixture_schema"] == "cpc-struct/0.1.0"
    assert len(cases) == 24
    assert len({case["id"] for case in cases}) == 24
    assert sum(case["polarity"] == "negative" for case in cases) == 12
    assert sum(case["polarity"] == "positive" for case in cases) == 12


def test_every_pair_has_one_negative_and_one_positive_control():
    pairs = {}
    for case in load("fixtures.json")["cases"]:
        pairs.setdefault(case["pair_id"], []).append(case)
    assert len(pairs) == 12
    for pair in pairs.values():
        assert len(pair) == 2
        assert {item["polarity"] for item in pair} == {"negative", "positive"}
        assert pair[0]["obligation"] == pair[1]["obligation"]


def test_verdict_and_lifecycle_contract_is_fail_closed():
    for case in load("fixtures.json")["cases"]:
        expected = case["expected"]
        assert expected["verdict"] in {"PASS", "FAIL", "ABSTAIN"}
        assert expected["lifecycle"] in {"INHERIT", "TRANSFORM", "REVERIFY", "WITHDRAW"}
        if case["polarity"] == "positive":
            assert expected["verdict"] == "PASS"
            assert expected["lifecycle"] in {"INHERIT", "TRANSFORM"}
        else:
            assert expected["verdict"] in {"FAIL", "ABSTAIN"}
            assert expected["lifecycle"] in {"WITHDRAW", "REVERIFY"}


def test_fail_and_abstain_are_not_collapsed():
    by_id = {c["id"]: c for c in load("fixtures.json")["cases"]}
    assert by_id["NEG-02"]["expected"]["verdict"] == "FAIL"
    assert by_id["NEG-03"]["expected"]["verdict"] == "ABSTAIN"
    assert by_id["NEG-04"]["expected"]["verdict"] == "ABSTAIN"
    assert by_id["NEG-06"]["expected"]["verdict"] == "FAIL"
    assert by_id["NEG-10"]["expected"]["verdict"] == "FAIL"


def test_sha256_manifest_matches_exact_file_bytes():
    manifest = load("SHA256SUMS.json")
    assert manifest["hash_algorithm"] == "SHA-256"
    for name, expected in manifest["files"].items():
        actual = hashlib.sha256((SUITE / name).read_bytes()).hexdigest()
        assert actual == expected, name
