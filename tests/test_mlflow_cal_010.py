from __future__ import annotations

import hashlib

from mlflow.tracking import MlflowClient

from cal import (
    CandidateManifest,
    EvidenceReference,
    EvidenceValidity,
    EvidenceValidityEvaluator,
)
from examples.mlflow_cal_010.run_demo import run_demo
from examples.mlflow_cal_010.verifier import verify_run


def test_mlflow_run_is_bound_to_recomputable_cal_candidate_and_artifact_digests(tmp_path):
    summary = run_demo(tmp_path)

    assert summary["mlflow_status"] == "FINISHED"
    assert summary["candidate_dependency_closure_complete"] is True
    assert summary["evidence_validity"] == "VALID"
    assert summary["mlflow_verification_passed"] is True
    assert all(summary["mlflow_verification_checks"].values())
    assert summary["metrics"]["mae"] == 0.0
    assert summary["cal_ledger_valid"] is True


def test_mlflow_finished_run_does_not_make_changed_candidate_evidence_valid(tmp_path):
    summary = run_demo(tmp_path)
    previous = CandidateManifest(
        summary["candidate_components"],
        dependency_closure_complete=True,
        scope=summary["candidate_scope"],
    )
    evidence = EvidenceReference(
        candidate_id=previous.candidate_id,
        dependency_keys=tuple(sorted(previous.components)),
        dependency_closure_complete=True,
    )
    client = MlflowClient(tracking_uri=summary["tracking_uri"])
    historical_run = client.get_run(summary["mlflow_run_id"])
    assert historical_run.info.status == "FINISHED"

    changed_components = (
        "source:evaluate.py",
        "source:pipeline.py",
        "data:train.csv",
        "config:params.json",
        "model:model.json",
        "evaluation:metrics.json",
    )
    for component in changed_components:
        changed = dict(previous.components)
        changed[component] = hashlib.sha256(
            (component + ":modified").encode("utf-8")
        ).hexdigest()
        current = CandidateManifest(
            changed,
            dependency_closure_complete=True,
            scope=previous.scope,
        )
        validity = EvidenceValidityEvaluator().evaluate(evidence, previous, current)
        assert validity.status is EvidenceValidity.STALE, component
        assert component in validity.changed_dependencies, component

    assert client.get_run(summary["mlflow_run_id"]).info.status == "FINISHED"


def test_mlflow_metadata_tampering_is_detected_by_independent_verifier(tmp_path):
    summary = run_demo(tmp_path)
    client = MlflowClient(tracking_uri=summary["tracking_uri"])
    client.set_tag(summary["mlflow_run_id"], "cal.candidate_id", "0" * 64)

    checks = verify_run(
        client,
        summary["mlflow_run_id"],
        candidate_id=summary["candidate_id"],
        expected_params={
            "model_family": "ordinary_least_squares",
            "feature": "x",
            "target": "y",
        },
        expected_metrics={"mae": 0.0, "row_count": 4.0},
    )

    assert checks["run_finished"] is True
    assert checks["candidate_tag_matches"] is False
    assert checks["manifest_candidate_id_matches"] is True


def test_mlflow_metric_tampering_is_detected(tmp_path):
    summary = run_demo(tmp_path)
    client = MlflowClient(tracking_uri=summary["tracking_uri"])
    client.log_metric(summary["mlflow_run_id"], "mae", 123.0)

    checks = verify_run(
        client,
        summary["mlflow_run_id"],
        candidate_id=summary["candidate_id"],
        expected_params={
            "model_family": "ordinary_least_squares",
            "feature": "x",
            "target": "y",
        },
        expected_metrics={"mae": 0.0, "row_count": 4.0},
    )

    assert checks["run_finished"] is True
    assert checks["metrics_match"] is False
