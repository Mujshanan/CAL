from copy import deepcopy

from examples.ml_aco_smo_cal.run_demo import run_demo
from examples.ml_aco_smo_cal.solver import optimize_and_train
from examples.ml_aco_smo_cal.verifier import ACOSMOVerifier
from cal import TaskSpec, Verdict


def _task():
    return TaskSpec(
        task_id="independent-verifier-test",
        operation="optimize_train_svm",
        inputs={
            "seed": 17,
            "ants": 8,
            "iterations": 8,
            "C_grid": [0.5, 1.0, 2.0, 4.0, 8.0, 16.0],
            "gamma_grid": [0.25, 0.5, 1.0, 2.0, 4.0, 8.0],
        },
    )


def _output():
    return optimize_and_train(_task().inputs)


def test_aco_smo_svm_completes_with_independent_reconstruction_and_cal_evidence(tmp_path):
    summary = run_demo(tmp_path)

    assert summary["execution_status"] == "SUCCEEDED"
    assert summary["verification_verdict"] == "PASS"
    assert summary["classes"] == [-1, 1, 1, -1]
    assert summary["correct_cases"] == 4
    assert summary["score_reconstruction_max_abs_error"] <= 1e-6
    assert summary["max_kkt_violation"] <= summary["kkt_acceptance_limit"]
    assert summary["dual_equality_residual"] <= 1e-5
    assert summary["ledger_valid"] is True
    assert summary["run_closure_valid"] is True
    assert summary["incomplete_runs"] == 0


def test_independent_verifier_rejects_tampered_reported_prediction():
    output = _output()
    output["scores"][0] += 0.25

    result = ACOSMOVerifier().verify(_task(), output)

    assert result.verdict is Verdict.FAIL
    assert result.evidence["score_reconstruction_max_abs_error"] > 1e-6


def test_independent_verifier_rejects_tampered_dual_variables():
    output = _output()
    output["dual_alphas"][0] += 0.5

    result = ACOSMOVerifier().verify(_task(), output)

    assert result.verdict is Verdict.FAIL


def test_independent_verifier_rejects_out_of_grid_hyperparameters():
    output = _output()
    output["selected_C"] = 1000.0

    result = ACOSMOVerifier().verify(_task(), output)

    assert result.verdict is Verdict.FAIL
