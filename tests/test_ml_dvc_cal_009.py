from copy import deepcopy

from cal import TaskSpec, Verdict
from examples.ml_dvc_cal_009.adapter import summarize_dataset
from examples.ml_dvc_cal_009.run_demo import PROJECT, run_demo
from examples.ml_dvc_cal_009.verifier import DVCVerifier


def _task():
    return TaskSpec(
        task_id="dvc-cal-verifier-test",
        operation="inspect_dvc_dataset",
        inputs={
            "dvc_project": str(PROJECT),
            "stage": "prepare",
            "output_rel": "dataset.csv",
            "dependency_rel": "raw.csv",
        },
    )


def test_dvc_lock_metadata_is_bound_to_cal_evidence(tmp_path):
    summary = run_demo(tmp_path)

    assert summary["execution_status"] == "SUCCEEDED"
    assert summary["verification_verdict"] == "PASS"
    assert summary["output"]["row_count"] == 4
    assert summary["output"]["class_counts"] == {"-1": 2, "1": 2}
    assert all(summary["verification_evidence"].values())
    assert summary["ledger_valid"] is True
    assert summary["run_closure_valid"] is True
    assert summary["incomplete_runs"] == 0


def test_dvc_verifier_rejects_tampered_reported_digest():
    output = summarize_dataset(_task().inputs)
    output["sha256"] = "0" * 64

    result = DVCVerifier().verify(_task(), output)

    assert result.verdict is Verdict.FAIL
    assert result.evidence["sha256_matches"] is False


def test_dvc_verifier_rejects_tampered_dataset_summary():
    output = summarize_dataset(_task().inputs)
    output["row_count"] = 400

    result = DVCVerifier().verify(_task(), output)

    assert result.verdict is Verdict.FAIL
    assert result.evidence["row_count_matches"] is False


def test_dvc_verifier_rejects_modified_materialized_file(tmp_path):
    output = summarize_dataset(_task().inputs)
    dataset = PROJECT / "dataset.csv"
    original = dataset.read_bytes()
    try:
        dataset.write_bytes(original + b"2,2,1\n")
        result = DVCVerifier().verify(_task(), output)
    finally:
        dataset.write_bytes(original)

    assert result.verdict is Verdict.FAIL
    assert result.evidence["dvc_output_md5_matches"] is False
