"""Run the ACO/SMO model through CAL with an independent certificate verifier."""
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
from examples.ml_aco_smo_independent_cal.verifier import IndependentSMOVerifier

HERE = Path(__file__).resolve().parent


def run_demo(output_dir: str | Path) -> dict[str, Any]:
    workspace = Path(output_dir).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    task = TaskSpec(
        task_id="ml-aco-smo-independent-008",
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
        task_version="ml-aco-smo-independent-task-0.1",
        model_version="rbf-svm-smo-0.1",
        software_version=f"python-{platform.python_version()}",
        policy_version="independent-svm-policy-0.1",
        verifier_version="independent-rbf-svm-kkt-verifier-0.1",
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
            "solver": Path(__file__).resolve().parents[1] / "ml_aco_smo_cal" / "solver.py",
            "verifier": HERE / "verifier.py",
            "policy": HERE / "policy.json",
            "configuration": HERE / "configuration.json",
        },
    )
    executor = RegistryExecutor({"optimize_train_svm": optimize_and_train})
    verifier = IndependentSMOVerifier()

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
        evidence = dict(record.verification.evidence)
        summary: dict[str, Any] = {
            "task_id": record.task_id,
            "run_id": run_id,
            "execution_status": record.execution.status.value,
            "verification_verdict": record.verification.verdict.value,
            "output_hash": record.output_hash,
            "selected_C": record.execution.output["selected_C"],
            "selected_gamma": record.execution.output["selected_gamma"],
            "classes": record.execution.output["classes"],
            "independent_recomputed_classes": evidence.get("recomputed_classes"),
            "max_kkt_residual": evidence.get("max_kkt_residual"),
            "dual_equality_residual": evidence.get("dual_equality_residual"),
            "score_reconstruction_error": evidence.get("reported_score_max_abs_error"),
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
    parser.add_argument("--output-dir", type=Path, default=Path("cal-ml-aco-smo-independent-run"))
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
        raise SystemExit("Independent SVM verification did not satisfy all acceptance checks")


if __name__ == "__main__":
    main()
