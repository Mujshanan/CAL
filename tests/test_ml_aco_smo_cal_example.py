from examples.ml_aco_smo_cal.run_demo import run_demo


def test_aco_smo_svm_completes_with_cal_evidence_and_independent_verification(tmp_path):
    summary = run_demo(tmp_path)

    assert summary["execution_status"] == "SUCCEEDED"
    assert summary["verification_verdict"] == "PASS"
    assert summary["classes"] == [-1, 1, 1, -1]
    assert summary["correct_cases"] == 4
    assert summary["candidate_evaluations"] >= 1
    assert summary["aco_ants"] == 8
    assert summary["aco_iterations"] == 8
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
