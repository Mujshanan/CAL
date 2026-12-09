import hashlib
import json
from pathlib import Path

from cal import Verdict
from examples.cal_witness_011.builder import build_numerical_witness
from examples.cal_witness_011.run_demo import run_demo
from examples.cal_witness_011.verifier import check_proof_package


def _build(tmp_path):
    return build_numerical_witness({
        "output_dir": str(tmp_path / "package"),
        "seed": 17,
        "ants": 8,
        "iterations": 8,
    })


def test_numerical_witness_passes_cal_lifecycle(tmp_path):
    summary = run_demo(tmp_path)

    assert summary["execution_status"] == "SUCCEEDED"
    assert summary["verification_verdict"] == "PASS"
    assert summary["verification_evidence"]["valid"] is True
    assert summary["verification_evidence"]["dual_constraints_ok"] is True
    assert summary["verification_evidence"]["max_kkt_violation"] <= 0.15
    assert summary["ledger_valid"] is True
    assert summary["run_closure_valid"] is True
    assert summary["incomplete_runs"] == 0


def test_checker_rejects_witness_file_tampering(tmp_path):
    package = _build(tmp_path)
    witness_path = package["witness_path"]
    with open(witness_path, "a", encoding="utf-8") as stream:
        stream.write(" ")

    result = check_proof_package(package["manifest_path"], witness_path)

    assert result["valid"] is False
    assert result["witness_digest_matches"] is False


def test_checker_rejects_invalid_dual_witness_even_with_updated_digest(tmp_path):
    package = _build(tmp_path)
    witness_path = package["witness_path"]
    manifest_path = package["manifest_path"]
    witness = json.loads(Path(witness_path).read_text(encoding="utf-8"))
    witness["model"]["dual_alphas"][0] += 0.5
    with open(witness_path, "w", encoding="utf-8") as stream:
        json.dump(witness, stream, sort_keys=True)
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    manifest["witness_sha256"] = hashlib.sha256(Path(witness_path).read_bytes()).hexdigest()
    with open(manifest_path, "w", encoding="utf-8") as stream:
        json.dump(manifest, stream, sort_keys=True)

    result = check_proof_package(manifest_path, witness_path)

    assert result["valid"] is False
    assert result["dual_constraints_ok"] is False

def test_checker_rejects_inflated_tolerance(tmp_path):
    package = _build(tmp_path)
    manifest_path = Path(package["manifest_path"])
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["kkt_max_violation"] = 1000.0
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    result = check_proof_package(package["manifest_path"], package["witness_path"])

    assert result["valid"] is False
    assert result["claim_matches"] is False
