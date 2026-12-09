from cal import TaskSpec, Verdict
from examples.mlflow_cal_010.adapter import summarize_mlflow_run
from examples.mlflow_cal_010.run_demo import HERE, run_demo
from examples.mlflow_cal_010.verifier import MLflowVerifier


def _task():
    return TaskSpec(
        task_id="mlflow-verifier-test",
        operation="inspect_mlflow_run",
        inputs={
            "mlflow_export_path": str(HERE / "mlflow_run.json"),
            "evaluation_path": str(HERE / "evaluation.json"),
            "expected_run_id": "a10c0100c0ffee1234567890abcdef01",
            "expected_experiment_id": "0",
        },
    )


def test_mlflow_run_export_is_bound_to_cal_evidence(tmp_path):
    summary = run_demo(tmp_path)

    assert summary["execution_status"] == "SUCCEEDED"
    assert summary["verification_verdict"] == "PASS"
    assert summary["run"]["run_id"] == "a10c0100c0ffee1234567890abcdef01"
    assert summary["run"]["metrics"]["accuracy"] == 0.875
    assert summary["run"]["recomputed_accuracy"] == 0.875
    assert all(summary["verification_evidence"].values())
    assert summary["ledger_valid"] is True
    assert summary["run_closure_valid"] is True
    assert summary["incomplete_runs"] == 0


def test_mlflow_verifier_rejects_tampered_logged_metric():
    output = summarize_mlflow_run(_task().inputs)
    output["metrics"]["accuracy"] = 1.0

    result = MLflowVerifier().verify(_task(), output)

    assert result.verdict is Verdict.FAIL
    assert result.evidence["output_metrics_match"] is False


def test_mlflow_verifier_rejects_tampered_recomputed_accuracy():
    output = summarize_mlflow_run(_task().inputs)
    output["recomputed_accuracy"] = 1.0

    result = MLflowVerifier().verify(_task(), output)

    assert result.verdict is Verdict.FAIL
    assert result.evidence["recomputed_accuracy_matches"] is False
