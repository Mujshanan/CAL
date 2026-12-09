"""Execute a DVC lock-file handoff through CAL and independently verify it."""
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

from examples.ml_dvc_cal_009.adapter import summarize_dataset
from examples.ml_dvc_cal_009.dvc_project.prepare import prepare_dataset
from examples.ml_dvc_cal_009.verifier import DVCVerifier

HERE = Path(__file__).resolve().parent
PROJECT = HERE / "dvc_project"


def run_demo(output_dir: str | Path) -> dict[str, Any]:
    prepare_dataset()
    workspace = Path(output_dir).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    inputs = {
        "dvc_project": str(PROJECT),
        "stage": "prepare",
        "output_rel": "dataset.csv",
        "dependency_rel": "raw.csv",
    }
    task = TaskSpec(task_id="ml-dvc-cal-009", operation="inspect_dvc_dataset", inputs=inputs)
    manifest = VersionManifest(
        contract_version="cal-0.19.0",
        task_version="dvc-cal-task-0.1",
        model_version="dataset-contract-0.1",
        software_version=f"python-{platform.python_version()}",
        policy_version="dvc-cal-policy-0.1",
        verifier_version="dvc-lock-independent-verifier-0.1",
    )
    authorization = AuthorizationService({
        "dvc-pipeline": AuthorizationGrant(
            principal_id="dvc-pipeline",
            operations=frozenset({"inspect_dvc_dataset"}),
            scopes=frozenset({"execute"}),
        )
    })
    authorization_event = authorization.require(
        task_id=task.task_id,
        operation=task.operation,
        input_hash=task.input_hash,
        manifest=manifest,
        principal_id="dvc-pipeline",
        action="execute",
        scope="execute",
    )
    attestation = ArtifactAttestation.create(
        manifest,
        {
            "adapter": HERE / "adapter.py",
            "verifier": HERE / "verifier.py",
            "dvc_yaml": PROJECT / "dvc.yaml",
            "dvc_lock": PROJECT / "dvc.lock",
            "prepare": PROJECT / "prepare.py",
            "raw_dataset": PROJECT / "raw.csv",
            "materialized_dataset": PROJECT / "dataset.csv",
        },
    )
    with EvidenceLedger(workspace / "cal-evidence.sqlite") as ledger:
        engine = CALEngine(
            RegistryExecutor({"inspect_dvc_dataset": summarize_dataset}), ledger
        )
        record = engine.run(
            task,
            DVCVerifier(),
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
            "output": record.execution.output,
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
    parser.add_argument("--output-dir", type=Path, default=Path("cal-dvc-run"))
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
        raise SystemExit("CAL DVC integration experiment did not satisfy all checks")


if __name__ == "__main__":
    main()
