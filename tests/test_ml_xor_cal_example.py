from examples.ml_xor_cal.run_demo import run_demo


def test_xor_mlp_completes_with_cal_evidence_and_independent_verification(tmp_path):
    summary = run_demo(tmp_path)

    assert summary["execution_status"] == "SUCCEEDED"
    assert summary["verification_verdict"] == "PASS"
    assert summary["classes"] == [0, 1, 1, 0]
    assert summary["correct_cases"] == 4
    assert summary["minimum_confidence"] >= 0.95
    assert summary["ledger_valid"] is True
    assert summary["run_closure_valid"] is True
    assert summary["incomplete_runs"] == 0
    assert (tmp_path / "cal-evidence.sqlite").is_file()
    assert (tmp_path / "summary.json").is_file()
    assert "cal.authorization" in summary["event_types"]
    assert "cal.execution.completed" in summary["event_types"]
    assert "cal.verification.completed" in summary["event_types"]
    assert "cal.run.completed" in summary["event_types"]
