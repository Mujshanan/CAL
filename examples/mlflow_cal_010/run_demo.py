"""Run the MLflow export handoff through CAL."""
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

from examples.mlflow_cal_010.adapter import summarize_mlflow_run
from examples.mlflow_cal_010.verifier import MLflowVerifier

HERE = Path(__file__).resolve().parent


def run_demo(output_dir: str | Path) -> dict[str, Any]:
    workspace = Path(output_dir).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    inputs = {
        "mlflow_export_path": str(HERE / "mlflow_run.json"),
        "evaluation_path": str(HERE / "evaluation.json"),
        "expected_run_id": "a10c0100c0ffee1234567890abcdef01",
        "expected_experiment_id": "0",
    }
    task = TaskSpec(task_id="mlflow-cal-010", operation="inspect_mlflow_run", inputs=inputs)
    manifest = VersionManifest(
        contract_version="cal-0.19.0",
        task_version="mlflow-cal-task-0.1",
        model_version="threshold-baseline-0.1",
        software_version=f"python-{platform.python_version()}",
        policy_version="mlflow-cal-policy-0.1",
        verifier_version="mlflow-export-independent-verifier-0.1",
    )
    authorization = AuthorizationService({
        "mlflow-tracking": AuthorizationGrant(
            principal_id="mlflow-tracking",
            operations=frozenset({"inspect_mlflow_run"}),
            scopes=frozenset({"execute"}),
        )
    })
    authorization_event = authorization.require(
        task_id=task.task_id,
        operation=task.operation,
        input_hash=task.input_hash,
        manifest=manifest,
        principal_id="mlflow-tracking",
        action="execute",
        scope="execute",
    )
    attestation = ArtifactAttestation.create(
        manifest,
        {
            "solver": HERE / "adapter.py",
            "verifier": HERE / "verifier.py",
            "policy": HERE / "policy.json",
            "configuration": HERE / "configuration.json",
        },
    )
    with EvidenceLedger(workspace / "cal-evidence.sqlite") as ledger:
        engine = CALEngine(
            RegistryExecutor({"inspect_mlflow_run": summarize_mlflow_run}), ledger
        )
        record = engine.run(
            task,
            MLflowVerifier(),
            version_manifest=manifest,
            authorization_event=authorization_event,
            artifact_attestation=attestation,
        )
        events = ledger.replay(aggregate_id=task.task_id)
        run_id = next(
            event.payload["run_id"] for event in events
            if event.event_type == "cal.run.started"
        )
        summary = {
            "execution_status": record.execution.status.value,
            "verification_verdict": record.verification.verdict.value,
            "run": record.execution.output,
            "verification_evidence": record.verification.evidence,
            "ledger_valid": ledger.verify().valid,
            "run_closure_valid": ledger.verify_run_closure(run_id).valid,
            "incomplete_runs": len(engine.incomplete_runs()),
            "event_types": [event.event_type for event in events],
        }
    (workspace / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("cal-mlflow-run"))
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
        raise SystemExit("CAL MLflow integration experiment did not satisfy all checks")


if __name__ == "__main__":
    main()
