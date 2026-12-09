"""Build and check a numerical witness through the CAL lifecycle."""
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

from examples.cal_witness_011.builder import build_numerical_witness
from examples.cal_witness_011.verifier import NumericalWitnessVerifier

HERE = Path(__file__).resolve().parent


def run_demo(output_dir: str | Path) -> dict[str, Any]:
    workspace = Path(output_dir).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    task = TaskSpec(
        task_id="cal-numerical-witness-011",
        operation="build_numerical_witness",
        inputs={
            "output_dir": str(workspace / "proof-package"),
            "seed": 17,
            "ants": 8,
            "iterations": 8,
        },
    )
    manifest = VersionManifest(
        contract_version="cal-0.19.0",
        task_version="numerical-witness-task-0.1",
        model_version="rbf-svm-witness-0.1",
        software_version=f"python-{platform.python_version()}",
        policy_version="numerical-witness-policy-0.1",
        verifier_version="numerical-witness-verifier-0.1",
    )
    authorization = AuthorizationService({
        "witness-builder": AuthorizationGrant(
            principal_id="witness-builder",
            operations=frozenset({"build_numerical_witness"}),
            scopes=frozenset({"execute"}),
        )
    })
    authorization_event = authorization.require(
        task_id=task.task_id,
        operation=task.operation,
        input_hash=task.input_hash,
        manifest=manifest,
        principal_id="witness-builder",
        action="execute",
        scope="execute",
    )
    attestation = ArtifactAttestation.create(
        manifest,
        {
            "solver": HERE / "builder.py",
            "verifier": HERE / "verifier.py",
            "policy": HERE / "policy.json",
            "configuration": HERE / "configuration.json",
        },
    )
    with EvidenceLedger(workspace / "cal-evidence.sqlite") as ledger:
        engine = CALEngine(
            RegistryExecutor({"build_numerical_witness": build_numerical_witness}), ledger
        )
        record = engine.run(
            task,
            NumericalWitnessVerifier(),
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
            "proof_package": record.execution.output,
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
    parser.add_argument("--output-dir", type=Path, default=Path("cal-witness-run"))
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
        raise SystemExit("CAL numerical witness experiment did not satisfy all checks")


if __name__ == "__main__":
    main()
