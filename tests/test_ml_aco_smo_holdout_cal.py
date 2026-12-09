from examples.ml_aco_smo_holdout_cal.run_demo import run_demo
from examples.ml_aco_smo_holdout_cal.solver import (
    C_GRID, GAMMA_GRID, make_dataset, optimize_and_train, split_dataset,
)
from examples.ml_aco_smo_holdout_cal.verifier import HoldoutVerifier
from cal import TaskSpec, Verdict


def _task():
    return TaskSpec(
        task_id="verifier-tamper-test",
        operation="tune_train_evaluate_svm",
        inputs={
            "dataset_id": "synthetic-concentric-circles-v1",
            "dataset_seed": 2026,
            "points_per_class": 40,
            "aco_seed": 31,
            "ants": 8,
            "iterations": 8,
            "C_grid": list(C_GRID),
            "gamma_grid": list(GAMMA_GRID),
            "holdout_acceptance_threshold": 0.80,
        },
    )


def test_holdout_workflow_completes_with_cal_evidence(tmp_path):
    summary = run_demo(tmp_path)
    assert summary["execution_status"] == "SUCCEEDED"
    assert summary["verification_verdict"] == "PASS"
    assert summary["test_accuracy"] >= 0.80
    assert summary["test_count"] == 16
    assert summary["split_sizes"] == {"train": 48, "validation": 16, "test": 16}
    assert summary["candidate_evaluations"] >= 1
    assert summary["training_converged"] is True
    assert summary["ledger_valid"] is True
    assert summary["run_closure_valid"] is True
    assert summary["incomplete_runs"] == 0
    assert (tmp_path / "cal-evidence.sqlite").is_file()
    assert (tmp_path / "summary.json").is_file()
    assert "cal.authorization" in summary["event_types"]
    assert "cal.execution.completed" in summary["event_types"]
    assert "cal.verification.completed" in summary["event_types"]
    assert "cal.run.completed" in summary["event_types"]


def test_dataset_splits_are_disjoint_and_reproducible():
    rows = make_dataset()
    splits = split_dataset(rows)
    ids = [set(row["id"] for row in part) for part in splits.values()]
    assert len(rows) == 80
    assert [len(part) for part in splits.values()] == [48, 16, 16]
    assert not (ids[0] & ids[1] or ids[0] & ids[2] or ids[1] & ids[2])
    assert make_dataset() == rows


def test_verifier_rejects_tampered_test_metric():
    task = _task()
    output = optimize_and_train(dict(task.inputs))
    output["final_test_accuracy"] = 1.0 - output["final_test_accuracy"]
    result = HoldoutVerifier().verify(task, output)
    assert result.verdict is Verdict.FAIL
    assert "reported test accuracy" in result.reason


def test_verifier_rejects_test_rows_in_aco_trace():
    task = _task()
    output = optimize_and_train(dict(task.inputs))
    output["search_trace"][0]["test_accuracy"] = 1.0
    result = HoldoutVerifier().verify(task, output)
    assert result.verdict is Verdict.FAIL
    assert "test-set information" in result.reason
