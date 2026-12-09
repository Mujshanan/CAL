"""Run the ACO-SMO holdout benchmark through CAL."""
from __future__ import annotations

import argparse
import json
import platform
from pathlib import Path
from typing import Any

from cal import (
    ArtifactAttestation, AuthorizationGrant, AuthorizationService, CALEngine,
    EvidenceLedger, RegistryExecutor, TaskSpec, VersionManifest,
)
from examples.ml_aco_smo_holdout_cal.solver import C_GRID, GAMMA_GRID, optimize_and_train
from examples.ml_aco_smo_holdout_cal.verifier import HoldoutVerifier

HERE = Path(__file__).resolve().parent


def run_demo(output_dir: str | Path) -> dict[str, Any]:
    workspace = Path(output_dir).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    task = TaskSpec(
        task_id="ml-aco-smo-holdout-003",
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
    manifest = VersionManifest(
        contract_version="cal-0.19.0",
        task_version="ml-aco-smo-holdout-task-0.1",
        model_version="rbf-svm-smo-0.2",
        software_version=f"python-{platform.python_version()}",
        policy_version="aco-smo-holdout-policy-0.1",
        verifier_version="aco-smo-holdout-verifier-0.1",
    )
    authorization = AuthorizationService({
        "demo-operator": AuthorizationGrant(
            principal_id="demo-operator",
            operations=frozenset({"tune_train_evaluate_svm"}),
            scopes=frozenset({"execute"}),
        )
    })
    authorization_event = authorization.require(
        task_id=task.task_id, operation=task.operation, input_hash=task.input_hash,
        manifest=manifest, principal_id="demo-operator", action="execute", scope="execute",
    )
    artifacts = ArtifactAttestation.create(
        manifest,
        {
            "solver": HERE / "solver.py",
            "verifier": HERE / "verifier.py",
            "policy": HERE / "policy.json",
            "configuration": HERE / "configuration.json",
        },
    )
    executor = RegistryExecutor({"tune_train_evaluate_svm": optimize_and_train})
    with EvidenceLedger(workspace / "cal-evidence.sqlite") as ledger:
        engine = CALEngine(executor, ledger)
        record = engine.run(
            task, HoldoutVerifier(), version_manifest=manifest,
            authorization_event=authorization_event, artifact_attestation=artifacts,
        )
        events = ledger.replay(aggregate_id=task.task_id)
        started = next(event for event in events if event.event_type == "cal.run.started")
        run_id = started.payload["run_id"]
        ledger_check = ledger.verify()
        closure_check = ledger.verify_run_closure(run_id)
        output = record.execution.output
        summary = {
            "task_id": record.task_id,
            "run_id": run_id,
            "execution_status": record.execution.status.value,
            "verification_verdict": record.verification.verdict.value,
            "selected_C": output["selected_C"],
            "selected_gamma": output["selected_gamma"],
            "validation_accuracy": output["best_validation_accuracy"],
            "test_accuracy": output["final_test_accuracy"],
            "test_correct": output["test_correct"],
            "test_count": output["test_count"],
            "split_sizes": output["split_sizes"],
            "candidate_evaluations": output["candidate_evaluations"],
            "aco_ants": output["ants"],
            "aco_iterations": output["aco_iterations"],
            "training_converged": output["final_model"]["converged"],
            "verifier_evidence": dict(record.verification.evidence),
            "ledger_valid": ledger_check.valid,
            "run_closure_valid": closure_check.valid,
            "incomplete_runs": len(engine.incomplete_runs()),
            "event_types": [event.event_type for event in events],
        }
    (workspace / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("cal-ml-aco-smo-holdout-run"))
    args = parser.parse_args()
    summary = run_demo(args.output_dir)
    print(json.dumps(summary, indent=2, sort_keys=True))
    if (
        summary["execution_status"] != "SUCCEEDED"
        or summary["verification_verdict"] != "PASS"
        or not summary["ledger_valid"]
        or not summary["run_closure_valid"]
        or summary["incomplete_runs"] != 0
    ):
        raise SystemExit("CAL holdout experiment did not satisfy all acceptance checks")


if __name__ == "__main__":
    main()
