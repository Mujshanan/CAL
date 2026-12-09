from examples.ml_aco_smo_independent_cal.run_demo import run_demo
from examples.ml_aco_smo_independent_cal.verifier import IndependentSMOVerifier
from examples.ml_aco_smo_cal.solver import C_GRID, GAMMA_GRID, optimize_and_train
from cal import TaskSpec, Verdict


def _task():
    return TaskSpec(
        task_id="independent-svm-verifier-test",
        operation="optimize_train_svm",
        inputs={
            "dataset_id": "xor-four-point-v1",
            "seed": 17,
            "ants": 8,
            "iterations": 8,
            "C_grid": list(C_GRID),
            "gamma_grid": list(GAMMA_GRID),
        },
    )


def test_independent_verifier_reconstructs_scores_and_checks_kkt(tmp_path):
    summary = run_demo(tmp_path)
    assert summary["execution_status"] == "SUCCEEDED"
    assert summary["verification_verdict"] == "PASS"
    assert summary["independent_recomputed_classes"] == [-1, 1, 1, -1]
    assert summary["score_reconstruction_error"] <= 1e-8
    assert summary["max_kkt_residual"] <= 5e-2
    assert summary["dual_equality_residual"] <= 1e-8
    assert summary["ledger_valid"] is True
    assert summary["run_closure_valid"] is True
    assert summary["incomplete_runs"] == 0


def test_independent_verifier_rejects_tampered_dual_certificate():
    task = _task()
    output = optimize_and_train(task.inputs)
    output["dual_coefficients"][0] += 0.25
    result = IndependentSMOVerifier().verify(task, output)
    assert result.verdict is Verdict.FAIL


def test_independent_verifier_rejects_tampered_reported_scores():
    task = _task()
    output = optimize_and_train(task.inputs)
    output["scores"][0] += 0.1
    result = IndependentSMOVerifier().verify(task, output)
    assert result.verdict is Verdict.FAIL
