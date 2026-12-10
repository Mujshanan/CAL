"""Run a deterministic MLflow experiment and bind its evidence to a CAL candidate."""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shutil
from importlib.metadata import version
from pathlib import Path
from typing import Any

import mlflow
from mlflow.tracking import MlflowClient

from cal import (
    CandidateManifest,
    EvidenceLedger,
    EvidenceReference,
    EvidenceValidityEvaluator,
)
from examples.mlflow_cal_010.evaluate import evaluate
from examples.mlflow_cal_010.pipeline import fit
from examples.mlflow_cal_010.verifier import verify_run

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]


def _hash_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _candidate(workspace: Path) -> CandidateManifest:
    runtime_path = workspace / "runtime.json"
    runtime_path.write_text(
        json.dumps(
            {
                "python": platform.python_version(),
                "mlflow": version("mlflow"),
                "platform": platform.platform(),
            },
            sort_keys=True,
        ) + "\n",
        encoding="utf-8",
    )
    files = {
        "data:train.csv": workspace / "data.csv",
        "config:params.json": workspace / "params.json",
        "source:pipeline.py": HERE / "pipeline.py",
        "source:evaluate.py": HERE / "evaluate.py",
        "source:verifier.py": HERE / "verifier.py",
        "model:model.json": workspace / "model.json",
        "evaluation:metrics.json": workspace / "metrics.json",
        "environment:runtime.json": runtime_path,
        "cal:candidate.py": REPO_ROOT / "src" / "cal" / "candidate.py",
        "cal:evidence_validity.py": REPO_ROOT / "src" / "cal" / "evidence_validity.py",
    }
    return CandidateManifest.from_files(
        files,
        dependency_closure_complete=True,
        scope="mlflow-linear-regression-training-and-evaluation-v1",
    )


def run_demo(output_dir: str | Path) -> dict[str, Any]:
    workspace = Path(output_dir).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    for name in ("data.csv", "params.json"):
        shutil.copy2(HERE / name, workspace / name)

    model = fit(workspace / "data.csv", workspace / "params.json", workspace / "model.json")
    metrics = evaluate(workspace / "data.csv", workspace / "model.json", workspace / "metrics.json")
    candidate = _candidate(workspace)
    evidence = EvidenceReference(
        candidate_id=candidate.candidate_id,
        dependency_keys=tuple(sorted(candidate.components)),
        dependency_closure_complete=candidate.dependency_closure_complete,
    )
    validity = EvidenceValidityEvaluator().evaluate(evidence, candidate, candidate)

    tracking_db = workspace / "mlflow.sqlite"
    tracking_uri = f"sqlite:///{tracking_db.as_posix()}"
    artifact_root = workspace / "mlflow-artifacts"
    artifact_root.mkdir(exist_ok=True)
    mlflow.set_tracking_uri(tracking_uri)
    experiment_name = "cal-mlflow-010"
    client = MlflowClient(tracking_uri=tracking_uri)
    experiment = client.get_experiment_by_name(experiment_name)
    if experiment is None:
        experiment_id = client.create_experiment(
            experiment_name,
            artifact_location=artifact_root.resolve().as_uri(),
        )
    else:
        experiment_id = experiment.experiment_id

    manifest_path = workspace / "candidate_manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "candidate_id": candidate.candidate_id,
                "scope": candidate.scope,
                "dependency_closure_complete": candidate.dependency_closure_complete,
                "components": dict(candidate.components),
            },
            indent=2,
            sort_keys=True,
        ) + "\n",
        encoding="utf-8",
    )

    params = {
        "model_family": "ordinary_least_squares",
        "feature": "x",
        "target": "y",
    }
    with mlflow.start_run(experiment_id=experiment_id, run_name="cal-candidate-bound-linear-fit") as active:
        mlflow.log_params(params)
        mlflow.log_metrics({"mae": float(metrics["mae"]), "row_count": float(metrics["row_count"])})
        mlflow.set_tags(
            {
                "cal.candidate_id": candidate.candidate_id,
                "cal.candidate_scope": candidate.scope,
                "cal.dependency_closure_complete": "true",
                "cal.evidence_validity": validity.status.value,
            }
        )
        for artifact in ("model.json", "metrics.json", "candidate_manifest.json"):
            mlflow.log_artifact(str(workspace / artifact))
        run_id = active.info.run_id

    checks = verify_run(
        client,
        run_id,
        candidate_id=candidate.candidate_id,
        expected_params=params,
        expected_metrics={"mae": float(metrics["mae"]), "row_count": float(metrics["row_count"])},
    )
    with EvidenceLedger(workspace / "cal-evidence.sqlite") as ledger:
        ledger.append(
            event_type="cal.mlflow.run.observed",
            aggregate_id=run_id,
            payload={
                "run_id": run_id,
                "mlflow_status": client.get_run(run_id).info.status,
                "candidate_id": candidate.candidate_id,
                "candidate_scope": candidate.scope,
            },
        )
        ledger.append(
            event_type="cal.evidence.validity",
            aggregate_id=run_id,
            payload={
                "run_id": run_id,
                "candidate_id": candidate.candidate_id,
                "status": validity.status.value,
                "reasons": list(validity.reasons),
            },
        )
        ledger_valid = ledger.verify().valid

    summary = {
        "mlflow_run_id": run_id,
        "mlflow_status": client.get_run(run_id).info.status,
        "tracking_uri": tracking_uri,
        "candidate_id": candidate.candidate_id,
        "candidate_scope": candidate.scope,
        "candidate_dependency_closure_complete": candidate.dependency_closure_complete,
        "candidate_components": dict(candidate.components),
        "evidence_validity": validity.status.value,
        "evidence_validity_reasons": list(validity.reasons),
        "model": model,
        "metrics": metrics,
        "mlflow_verification_checks": checks,
        "mlflow_verification_passed": all(checks.values()),
        "cal_ledger_valid": ledger_valid,
    }
    (workspace / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    if (
        summary["mlflow_status"] != "FINISHED"
        or summary["evidence_validity"] != "VALID"
        or not summary["mlflow_verification_passed"]
        or not summary["cal_ledger_valid"]
    ):
        raise SystemExit("CAL/MLflow experiment failed one or more assurance checks")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("cal-mlflow-run"))
    args = parser.parse_args()
    print(json.dumps(run_demo(args.output_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
