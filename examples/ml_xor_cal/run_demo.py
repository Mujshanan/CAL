"""Run a tiny XOR MLP through CAL's ledger-backed execution path."""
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
    Verdict,
    VersionManifest,
)

from examples.ml_xor_cal.solver import train_xor
from examples.ml_xor_cal.verifier import XOROutputVerifier


HERE = Path(__file__).resolve().parent


def run_demo(output_dir: str | Path) -> dict[str, Any]:
    """Run, independently check, and persist one CAL-governed XOR experiment."""
    workspace = Path(output_dir).resolve()
    workspace.mkdir(parents=True, exist_ok=True)

    task = TaskSpec(
        task_id="ml-xor-001",
        operation="train_xor",
        inputs={
            "seed": 0,
            "epochs": 20_000,
            "learning_rate": 1.0,
            "dataset_id": "xor-truth-table-v1",
        },
    )
    manifest = VersionManifest(
        contract_version="cal-0.19.0",
        task_version="ml-xor-task-0.1",
        model_version="mlp-2-2-1-sigmoid",
        software_version=f"python-{platform.python_version()}",
        policy_version="xor-demo-policy-0.1",
        verifier_version="xor-output-verifier-0.1",
    )
    authorization = AuthorizationService(
        {
            "demo-operator": AuthorizationGrant(
                principal_id="demo-operator",
                operations=frozenset({"train_xor"}),
                scopes=frozenset({"execute"}),
            )
        }
    )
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
    executor = RegistryExecutor({"train_xor": train_xor})
    verifier = XOROutputVerifier()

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
        summary = {
            "task_id": record.task_id,
            "run_id": run_id,
            "execution_status": record.execution.status.value,
            "verification_verdict": record.verification.verdict.value,
            "output_hash": record.output_hash,
            "predictions": record.execution.output["predictions"],
            "classes": record.execution.output["classes"],
            "correct_cases": record.verification.evidence.get("correct_cases"),
            "minimum_confidence": record.verification.evidence.get("minimum_confidence"),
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
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("cal-ml-xor-run"),
        help="directory for the SQLite evidence ledger and summary",
    )
    args = parser.parse_args()
    summary = run_demo(args.output_dir)
    print(json.dumps(summary, indent=2, sort_keys=True))
    if (
        summary["execution_status"] != "SUCCEEDED"
        or summary["verification_verdict"] != Verdict.PASS.value
        or not summary["ledger_valid"]
        or not summary["run_closure_valid"]
        or summary["incomplete_runs"] != 0
    ):
        raise SystemExit("CAL XOR experiment did not satisfy all acceptance checks")


if __name__ == "__main__":
    main()
