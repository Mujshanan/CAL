"""Run ACO hyperparameter search and SMO SVM training through CAL."""
from __future__ import annotations

import argparse
import json
import platform
from pathlib import Path
from typing import Any

from cal import (
    ArtifactAttestation,
    AuthorizationGrant,
    AuthorizationService,
    CALEngine,
    EvidenceLedger,
    RegistryExecutor,
    TaskSpec,
    VersionManifest,
)

from examples.ml_aco_smo_cal.solver import C_GRID, GAMMA_GRID, optimize_and_train
from examples.ml_aco_smo_cal.verifier import ACOSMOVerifier

HERE = Path(__file__).resolve().parent


def run_demo(output_dir: str | Path) -> dict[str, Any]:
    workspace = Path(output_dir).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    task = TaskSpec(
        task_id="ml-aco-smo-002",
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
    manifest = VersionManifest(
        contract_version="cal-0.19.0",
        task_version="ml-aco-smo-task-0.2",
        model_version="rbf-svm-smo-0.2",
        software_version=f"python-{platform.python_version()}",
        policy_version="aco-smo-demo-policy-0.2",
        verifier_version="aco-smo-independent-verifier-0.2",
    )
    authorization = AuthorizationService({
        "demo-operator": AuthorizationGrant(
            principal_id="demo-operator",
            operations=frozenset({"optimize_train_svm"}),
            scopes=frozenset({"execute"}),
        )
    })
    authorization_event = authorization.require(
        task_id=task.task_id,
        operation=task.operation,
        input_hash=task.input_hash,
        manifest=manifest,
        principal_id="demo-operator",
        action="execute",
        scope="execute",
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
    executor = RegistryExecutor({"optimize_train_svm": optimize_and_train})
    verifier = ACOSMOVerifier()

    with EvidenceLedger(workspace / "cal-evidence.sqlite") as ledger:
        engine = CALEngine(executor, ledger)
        record = engine.run(
            task,
            verifier,
            version_manifest=manifest,
            authorization_event=authorization_event,
            artifact_attestation=artifacts,
        )
        events = ledger.replay(aggregate_id=task.task_id)
        started = next(event for event in events if event.event_type == "cal.run.started")
        run_id = started.payload["run_id"]
        ledger_check = ledger.verify()
        closure_check = ledger.verify_run_closure(run_id)
        verification_evidence = record.verification.evidence
        summary = {
            "task_id": record.task_id,
            "run_id": run_id,
            "execution_status": record.execution.status.value,
            "verification_verdict": record.verification.verdict.value,
            "output_hash": record.output_hash,
            "selected_C": record.execution.output["selected_C"],
            "selected_gamma": record.execution.output["selected_gamma"],
            "classes": record.execution.output["classes"],
            "correct_cases": sum(
                a == b for a, b in zip(record.execution.output["classes"], [-1, 1, 1, -1], strict=True)
            ),
            "candidate_evaluations": record.execution.output["candidate_evaluations"],
            "aco_ants": record.execution.output["ants"],
            "aco_iterations": record.execution.output["aco_iterations"],
            "smo_iterations": record.execution.output["smo_iterations"],
            "training_converged": record.execution.output["training_converged"],
            "score_reconstruction_max_abs_error": verification_evidence.get(
                "score_reconstruction_max_abs_error"
            ),
            "max_kkt_violation": verification_evidence.get("max_kkt_violation"),
            "kkt_acceptance_limit": verification_evidence.get("kkt_acceptance_limit"),
            "dual_equality_residual": verification_evidence.get("dual_equality_residual"),
            "dual_objective": verification_evidence.get("dual_objective"),
            "ledger_valid": ledger_check.valid,
            "run_closure_valid": closure_check.valid,
            "incomplete_runs": len(engine.incomplete_runs()),
            "event_types": [event.event_type for event in events],
        }

    (workspace / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("cal-ml-aco-smo-run"))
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
        raise SystemExit("CAL ACO + SMO experiment did not satisfy all acceptance checks")


if __name__ == "__main__":
    main()
